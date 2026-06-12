# ha-unilux

<p align="center">
  <img src="image.png" alt="Unilux logo" width="120">
</p>

Home Assistant custom integration for Unilux fan-coil thermostats (model TA640-FC-ULX / device series CA\*).

The integration uses the same MQTT protocol as the app, so no modifications to the thermostat firmware are needed.

---

## Features

- Current room temperature
- Target temperature (setpoint)
- HVAC mode: heat / cool / heat-cool / off
- Fan mode: Auto / Low / Med / High
- Automatic device discovery via mDNS (no manual IP entry needed in most setups)


---
## Installation

### HACS (recommended)

1. In HACS, add this repository as a **Custom Repository** (category: Integration).
2. Search for "Unilux Thermostat" and install it.
3. Restart Home Assistant.

### Manual

1. Copy the `custom_components/unilux` folder into your HA `config/custom_components/` directory.
2. Restart Home Assistant.
3. Add the integration via **Settings → Devices & Services**.

---

## Connection modes

### Cloud mode *(default)*

Connects directly to the Unilux MQTT broker at `mqapi.uniluxthermostat.com:1883`. This official broker accepts anonymous connections; knowing the device ID is the only access control.

| | |
|---|---|
| **Pros** | Works out of the box. No extra hardware or DNS configuration needed. Also works if HA is hosted outside your home network. |
| **Cons** | Telemetry data (temperatures, mode changes) passes through Unilux's servers. Availability depends on Unilux keeping their broker running. Requires outbound internet from HA. |

**Setup steps:**

1. Install the official Unilux app and connect your thermostat to your network. You can check out the official guide [here](https://uniluxhvac.com/wp-content/uploads/2024/03/Unilux-Thermostat_InstallationOperations_10242023_comp.pdf) at page 21.
2. Install the integration (see [Installation](#installation) above).
3. Open **Settings → Devices & Services → Add Integration → Unilux Thermostat**.
4. Enter your device ID (the same one you used to connect your thermostat to internet).
5. Select **Cloud** mode.
6. Done. The entity will become available within a few seconds.

---

### Local mode

Connects to an MQTT broker running on your home network. The thermostat is redirected to your broker via a DNS override.

| | |
|---|---|
| **Pros** | Fully private. No data ever leaves your home. Works without internet once provisioned. No dependency on Unilux infrastructure. |
| **Cons** | Requires a local MQTT broker (EMQX or Mosquitto). The broker must accept anonymous connections. Requires a DNS override so the thermostat connects to your broker instead of the cloud. Initial WiFi provisioning still requires the official app. |

**Setup steps:**

#### 1. Set up your local MQTT broker

The thermostat connects with username `Universe-{device_id}` and no password (anonymous mode). Your broker must accept this without requiring a password file. Notice that by enabling anonymous mode, any device in your network can connect to this MQTT broker.

#### 2. Add a DNS override

The thermostat firmware has `mqapi.uniluxthermostat.com` hardcoded as its broker address. You need to override this DNS name to point at your broker's local IP.

Verify with: `nslookup mqapi.uniluxthermostat.com` from a device on your network. It should return your broker IP.

#### 3. Reconnect the thermostat to your wifi

After the DNS override is in place, reconnect your thermostat to your wifi. You can check out the official guide [here](https://uniluxhvac.com/wp-content/uploads/2024/03/Unilux-Thermostat_InstallationOperations_10242023_comp.pdf) at page 21. It will reconnect and land on your local broker.

You can confirm it connected by checking your broker logs for an incoming connection from `Universe-{device_id}`.

#### 4. Add the integration in HA

1. Open **Settings → Devices & Services → Add Integration → Unilux Thermostat**.
2. Enter your device ID.
3. Select **Local** mode.
4. Enter your broker's IP or hostname (e.g. `192.168.1.100`).
5. Done.

---

## Security note

The Unilux MQTT broker uses no authentication. Any client that knows your device ID can subscribe to your thermostat's telemetry or send it commands. This is the same security model as the official app. If this is a concern, use **Local mode** on a network-isolated broker.