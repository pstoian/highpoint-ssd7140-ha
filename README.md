# HighPoint SSD7140 for Home Assistant

Monitoring-only companion package for HighPoint SSD7140 NVMe RAID. The Windows collector polls the HighPoint CLI and publishes MQTT. The custom Home Assistant integration consumes the topics and creates native entities.

**Safety:** no RAID creation, deletion, rebuild, initialization, or modification commands. Do not commit collector/config.json. Credentials are plaintext and may briefly appear in the CLI process command line.

## Architecture
Windows HighPoint CLI → Collector → MQTT broker → HACS integration → Home Assistant entities

## Collector setup (tested prototype path)
1. Copy `collector/config.example.json` to `collector/config.json` and fill CLI and MQTT credentials.
2. From the collector directory run `py -m pip install -r requirements.txt`.
3. Test once: `py highpoint_collector.py --once`.
4. Start polling: `py highpoint_collector.py`.

`mqtt_discovery: true` preserves the original prototype behavior (HA MQTT discovery).

## Native HACS integration mode (experimental scaffold)
Set `mqtt_discovery` to `false` in the collector config. In Home Assistant, add **HighPoint SSD7140** via Settings → Devices & services → Add integration, and set the MQTT topic prefix to `highpoint_ssd7140`. The integration subscribes to `/summary`, `/drive/+/state`, and `/availability`.

Do not run both discovery and native integration modes at the same time; that can create duplicate sensors. The native integration scaffold is not yet field-tested. Test in a backup/test instance before replacing the current setup.

## HACS
This repo is a HACS custom repository (not in the HACS default catalog). Add the GitHub repository URL in HACS → Integrations → Custom repositories, category **Integration**.

## Scope
Initial target controller SSD7140, eight NVMe drive ports `1/E1/1` through `1/E1/8`.
