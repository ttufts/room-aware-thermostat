"""Flash the thermostat panel over USB, refusing any other board.

Finds the CH340 (WCH 1a86:7522) port whose ESP32-S3 has the thermostat panel's MAC, then writes the
ESPHome factory image at 0x0. 115200 baud: this CH340K drops bytes at 460800 and above.

    export THERMOSTAT_MAC=aa:bb:cc:dd:ee:ff
    .venv/bin/python serial-flash.py                    # flash the last compiled firmware
    .venv/bin/python serial-flash.py --firmware X.bin   # flash a specific factory image
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from serial.tools import list_ports

MAC = os.environ.get("THERMOSTAT_MAC", "").lower()   # your panel's MAC (esptool read-mac prints it)
HERE = Path(__file__).resolve().parent
DEFAULT_FW = HERE / ".esphome/build/thermostat/build/firmware.factory.bin"

ap = argparse.ArgumentParser()
ap.add_argument("--firmware", type=Path, default=DEFAULT_FW)
args = ap.parse_args()
if not re.fullmatch(r"([0-9a-f]{2}:){5}[0-9a-f]{2}", MAC):
    sys.exit("Set THERMOSTAT_MAC to your panel's MAC address, e.g. THERMOSTAT_MAC=aa:bb:cc:dd:ee:ff")
if not args.firmware.is_file():
    sys.exit(f"No firmware at {args.firmware}: compile first")

esptool = [sys.executable, "-m", "esptool", "--chip", "esp32s3", "--baud", "115200"]
port = None
for dev in list_ports.comports():
    if (dev.vid, dev.pid) != (0x1A86, 0x7522):
        continue
    r = subprocess.run(esptool + ["--port", dev.device, "read-mac"], capture_output=True, text=True, timeout=60)
    if r.returncode == 0 and re.search(r"MAC:\s*" + re.escape(MAC) + r"\b", r.stdout):
        port = dev.device
        break
    print(f"skipping {dev.device}: not the thermostat panel", flush=True)
if port is None:
    sys.exit(f"Refusing: no CH340 port with MAC {MAC}")

print(f"Thermostat panel {MAC} on {port}; flashing {args.firmware.name}", flush=True)
subprocess.run(esptool + ["--port", port, "write-flash", "0x0", str(args.firmware)], check=True)
