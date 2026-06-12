"""Standalone paho-mqtt client for Unilux direct/cloud connections.

Used for both cloud (mqapi.uniluxthermostat.com) and local broker modes so that
the integration has no runtime dependency on HA's built-in MQTT integration.
"""
from __future__ import annotations

import asyncio
import logging
import random
from typing import Any, Callable

import paho.mqtt.client as paho

_LOGGER = logging.getLogger(__name__)


def _make_client_id() -> str:
    return "uni_" + "".join(random.choices("0123456789abcdef", k=6))


def _topic_matches(pattern: str, topic: str) -> bool:
    """Return True if topic matches an MQTT subscription pattern (supports + and #)."""
    pat = pattern.split("/")
    top = topic.split("/")
    for i, part in enumerate(pat):
        if part == "#":
            return True
        if i >= len(top):
            return False
        if part != "+" and part != top[i]:
            return False
    return len(pat) == len(top)


class _Msg:
    """Thin adapter so our callbacks receive objects that look like HA MQTT messages."""

    __slots__ = ("topic", "payload")

    def __init__(self, topic: str, payload: str) -> None:
        self.topic = topic
        self.payload = payload


class UniluxMqttClient:
    """Async-compatible paho-mqtt client for connecting to an MQTT broker directly.

    paho runs its own background thread; callbacks are dispatched back to the
    asyncio event loop via call_soon_threadsafe so HA's @callback methods work.
    """

    def __init__(self, host: str, port: int = 1883) -> None:
        self._host = host
        self._port = port
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subs: dict[str, list[Callable]] = {}
        self._paho: paho.Client | None = None
        self._started = False
        self._connected_event: asyncio.Event | None = None

    def start(self) -> None:
        """Initialise and start the paho background thread.

        Must be called from within a running asyncio event loop (e.g. from
        async_setup_entry) so we can capture the loop reference for later
        thread-safe dispatching.
        """
        self._loop = asyncio.get_running_loop()
        self._connected_event = asyncio.Event()
        client_id = _make_client_id()

        try:
            from paho.mqtt.client import CallbackAPIVersion  # paho 2.x
            self._paho = paho.Client(
                callback_api_version=CallbackAPIVersion.VERSION1,
                client_id=client_id,
            )
        except ImportError:
            self._paho = paho.Client(client_id=client_id)  # paho 1.x

        self._paho.on_connect = self._on_connect
        self._paho.on_subscribe = self._on_subscribe
        self._paho.on_disconnect = self._on_disconnect
        self._paho.on_message = self._on_message

        self._paho.connect_async(self._host, self._port, keepalive=60)
        self._paho.loop_start()
        self._started = True
        _LOGGER.debug("MQTT client starting → %s:%s (id=%s)", self._host, self._port, client_id)

    async def wait_connected(self, timeout: float = 30.0) -> bool:
        """Wait until the broker connection is established.

        Returns True when connected, False if timeout expires first.
        If already connected, returns immediately.
        """
        if self._connected_event is None:
            return False
        try:
            await asyncio.wait_for(self._connected_event.wait(), timeout)
            return True
        except asyncio.TimeoutError:
            return False

    def stop(self) -> None:
        """Disconnect and stop the background thread."""
        if self._paho and self._started:
            self._started = False
            # Disconnect first so the DISCONNECT packet is sent while the loop is
            # still running; loop_stop() then waits for the thread to exit cleanly.
            self._paho.disconnect()
            self._paho.loop_stop()

    def subscribe(self, topic: str, callback: Callable) -> Callable:
        """Register a callback for a topic pattern. Returns an unsubscribe callable."""
        if topic not in self._subs:
            self._subs[topic] = []
            if self._paho and self._started:
                self._paho.subscribe(topic, qos=0)
        self._subs[topic].append(callback)

        def _unsub() -> None:
            if topic in self._subs and callback in self._subs[topic]:
                self._subs[topic].remove(callback)

        return _unsub

    def publish(self, topic: str, payload: str) -> None:
        """Publish a message (fire-and-forget). Safe to call from any thread."""
        if self._paho and self._started:
            self._paho.publish(topic, payload, qos=0, retain=False)

    # ── paho callbacks — called from paho's background thread ────────────────

    def _on_connect(self, client: Any, userdata: Any, flags: Any, rc: int) -> None:
        if rc == 0:
            _LOGGER.info("MQTT connected to %s:%s", self._host, self._port)
            for topic in self._subs:
                client.subscribe(topic, qos=0)
            if self._loop and self._connected_event:
                self._loop.call_soon_threadsafe(self._connected_event.set)
        else:
            _LOGGER.warning(
                "MQTT connect failed rc=%s to %s:%s — paho will retry",
                rc, self._host, self._port,
            )

    def _on_subscribe(self, client: Any, userdata: Any, mid: Any, granted_qos: Any) -> None:
        _LOGGER.debug("Subscription confirmed (mid=%s, granted_qos=%s)", mid, granted_qos)

    def _on_disconnect(self, client: Any, userdata: Any, rc: int) -> None:
        if rc != 0:
            _LOGGER.warning("MQTT disconnected unexpectedly (rc=%s); paho will reconnect", rc)
            if self._loop and self._connected_event:
                self._loop.call_soon_threadsafe(self._connected_event.clear)
        else:
            _LOGGER.debug("MQTT disconnected cleanly")

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        # Log before any filtering so we can confirm messages are arriving at all.
        _LOGGER.debug("Raw message on %s", msg.topic)
        if not self._loop or not self._loop.is_running():
            return
        topic = msg.topic
        payload = msg.payload.decode("utf-8", errors="replace")
        adapted = _Msg(topic, payload)
        for pattern, callbacks in list(self._subs.items()):
            if _topic_matches(pattern, topic):
                for cb in list(callbacks):
                    self._loop.call_soon_threadsafe(cb, adapted)
