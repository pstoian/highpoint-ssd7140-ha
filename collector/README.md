# HighPoint SSD7140 Windows-to-Home-Assistant Collector (prototype)

Read-only polling of the HighPoint RAID CLI on Windows and MQTT publishing with Home Assistant MQTT discovery.


## Important security note
The CLI requires HighPoint credentials. This prototype stores them in `config.json`, which is plaintext. Keep the folder private and set Windows file permissions appropriately. The CLI may briefly expose the password in the spawned process command line. Do not reuse a sensitive account password. Use a dedicated HighPoint account if the software permits it. The collector does not issue RAID-changing commands.

## Prerequisites
- Windows 10/11, HighPoint RAID Management installed
- `hptraidconf` accessible from Command Prompt (or set the full executable path in config)
- MQTT broker reachable from this Windows host (e.g., Home Assistant Mosquitto add-on)
- Python 3.10+

## Install
1. Copy `config.example.json` to `config.json`.
2. Edit `config.json`: set the HighPoint CLI username/password and MQTT host/user/password.
3. Open Command Prompt in this folder.
4. Install the dependency: `py -m pip install -r requirements.txt`
5. One-shot test: `py highpoint_collector.py --once`
6. If MQTT is configured correctly, Home Assistant should discover sensors. Check Settings > Devices & services > MQTT.
7. Start continuous polling: `py highpoint_collector.py`

## Run the collector
`py highpoint_collector.py` polls at the configured interval (minimum 15 seconds; default 60 seconds).

## Data published
- Controller text, RAID summary, drive inventory: `highpoint_ssd7140/summary`
- Per-drive parsed JSON: `highpoint_ssd7140/drive/1_e1_1/state` and so on
- Availability: `highpoint_ssd7140/availability`
- MQTT discovery: `homeassistant/sensor/.../config` and `homeassistant/binary_sensor/.../config`

## Prototype limitations
- It is an early prototype; test discovery and sensor naming in HA before using it continuously.
- Drive discovery assumes the SSD7140's current `1/E1/1` through `1/E1/8` port IDs.
- SMART Data Units Read/Written are converted to bytes using the NVMe standard 512,000 bytes per unit.
- All Home Assistant temperature sensors are published in Fahrenheit (°F). The collector uses HighPoint’s direct composite Fahrenheit reading when available, converts SMART composite Celsius as a fallback, and converts NVMe Sensor 1/2 from Celsius to Fahrenheit. Zero and unavailable auxiliary sensors are omitted.
- It is monitoring-only. It does not invoke array creation, deletion, initialization, rebuild, or other modification commands.
- A later HACS integration can replace the MQTT bridge after we validate this collector's parsed data.
