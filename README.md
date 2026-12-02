# HighPoint SSD7140 for Home Assistant

A monitoring-only package for the HighPoint SSD7140 NVMe RAID controller.

The Windows collector polls the HighPoint CLI and publishes controller, array, and drive information to MQTT. Home Assistant can consume that information using either MQTT Discovery or the optional native HACS integration.

**Safety:** This package is read-only. It does not issue RAID creation, deletion, rebuild, initialization, or modification commands. Do not commit `collector/config.json`. Credentials are stored in plaintext in that file and may briefly appear in the CLI process command line.

## Release notes

### 0.1.2

- Fix drive identifier matching for native integration entities.
- Use the Home Assistant controller device ID for parent-device relationships.
- Schedule MQTT coordinator updates safely on the Home Assistant event loop.
- Validate native integration entities and live SSD data in a separate test instance.

## Architecture

Windows HighPoint CLI -> Python Collector -> MQTT broker -> Home Assistant

## Two operating modes

Choose one mode. Do not enable both simultaneously, because that can create duplicate entities.

### Mode 1: MQTT Discovery (tested prototype)

This is the original working setup.

1. Copy `collector/config.example.json` to `collector/config.json`.
2. Configure the HighPoint CLI and MQTT connection details.
3. Leave `"mqtt_discovery": true`.
4. Change into the collector directory: `cd collector`.
5. Install dependencies:

   `py -m pip install -r requirements.txt`

6. Test a single collection:

   `py highpoint_collector.py --once`

7. Start continuous polling:

   `py highpoint_collector.py`

The collector publishes MQTT Discovery configuration and sensor data directly to Home Assistant.

### Mode 2: Native HACS integration (tested in a test environment)

This mode lets the custom integration create native Home Assistant entities.

1. Open a PowerShell terminal in the repository's `collector` directory.
2. Set `"mqtt_discovery": false` in `config.json`.
3. Start the collector.
4. In Home Assistant, go to **Settings -> Devices & services -> Add integration**.
5. Search for **HighPoint SSD7140**.
6. Enter the MQTT topic prefix:

   `highpoint_ssd7140`

The integration subscribes to these MQTT topics:

- `highpoint_ssd7140/summary`
- `highpoint_ssd7140/drive/+/state`
- `highpoint_ssd7140/availability`

The collector must remain running for the integration to receive updated data.

**Test status:** The native integration has been validated in a separate test Home Assistant instance with 10 devices, 204 entities, and live SSD data. This is test-environment validation, not a claim of broad production or hardware compatibility. Test in a backup or test instance before replacing a working installation.

## HACS installation

This repository is a custom HACS repository and is not currently part of the HACS default catalog.

1. Open HACS.
2. Open Integrations.
3. Open the menu and select Custom repositories.
4. Add this repository URL:

   `https://github.com/pstoian/highpoint-ssd7140-ha`

5. Select **Integration** as the category.

## Scope

Initial target:

- HighPoint SSD7140 RAID controller
- Eight NVMe drive ports: `1/E1/1` through `1/E1/8`
- Monitoring and reporting only
