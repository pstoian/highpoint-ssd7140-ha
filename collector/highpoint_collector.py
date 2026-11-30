#!/usr/bin/env python3
"""Read-only HighPoint RAID CLI collector -> MQTT with Home Assistant discovery."""
from __future__ import annotations
import argparse, json, logging, re, subprocess, sys, time
from pathlib import Path
from typing import Any

try:
    import paho.mqtt.client as mqtt
except ImportError:
    mqtt = None

LOG = logging.getLogger("highpoint_collector")
DRIVES = [f"1/E1/{i}" for i in range(1, 9)]
DEVICE = {"identifiers": ["highpoint_ssd7140"], "name": "HighPoint SSD7140", "manufacturer": "HighPoint", "model": "SSD7140"}


def run_cli(cfg: dict, command: list[str]) -> str:
    exe = cfg.get("cli_path", "hptraidconf")
    username = cfg.get("username", "")
    password = cfg.get("password", "")
    args = [exe]
    if username: args += ["-u", username]
    if password: args += ["-p", password]
    args += command
    LOG.debug("Running HighPoint command: %s", " ".join([exe] + command))
    cp = subprocess.run(args, capture_output=True, text=True, timeout=int(cfg.get("cli_timeout", 20)), shell=False)
    if cp.returncode != 0:
        raise RuntimeError(f"CLI failed ({cp.returncode}): {cp.stderr.strip() or cp.stdout.strip()}")
    return cp.stdout


def parse_device(text: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    labels = {
        "Model Number": "model", "Mode Number": "model", "Serial Number": "serial",
        "Firmware Version": "firmware", "Capacity(GB)": "capacity_gb", "TotalFree(GB)": "free_gb",
        "Status": "status", "Flag": "flag", "PCIe Width": "pcie_width", "PCIe Speed": "pcie_speed",
        "Temperature (F)": "temperature_f", "Warning Composite Temperature Threshold (F)": "warning_temp_f",
        "Critical Composite Temperature Threshold (F)": "critical_temp_f",
        "SED Capable": "sed_capable", "SED Type": "sed_type", "Secured": "secured",
    }
    for line in text.splitlines():
        # HighPoint prints multiple labeled fields on the same line for Status/Flag and Capacity/Free.
        sm = re.search(r"Status:\s*(.*?)\s+Flag:\s*(\S+)", line)
        if sm:
            result["status"] = sm.group(1).strip()
            result["flag"] = sm.group(2).strip()
        cm = re.search(r"Capacity\(GB\):\s*([\d.]+)\s+TotalFree\(GB\):\s*([\d.]+)", line)
        if cm:
            result["capacity_gb"] = float(cm.group(1))
            result["free_gb"] = float(cm.group(2))
        m = re.match(r"^\s*([^:]+?)\s*:\s*(.*?)\s*$", line)
        if not m: continue
        key, value = m.group(1).strip(), m.group(2).strip()
        if key in labels:
            dest = labels[key]
            if dest in ("status", "flag") and "Flag:" in line:
                continue
            if dest in ("capacity_gb", "free_gb", "temperature_f", "warning_temp_f", "critical_temp_f"):
                try: result[dest] = float(value)
                except ValueError: pass
            elif dest == "pcie_width":
                mm = re.search(r"x(\d+)", value, re.I)
                if mm: result[dest] = int(mm.group(1))
            elif dest == "pcie_speed":
                mm = re.search(r"Gen\s*(\d+)", value, re.I)
                if mm: result["pcie_generation"] = int(mm.group(1))
                result[dest] = value
            else: result[dest] = value
        # SMART fields below the divider are parsed independently
        smart_labels = {
            "Critical Warning": "critical_warning", "Composite Temperature (C)": "temperature_c",
            "Available Spare": "available_spare_pct", "Available Spare Threshold": "spare_threshold_pct",
            "Percentage Used": "percentage_used", "Data Units Read": "data_units_read_raw",
            "Data Units Written": "data_units_written_raw", "Host Read Commands": "host_read_commands_raw",
            "Host Write Commands": "host_write_commands_raw", "Controller Busy Time": "controller_busy_time_raw",
            "Power Cycles": "power_cycles_raw", "Power On Hours": "power_on_hours_raw",
            "Unsafe Shutdowns": "unsafe_shutdowns_raw", "Media and Data Integrity Errors": "media_errors_raw",
            "Number of Error Information Log Entries": "error_log_entries_raw",
            "Warning Temperature Time": "warning_temperature_time_raw",
            "Critical Composite Temperature Time": "critical_temperature_time_raw",
        }
        if key in smart_labels: result[smart_labels[key]] = value
        tm = re.match(r"Temperature Sensor (\d+) \(C\)", key)
        if tm: result[f"temperature_sensor_{tm.group(1)}_c"] = value
    # Normalize percentage fields to numeric values.
    for k in ("available_spare_pct", "spare_threshold_pct", "percentage_used"):
        if k in result:
            try: result[k] = float(str(result[k]).replace("%", "").strip())
            except (ValueError, TypeError): result.pop(k, None)
    # Normalize hex-formatted SMART counters to integers.
    for key in list(result):
        if key.endswith("_raw"):
            raw = result.pop(key)
            normalized = key[:-4]
            try: result[normalized] = int(str(raw), 16) if str(raw).lower().startswith("0x") else int(raw)
            except (ValueError, TypeError): result[normalized] = raw
    # NVMe Data Units are 512,000 bytes per unit.
    for k in ("data_units_read", "data_units_written"):
        if isinstance(result.get(k), int): result[k + "_bytes"] = result[k] * 512000
    # Normalize all temperature entities to Fahrenheit for Home Assistant.
    # Prefer HighPoint's directly reported composite Fahrenheit value; otherwise
    # convert the SMART composite Celsius value. SMART auxiliary sensors are C.
    if "temperature_f" not in result and "temperature_c" in result:
        try: result["temperature_f"] = (float(result["temperature_c"]) * 9.0 / 5.0) + 32.0
        except (ValueError, TypeError): result.pop("temperature_f", None)
    result.pop("temperature_c", None)
    for key in list(result):
        if key.startswith("temperature_sensor_") and key.endswith("_c"):
            try:
                c_value = float(result.pop(key))
                result[key[:-2] + "_f"] = (c_value * 9.0 / 5.0) + 32.0
            except (ValueError, TypeError):
                result.pop(key, None)
    # Convert hex warning bit field if present.
    if isinstance(result.get("critical_warning"), str):
        try: result["critical_warning"] = int(result["critical_warning"], 16)
        except ValueError: pass
    for k in list(result):
        if k.startswith("temperature_sensor_") and k.endswith("_f"):
            try: result[k] = round(float(result[k]), 1)
            except (TypeError, ValueError): result.pop(k, None)
    return result


def parse_device_list(text: str) -> list[dict[str, Any]]:
    drives = []
    for line in text.splitlines():
        m = re.match(r"^\s*(1/E1/\d+)\s+\S+\s+([\d.]+)\s+\S+\s+\S+\s+(\S+)\s+(.+?)\s*$", line)
        if m:
            drives.append({"id": m.group(1), "capacity_gb": float(m.group(2)), "status": m.group(3), "model": m.group(4).strip()})
    return drives


def parse_array(text: str) -> dict[str, Any]:
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+\S+\s+([\d.]+)\s+(RAID\d+)\s+(\S+)\s+\S+\s+\S+\s+\S+\s+(.+?)\s*$", line)
        if m:
            return {"array_id": m.group(1), "capacity_gb": float(m.group(2)), "raid_type": m.group(3), "status": m.group(4), "name": m.group(5).strip()}
    return {"array_status": "unknown"}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", s.lower()).strip("_")


def sensor_definitions(drive_id: str, data: dict) -> list[tuple[str, str, str, str, str]]:
    """Returns (key, name, unit, device_class, state_class) tuples."""
    prefix = f"SSD {drive_id.split('/')[-1]}"
    defs = [
        ("temperature_f", f"{prefix} Composite Temperature", "°F", "temperature", "measurement"),
        ("temperature_sensor_1_f", f"{prefix} Temperature Sensor 1", "°F", "temperature", "measurement"),
        ("temperature_sensor_2_f", f"{prefix} Temperature Sensor 2", "°F", "temperature", "measurement"),
        ("percentage_used", f"{prefix} Lifetime Used", "%", "", "measurement"),
        ("available_spare_pct", f"{prefix} Available Spare", "%", "", "measurement"),
        ("data_units_read_bytes", f"{prefix} Data Units Read", "B", "data_size", "total_increasing"),
        ("data_units_written_bytes", f"{prefix} Data Units Written", "B", "data_size", "total_increasing"),
        ("host_read_commands", f"{prefix} Host Read Commands", "commands", "", "total_increasing"),
        ("host_write_commands", f"{prefix} Host Write Commands", "commands", "", "total_increasing"),
        ("controller_busy_time", f"{prefix} Controller Busy Time", "min", "", "total_increasing"),
        ("power_cycles", f"{prefix} Power Cycles", "cycles", "", "total_increasing"),
        ("power_on_hours", f"{prefix} Power On Hours", "h", "", "total_increasing"),
        ("unsafe_shutdowns", f"{prefix} Unsafe Shutdowns", "shutdowns", "", "total_increasing"),
        ("media_errors", f"{prefix} Media Errors", "errors", "", "total_increasing"),
        ("error_log_entries", f"{prefix} Error Log Entries", "entries", "", "total_increasing"),
        ("pcie_width", f"{prefix} PCIe Width", "lanes", "", "measurement"),
        ("pcie_generation", f"{prefix} PCIe Generation", "generation", "", "measurement"),
        ("capacity_gb", f"{prefix} Capacity", "GB", "", "measurement"),
    ]
    return [d for d in defs if d[0] in data and data[d[0]] is not None]


def publish_discovery(client, cfg: dict, drive_id: str, data: dict) -> None:
    base = cfg.get("discovery_prefix", "homeassistant").rstrip("/")
    node = "highpoint_ssd7140"
    drive_slug = slug(drive_id.replace("/", "_"))
    device = {**DEVICE, "identifiers": [f"highpoint_ssd7140_{drive_slug}"], "name": f"HighPoint SSD7140 SSD {drive_id.split('/')[-1]}", "via_device": "highpoint_ssd7140"}
    for key, name, unit, device_class, state_class in sensor_definitions(drive_id, data):
        uid = f"highpoint_ssd7140_{drive_slug}_{key}"
        payload = {"name": name, "unique_id": uid, "state_topic": f"{node}/drive/{drive_slug}/state", "value_template": f"{{{{ value_json.{key} }}}}", "availability_topic": f"{node}/availability", "device": device, "entity_category": "diagnostic" if key in ("pcie_width", "pcie_generation") else None}
        if unit: payload["unit_of_measurement"] = unit
        if device_class: payload["device_class"] = device_class
        if state_class: payload["state_class"] = state_class
        if key.endswith("_bytes") and device_class == "data_size": payload["suggested_display_precision"] = 0
        if payload.get("entity_category") is None: payload.pop("entity_category", None)
        topic = f"{base}/sensor/{uid}/config"
        client.publish(topic, json.dumps(payload), qos=1, retain=True)
    # Serial/model/firmware as diagnostic text sensors.
    for key in ("serial", "model", "firmware", "status", "flag", "pcie_speed"):
        if key not in data: continue
        uid = f"highpoint_ssd7140_{drive_slug}_{key}"
        payload = {"name": f"SSD {drive_id.split('/')[-1]} {key.replace('_',' ').title()}", "unique_id": uid, "state_topic": f"{node}/drive/{drive_slug}/state", "value_template": f"{{{{ value_json.{key} }}}}", "availability_topic": f"{node}/availability", "entity_category": "diagnostic", "device": device}
        client.publish(f"{base}/sensor/{uid}/config", json.dumps(payload), qos=1, retain=True)
    # SMART critical warning binary sensor.
    uid = f"highpoint_ssd7140_{drive_slug}_critical_warning"
    payload = {"name": f"SSD {drive_id.split('/')[-1]} Critical Warning", "unique_id": uid, "state_topic": f"{node}/drive/{drive_slug}/state", "value_template": "{{ value_json.critical_warning | int != 0 }}", "availability_topic": f"{node}/availability", "payload_on": "True", "payload_off": "False", "device_class": "problem", "device": device}
    client.publish(f"{base}/binary_sensor/{uid}/config", json.dumps(payload), qos=1, retain=True)


def main():
    ap = argparse.ArgumentParser(description="Read-only HighPoint SSD7140 -> MQTT/Home Assistant collector")
    ap.add_argument("--config", default="config.json", help="JSON configuration file")
    ap.add_argument("--once", action="store_true", help="Collect and publish once, then exit")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if mqtt is None:
        print("Missing dependency. Run: py -m pip install -r requirements.txt", file=sys.stderr); sys.exit(2)
    cfg_path = Path(args.config)
    if not cfg_path.exists(): print(f"Config not found: {cfg_path}. Copy config.example.json to config.json and edit it.", file=sys.stderr); sys.exit(2)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    mqtt_cfg = cfg.get("mqtt", {})
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cfg.get("mqtt_client_id", "highpoint_ssd7140_collector"))
    if mqtt_cfg.get("username"): client.username_pw_set(mqtt_cfg["username"], mqtt_cfg.get("password"))
    client.connect(mqtt_cfg.get("host", "127.0.0.1"), int(mqtt_cfg.get("port", 1883)), int(cfg.get("mqtt_keepalive", 30)))
    client.loop_start()
    poll = max(15, int(cfg.get("poll_interval_seconds", 60)))
    node = "highpoint_ssd7140"
    try:
        while True:
            try:
                client.publish(f"{node}/availability", "online", qos=1, retain=True)
                # Controller list, physical-drive list, and array report.
                controller_text = run_cli(cfg, ["query", "controllers"])
                devices_text = run_cli(cfg, ["query", "devices"])
                arrays_text = run_cli(cfg, ["query", "arrays"])
                device_list = parse_device_list(devices_text)
                array_info = parse_array(arrays_text)
                # Card/array summary JSON topic (raw text retained for troubleshooting, credentials never included).
                summary = {"controller_text": controller_text, "array": array_info, "devices": device_list, "collected_at": int(time.time())}
                client.publish(f"{node}/summary", json.dumps(summary), qos=1, retain=True)
                # Array status and capacity discovery (optional for native HACS integration mode).
                if cfg.get("mqtt_discovery", True):
                    arr_device = {**DEVICE, "name": "HighPoint SSD7140 RAID Array", "identifiers": ["highpoint_ssd7140_array"], "via_device": "highpoint_ssd7140"}
                    for key, name, unit, dc, sc in [("capacity_gb", "RAID Array Capacity", "GB", "data_size", "measurement")]:
                        if key not in array_info: continue
                        uid = f"highpoint_ssd7140_array_{key}"
                        payload = {"name": name, "unique_id": uid, "state_topic": f"{node}/summary", "value_template": f"{{{{ value_json.array.{key} }}}}", "availability_topic": f"{node}/availability", "unit_of_measurement": unit, "device_class": dc, "state_class": sc, "device": arr_device}
                        client.publish(f"{cfg.get('discovery_prefix','homeassistant').rstrip('/')}/sensor/{uid}/config", json.dumps(payload), qos=1, retain=True)
                    for key in ("raid_type", "status", "name"):
                        if key not in array_info: continue
                        uid = f"highpoint_ssd7140_array_{key}"
                        payload = {"name": f"RAID Array {key.replace('_',' ').title()}", "unique_id": uid, "state_topic": f"{node}/summary", "value_template": f"{{{{ value_json.array.{key} }}}}", "availability_topic": f"{node}/availability", "entity_category": "diagnostic", "device": arr_device}
                        client.publish(f"{cfg.get('discovery_prefix','homeassistant').rstrip('/')}/sensor/{uid}/config", json.dumps(payload), qos=1, retain=True)
                    # Register the parent controller device so the array and SSD devices can be linked to it.
                    controller_uid = "highpoint_ssd7140_controller_present"
                    controller_payload = {"name": "Controller Detected", "unique_id": controller_uid,
                        "state_topic": f"{node}/summary", "availability_topic": f"{node}/availability",
                        "value_template": "{{ \'HighPoint NVMe RAID Controller\' }}", "device": DEVICE, "entity_category": "diagnostic"}
                    client.publish(f"{cfg.get('discovery_prefix','homeassistant').rstrip('/')}/sensor/{controller_uid}/config", json.dumps(controller_payload), qos=1, retain=True)
                for drive in device_list:
                    did = drive["id"]
                    detail_text = run_cli(cfg, ["query", "devices", did])
                    parsed = parse_device(detail_text)
                    parsed.update({"drive_id": did, "list_status": drive.get("status"), "collected_at": int(time.time())})
                    client.publish(f"{node}/drive/{slug(did.replace('/','_'))}/state", json.dumps(parsed), qos=1, retain=True)
                    if cfg.get("mqtt_discovery", True):
                        publish_discovery(client, cfg, did, parsed)
                LOG.info("Collected controller, array, and %d drive(s)", len(device_list))
            except Exception as ex:
                LOG.error("Collection failed: %s", ex)
                client.publish(f"{node}/availability", "offline", qos=1, retain=True)
            if args.once: break
            time.sleep(poll)
    finally:
        client.publish(f"{node}/availability", "offline", qos=1, retain=True)
        client.loop_stop(); client.disconnect()

if __name__ == "__main__": main()
