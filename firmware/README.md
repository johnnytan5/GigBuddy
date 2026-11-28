# GigBuddy firmware for ESP-Mosaico

The AI button or a tap on Buddy starts a technician visit through GigBuddy's device API. The ESP32-S31 joins the assigned Agora channel over duplex WHIP. The server starts the cloud voice agent and gives it access to the job tools over MCP. The board handles microphone and speaker audio, the touch screen, signatures and the BMI270 fall check.

This firmware builds on the Mosaico MyBot audio stack. [Upstream provenance](SOURCE.md) · [Third-party components](THIRD_PARTY.md)

## Run GigBuddy as a Mosaico IDEA

Keep the board in Vibe Mode for installation. The IDEA builds the technician app from `main/` and embeds its LVGL screens in the application image. It uses the onboard ES8311 microphone and speaker for Agora. USB is reserved for the Mosaico installer and diagnostics while the IDEA runs. [Official IDEA development guide](https://mosaico.ai/en/guide/develop)

From `firmware/`, prepare the MyBot dependencies, the official Mosaico packaging tools and their Python environment.

```sh
python3 scripts/bootstrap.py --install-idf --idea
python3 -m venv .tools/idea-python
.tools/idea-python/bin/python -m pip install -r .tools/mosaico-utils/ESP-Iris/components/esp_iris/tools/requirements.lock
bash scripts/idf.sh --idea system-update-bundle
.tools/idea-python/bin/python idea/check_bundle.py
```

The resulting file is `idea/build/GigBuddy-system-update.irisfw`. This build excludes `sdkconfig.local`. The dashboard, Wi-Fi setup and local hardware can start without cloud credentials. For live visits, fill in the private settings listed below and run `bash scripts/idf.sh --idea --private system-update-bundle`. That package lives in `idea/build-private/` and contains device credentials. Keep it local.

Install the chosen bundle over USB with the official project tool. The example installs the credential-free build.

```sh
python3 .tools/mosaico-utils/mosaico-tools/mosaico.py iris system-update --bundle idea/build/GigBuddy-system-update.irisfw
python3 .tools/mosaico-utils/mosaico-tools/mosaico.py iris device-status --inventory
```

After reboot the device should identify as `GigBuddy`, version `0.1.0`, in application mode. This is a local installation. The six-digit download codes on the Mosaico site belong to IDEA Center listings.

On the factory Hello + Vibe Mode 0.4.1 image, the installer can commit the larger app slot and then report `ESP_ERR_OTA_VALIDATE_FAILED` because it still has the old slot size in memory. If this occurs, check the installer log for “partition table committed and verified” and the image-length error. Compare the live partition-table hash with the verified bundle. When they match, restart using `mosaico.py iris restart` and check the application identity and health before considering another transfer.

## Download the build environment

ESP-IDF, the compiler, Python environment, third-party dependencies and build
outputs are **not included in this repository**. They are downloaded into this
project's own ignored directories. No neighboring project or global ESP-IDF
installation needs to be changed or activated.

The documented host is macOS. Install Python 3.10 or newer, Git, CMake, Ninja
and Xcode Command Line Tools. The host tests need Clang with ASan/UBSan support.
With Homebrew, install the additional tools using:

```sh
brew install python cmake ninja
```

If Xcode Command Line Tools are not already installed:

```sh
xcode-select --install
```

From the GigBuddy repository root, install the pinned environment for this application.

```sh
cd firmware
python3 scripts/bootstrap.py --install-idf
```

Network access to GitHub, Espressif's download servers, the ESP Component
Registry and Python package indexes is required. Allow several gigabytes of
free disk space for the SDK, toolchain, downloaded components and build.

| Dependency | Exact revision |
| --- | --- |
| ESP-IDF | `7b9cc1ac79f865983f59bb8ff3ff43eb74ff1dbe` |
| Mosaico BSP | `a7a93d290be28d18fbfd32361c90aa20b0cd1c67` |
| Agora WebRTC reference | `b57d626c9a885c75a216a5b2deccc6bc2fe2e045` |

The bootstrap applies the two existing integration patches: the compatible
`esp_codec_dev` requirement and the ES8311 DAC-reference configuration used by
software AEC. See [THIRD_PARTY.md](THIRD_PARTY.md) for their details and licenses.
The wrapper checks the pinned ESP-IDF commit and uses version `6.2.0`. This is
an experimental ESP32-S31 target; an arbitrary stable or latest SDK is not a
substitute for the pinned revision.

Registry component versions and hashes are retained in `dependencies.lock`.
The wrapper loads `scripts/component-constraints.txt` to prevent automatic
upgrades when conditional display dependencies are resolved on first setup.
Keep both files when cloning or exporting this application.

| Local directory | Created by | Contents |
| --- | --- | --- |
| `.tools/esp-idf/` | bootstrap | Pinned SDK checkout |
| `.tools/espressif/` | bootstrap | Compiler, ROM files and Python environment |
| `third_party/` | bootstrap | Pinned BSP and WebRTC source with integration patches |
| `managed_components/` | ESP-IDF component manager | Registry components |
| `build/` | firmware build | Configuration, object files, firmware and logs |
| `build-ui-host/` | UI tests | Host binaries and generated previews |

These directories are ignored by Git. Bootstrap again after a new clone;
Python environments and build directories contain paths to their own clone.

## Configure and build

You can build the firmware and run the host tests before the backend is deployed. An unconfigured image supports local hardware functions and shows which voice settings are missing when you press AI.

Once the service is available, create the private settings file if it does not already exist.

```sh
test -f sdkconfig.local || install -m 600 sdkconfig.local.example sdkconfig.local
```

| Firmware setting | Where its value comes from |
| --- | --- |
| `CONFIG_GIGBUDDY_API_BASE` | The deployed GigBuddy HTTPS base URL with a publicly trusted certificate. The firmware appends `/device/{id}` and the route. |
| `CONFIG_GIGBUDDY_DEVICE_ID` | A unique, stable device name, such as `mosaico-01`. The server uses it to route job screens and MCP tools. Use letters, digits, underscores or hyphens. |
| `CONFIG_GIGBUDDY_DEVICE_KEY` | Same value as the server's `DEVICE_KEY`. Sent only to the device API as `X-Device-Key`. |
| `CONFIG_MYBOT_APP_ID`, `CONFIG_MYBOT_APP_CERT` | The server's `AGORA_APP_ID` and matching `AGORA_APP_CERT`, each 32 hex characters. The board checks the App ID from session start and signs its WHIP JWT locally. |
| `CONFIG_MYBOT_WHIP_BASE_URL` | The Agora duplex WHIP gateway for the project. The template contains the upstream AP gateway. |

Set **`ENABLE_STRING_UID=true`** in the server environment for this firmware. The WHIP URL uses `stringuid`. The current server subscribes agent `1000` to device `1001` in its newly assigned channel. The device uses the channel and UIDs from each start response. The LLM provider key, MCP token and Agora REST credentials belong on the server. [Agent configuration](../server/app/convoai.py) · [Agora UID types](https://docs.agora.io/en/api-reference/faq/integration/string_uid)

Wi-Fi can be provisioned on the touch screen. The build wrapper reapplies `sdkconfig.local` when building. Rebuild after changing these values and keep private settings, build directories and credentialed binaries out of Git.

Configure the preview target and build through the project wrapper:

```sh
bash scripts/idf.sh --preview set-target esp32s31
bash scripts/idf.sh build
```

The first configuration downloads the managed components. The resulting
application is `build/mosaico_mybot.bin`, with its ELF, bootloader and partition
table alongside it. Building does not flash a device or start a cloud session.

This is a standalone application with its own partition table. Choose and
validate an installation/recovery process for your board before replacing an
existing factory Mosaico installation.

For a board already installed with this application's partition layout, enter
download mode and select the actual download-mode serial port for an
application-only update:

```sh
bash scripts/idf.sh -p /dev/cu.usbmodemDOWNLOAD app-flash
```

Find the newly enumerated runtime CDC port after boot:

```sh
ls /dev/cu.*
bash scripts/idf.sh -p /dev/cu.usbmodemRUNTIME monitor --no-reset
```

Replace the example port names with your actual ports. Exit the monitor with
Ctrl+]. Use a data-capable cable on the board's USB connector.

## Run the tests

After the managed components are present, run the firmware and UI checks from this directory.

```sh
bash tests/host/run_gigbuddy_tests.sh
bash tests/host/run_aec_tests.sh
bash tests/ui/run_ui_tests.sh
```

The host suites exercise the session lifecycle, authenticated device requests, screen parsing, signature strokes, fall traces, audio routing, and the production LVGL touch callbacks. The renderer writes the device screens to `build-ui-host/previews/`. If Apple's AddressSanitizer stalls during process startup, run the host suites with UndefinedBehaviorSanitizer.

```sh
SANITIZERS=undefined bash tests/host/run_aec_tests.sh
cmake -S tests/ui -B build-ui-host -DUI_SANITIZERS=undefined
UBSAN_OPTIONS=halt_on_error=1 bash tests/ui/run_ui_tests.sh
```

## Run a visit

1. Connect the Mosaico to Wi-Fi and press the orange AI button or tap Buddy. The device waits for a valid clock, calls `POST /device/{id}/session/start`, checks the returned identity and joins the assigned channel. `GB_SESSION` logs the channel, device UID, agent UID and agent ID. An HTTP 401 on the device API points to the GigBuddy key. A WHIP 401 points to the Agora project credentials or gateway.
2. Start a test job by voice, answer the consent prompt, then ask for the next step. The device polls `/screen?since=<version>` every second during a visit and every five seconds when idle. A 204 keeps the current screen and any signature strokes. The **Chat** button shows the latest messages supplied by the agent.
3. For extra work, review the item and price, then tap **Approve** or **Reject**. The first tap locks both buttons while the request is pending. On a connection error the device offers a retry.
4. Review the agreement line items and total, tap **Add signature**, draw in the pad, then tap **Sign**. The signed PDF URL becomes a scannable QR. An already-signed reply recovers the same URL. **Home** returns to the dashboard and **Job** reopens the current card.
5. Press the AI button again to stop. Audio closes locally and the device requests `/session/stop`. It retries an unconfirmed stop when connectivity returns. Starting another visit uses a fresh server-assigned channel.

In the current backend, signing closes the job and transcript storage on Stop looks up an open job. A local sign-then-stop run retained the PDF and saved zero transcript rows. The server needs to associate consent and transcript history with the job for that session after it closes. [Signing](../server/app/agreement.py) · [Transcript storage](../server/app/device_api.py)

The BMI270 samples acceleration at 50 Hz on the BSP's shared I²C bus. A free fall followed by impact and stillness triggers vibration and a local prompt. An online board reports the event to `/fall` and prioritizes polling for the alert. Tapping **I'm OK** requests cancellation. The server owns the escalation timer and supervisor notification. An offline board displays that it could not send an alert. Tune the `CONFIG_GIGBUDDY_FALL_*` thresholds on the actual clip and mount using `CONFIG_GIGBUDDY_IMU_LOG=y` and controlled bench traces before relying on detection.

Tap **Buddy** to open the full-screen animated avatar. **Home** returns to the dashboard. A labelled photo request opens the camera card. Tap **Snap** or say “snap” to take the picture with the left-slot camera.

For an existing build cache, disable `ESP_SYSTEM_ALLOW_RTC_FAST_MEM_AS_HEAP` and set `LV_MEM_POOL_EXPAND_SIZE_KILOBYTES=512` in the SDK configuration. The S31 echo canceller uses vector loads that fault on RTC memory. Fresh builds apply this setting automatically.

The board uses PSRAM for the job UI pool, signature canvas and large audio buffers. The ES8311 uplink and downlink use 48 kHz mono Opus. Wi-Fi provisioning, brightness, battery status and the USB audio path use the upstream BSP and drivers.

## Echo cancellation

The ES8311 supplies a digital DAC reference; ESP-SR performs software echo
cancellation. The board documentation lists an ES8311 codec and NS4150B speaker
amplifier, without a dedicated AEC processor. The implementation follows the
[ESP32-S31 ESP-SR AEC guide](https://docs.espressif.com/projects/esp-sr/zh_CN/latest/esp32s31/acoustic_echo_cancellation/README.html)
and the installed `esp_codec_dev` ES8311 driver's `no_dac_ref` contract.
See the official [Mosaico V1.2 board guide](https://docs.espressif.com/projects/esp-dev-kits/zh_CN/latest/esp32s31/esp-mosaico/user_guide.html).

The capture path is:

```text
ES8311 REG44=0x58, no_dac_ref=false
  -> 48 kHz / 16-bit stereo [ADC microphone, DAC reference], shared sample clock
  -> esp_ae_rate_cvt: both channels together, 48 -> 16 kHz
  -> ESP-SR AEC_MODE_FD_HIGH_PERF, one mic + one ref, NLP=AGGR
  -> esp_ae_rate_cvt: clean mono, 16 -> 48 kHz
  -> 48 kHz mono Opus uplink, 20 ms packets
```

Capture uses blocking I2S reads without a second software pacing clock. It
collects complete AEC chunks and returns real processed audio without padding
short reads with silence. The filter, both resamplers, and queued samples reset
between conversations. Missing reference configuration and processing failures
stop capture with an explicit error. The previous independent software playback
reference FIFO and sample-dropping/repeating rate conversion have been removed.

Every five seconds, `AEC stats` logs microphone/reference/output RMS, active
reference frames, microphone clipping, processing time and queued duration.
During speaker playback, `ref_rms` and `ref_active` must rise. These counters
diagnose routing and load; the RMS values alone do not establish echo reduction
or measure ERLE, particularly during double talk.

For an acoustic A/B comparison, enable `CONFIG_MYBOT_AEC_BYPASS=y` in menuconfig
and build a diagnostic firmware. This preserves mic/ref capture and resampling
while bypassing cancellation, and prints an explicit bypass warning at boot.
Disable it for normal firmware; its default is off.

Real-device acceptance should compare normal and bypass firmware at the same
distance, room conditions and volume:

| Scenario | Check |
| --- | --- |
| Bot speaks, user silent | DAC reference is present; the uplink recording has substantially less bot playback and does not trigger self-replies. |
| User speaks, bot silent | Speech remains clear, continuous and intelligible. |
| Both speak | The user can interrupt; AEC must preserve the user's speech during playback. |
| Low, medium and high speaker volume | Check residual echo and `mic_clip`; repeat after Stop/Start to verify filter reset. |

Host regression tests run the actual capture and AEC routing code with mocked
codec, AEC and resampling APIs:

```sh
bash tests/host/run_aec_tests.sh
```

They check paired channel order, arbitrary input splits and output frame sizes,
continuity, reset and initialization failures, missing reference configuration,
processing failures and queue overflow under ASan/UBSan. They exercise normal
and bypass builds at AEC chunk sizes 160, 256 and 512. They verify software
routing and memory safety, while acoustic performance requires the board tests.
