"""Check the credential-free GigBuddy IDEA against the official Mosaico layout."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

project = Path(__file__).resolve().parent
build = project / "build"
utils = project.parent / ".tools/mosaico-utils"
inspector = utils / "ESP-Iris/components/esp_iris/tools/esp_iris.py"
bundle = build / "GigBuddy-system-update.irisfw"
manifest = json.loads(subprocess.check_output([sys.executable, inspector, "bundle", "inspect", bundle]))
config = json.loads((build / "config/sdkconfig.json").read_text())
description = json.loads((build / "project_description.json").read_text())
assert description["project_name"] == "GigBuddy" and description["target"] == "esp32s31"
assert manifest["release"] == description["project_version"]
assert config["ESP_IRIS_FIRMWARE_ROLE"] == 1 and not config["ESP_IRIS_OTA"]
assert all(not config[key] for key in ("MYBOT_APP_CERT", "GIGBUDDY_DEVICE_KEY",
                                       "MYBOT_WIFI_SSID", "MYBOT_WIFI_PASSWORD"))
table, application = manifest["components"]
assert table["kind"] == "partition_table" and application["kind"] == "application"
factory_table = (utils / "firmware/recovery/partition-table.bin").read_bytes().ljust(4096, b"\xff")
assert table["sha256"] == hashlib.sha256(factory_table).hexdigest()
assert application["target_offset"] == 0x210000
assert application["sha256"] == hashlib.sha256((build / description["app_bin"]).read_bytes()).hexdigest()
print(f"Verified {bundle.name}, version {manifest['release']}")
