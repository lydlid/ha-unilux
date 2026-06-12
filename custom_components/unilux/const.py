"""Constants for the Unilux Thermostat integration."""

DOMAIN = "unilux"

# Config entry keys
CONF_DEVICE_ID = "device_id"
CONF_BROKER_HOST = "broker_host"  # local broker IP/hostname (local mode only)
CONF_CONNECTION_MODE = "connection_mode"

# Connection mode values
CONNECTION_MODE_REMOTE = "remote"  # connect to Unilux cloud broker
CONNECTION_MODE_LOCAL = "local"    # connect to user's own MQTT broker

# Unilux cloud MQTT broker (anonymous access, no credentials needed)
CLOUD_BROKER_HOST = "mqapi.uniluxthermostat.com"
CLOUD_BROKER_PORT = 1883

# MQTT topic templates (format with device_id)
TOPIC_TELEMETRY = "{device_id}/v1/devices/me/telemetry"
TOPIC_ATTRIBUTES = "{device_id}/v1/devices/me/attributes"
TOPIC_RPC_REQUEST = "{device_id}/v1/devices/me/rpc/request/"
TOPIC_RPC_RESPONSE = "{device_id}/v1/devices/me/rpc/response/+"
# Device requests shared server attributes (e.g. cloudHost) on connect
TOPIC_ATTRIBUTES_REQUEST = "{device_id}/v1/devices/me/attributes/request/+"
# Response topic: replace + with the request ID the device used
TOPIC_ATTRIBUTES_RESPONSE = "{device_id}/v1/devices/me/attributes/response/{req_id}"

# MQTT identity (device uses these to connect; local broker must accept them)
# Username pattern the thermostat uses when connecting to the MQTT broker.
# Password: none (the device sends username-only CONNECT).
MQTT_USERNAME_TEMPLATE = "Universe-{device_id}"
MQTT_CLIENT_ID_TEMPLATE = "ESP32_bc{device_id_suffix}"  # e.g. ESP32_bcA154 for device_id CA154 (strips leading letter)

# --- Telemetry payload keys (device → broker, periodic) ---
ATTR_ROOM_TEMP = "roomTemp"
ATTR_CHANGE_OVER_TEMP = "changeOverTemp"       # outdoor temp used for auto changeover
ATTR_DEVICE_ID_KEY = "deviceId"
# Humidity — key not confirmed; candidates to probe (see testing guide)
ATTR_HUMIDITY_CANDIDATES = ("humidity", "roomHumidity", "rh", "relHumidity")

# --- Attribute payload keys ---
# Published by device on connect and after RPC acks:
ATTR_SP_VALUE = "spValue"                       # setpoint temperature
ATTR_CONTROL_MODE = "controlMode"              # "On" / "Off"
ATTR_MAIN_MODE = "mainMode"                    # "4P" (4-pipe FCU system type)
ATTR_FAN_MODE = "fanMode"                      # "Auto" / "Low" / "Medium" / "High"
ATTR_FAN_STATUS = "fanStatus"                  # "Off" / "Low" / "Medium" / "High" (actual running state)
ATTR_CHANGE_OVER_MODE = "changeOverMode"        # "Heat" / "Cool" / "Auto"
ATTR_CHANGE_OVER_TEMP_HEATING = "changeOverTempHeating"  # outdoor temp threshold for heat→cool
ATTR_CHANGE_OVER_TEMP_COOLING = "changeOverTempCooling"  # outdoor temp threshold for cool→heat
ATTR_INTERNAL_OFFSET = "internalOffset"        # temperature calibration offset (°C)
ATTR_SWITCHING_DIFF_HEATING = "switchingDiffHeating"
ATTR_SWITCHING_DIFF_COOLING = "switchingDiffCooling"
ATTR_FORCE_VENT = "forceVent"                  # bool — force fan regardless of demand
ATTR_VACATION_HOLD = "vacationHold"            # 0 = off
ATTR_TEMP_UNIT = "tempUnit"                    # "°C" / "°F"
ATTR_TIME_FORMAT = "timeFormat"                # "24hours" / "12hours"
ATTR_PRG_MODE = "prgMode"                      # "No-program" / ...
ATTR_OVERRIDE_STATUS = "overrideStatus"        # bool
ATTR_PRG_NEXT_ENABLE = "prgNextEnable"
ATTR_PRG_NEXT_DAYS_TIME = "prgNextDaysTime"
ATTR_PRG_NEXT_SETPOINT = "prgNextSetpoint"

# Device identity (published once on connect)
ATTR_MODEL = "model"                           # "TA640-FC-ULX"
ATTR_MAC = "mac"
ATTR_WIFI_FW = "wifiFWVersion"
ATTR_MCU_FW = "mcuFWVersion"

# --- RPC SET methods (server → device) ---
RPC_SET_SP_VALUE = "remoteSetSpValue"
RPC_SET_CONTROL_MODE = "remoteSetControlMode"
RPC_SET_CHANGE_OVER_MODE = "remoteSetChangeOverMode"
RPC_SET_FAN_MODE = "remoteSetFanMode"
RPC_SET_FORCE_VENT = "remoteSetForceVent"
RPC_SET_INTERNAL_OFFSET = "remoteSetInternalOffset"
RPC_SET_UPLOAD_FREQ = "remoteSetUploadFreq"

# --- RPC GET methods (server → device, device responds on rpc/response/0) ---
RPC_GET_ATTRIBUTES = "remoteGetAttributes"     # menu settings
RPC_GET_TELEMETRY = "remoteGetTelemetry"       # room temp
RPC_GET_MENU_SET = "remoteGetMenuSet"          # same as attributes
RPC_GET_DEVICE_STATUS = "remoteGetDeviceStatus"  # fan/schedule status (fanStatus, overrideStatus, prgNext*)
RPC_GET_PRG_MODE = "remoteGetPrgMode"

# --- Control mode values ---
CONTROL_MODE_ON = "On"
CONTROL_MODE_OFF = "Off"

# --- Change-over (HVAC) mode values ---
CHANGE_OVER_COOL = "Cool"
CHANGE_OVER_HEAT = "Heat"
CHANGE_OVER_AUTO = "Auto"

# --- Fan mode values ---
FAN_MODE_AUTO = "Auto"
FAN_MODE_LOW = "Low"
FAN_MODE_MEDIUM = "Med"
FAN_MODE_HIGH = "High"

FAN_MODES = [FAN_MODE_AUTO, FAN_MODE_LOW, FAN_MODE_MEDIUM, FAN_MODE_HIGH]
