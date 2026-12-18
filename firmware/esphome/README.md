# Thermostat firmware (ESPHome + LVGL)

Runs on the CrowPanel Advance 5.0" **V1.3** (ESP32-S3 N16R8) with the base board
on its I2C-OUT. ESPHome 2026.10.1.

| File | What |
|---|---|
| `thermostat.yaml` | The device: Wi-Fi, API, OTA, packages |
| `common/crowpanel-v13.yaml` | Panel hardware: RGB display, GT911 touch, STC8H backlight, PCF8563 RTC, I2C |
| `common/baseboard.yaml` | Base board: TCA9554 relays, watchdog heartbeat, 24 VAC sense, SHT40 |
| `common/control.yaml` | **Edit this for your house**: room names, HA entities, outdoor sensor and doors, with instructions |
| `common/control_logic.yaml` | Control room + fallback, `climate.thermostat`, relay mapping |
| `common/ui.yaml` | LVGL dashboard, dimming |
| `common/protect.yaml` | Freeze protection, AC lockout, fault alerts, filter hours, runtime logging, All-rooms room list |
| `common/history.yaml`, `common/history.h` | On-panel history (24 h + 14 days) and the Data page charts |
| `preview.yaml`, `run-preview.sh` | Desktop preview of the UI (fake hardware, headless SDL), saves screenshots |
| `serial-flash.py` | USB flash that refuses any board but this panel |
| `secrets.yaml` | Not in git. Copy `secrets.yaml.example` and fill in Wi-Fi, API key and OTA password |

## Build, preview, flash

```sh
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python esphome==2026.10.1

# UI preview on the Mac (brew install sdl2 pkg-config): plays a scripted demo, writes preview-shots/*.png
./run-preview.sh

# Panel
cp secrets.yaml.example secrets.yaml     # then fill it in
export THERMOSTAT_MAC=aa:bb:cc:dd:ee:ff  # your panel, so serial-flash.py can't hit another board
.venv/bin/esphome compile thermostat.yaml
.venv/bin/python serial-flash.py          # first time, or whenever OTA isn't possible
```

The CH340 on this panel only reads/writes reliably at **115200** baud; 460800 and 921600 fail. Back up the
factory firmware first (`esptool read-flash`) if you might want it again.

After that, update over Wi-Fi with `.venv/bin/esphome upload thermostat.yaml --device <ip>`.
**The relays drop during an OTA** (the main loop stops, so the heartbeat
stops); `startup_delay` then holds off any call for the minimum off time after the reboot.

## Behavior

- **Control room**: the thermostat regulates to one room: its own SHT40 ("Thermostat") or one of the HA
  sensors listed in `control.yaml`. Long-press a room on the screen, or set the "Control room" select in HA.
  Each room reads an HA template helper, `sensor.thermostat_room_<room>` (Settings > Helpers > "Thermostat
  room …"). To swap a room's sensor, edit the entity ID in that helper's template; no reflash needed.
  If that room's sensor is unavailable, or HA has been disconnected for 5 minutes, it regulates to its own
  sensor and says so in amber. When HA restarts or reconnects, or a room's sensor appears or drops out, it
  keeps its previous decision until the rooms have been steady for 60 s, so a half-loaded set of rooms
  can't start heating or cooling. After a reboot, All rooms idles until the rooms have been steady for 60 s. With no valid temperature at all, ESPHome's thermostat goes to action OFF and
  every relay opens.
- **All rooms** (button in the room panel header, or "All rooms" in the select): holds every ticked
  room between heat-to and cool-to. It heats for the coldest room or cools for the hottest. When the
  rooms are spread wider than the range, it runs the fan (G) to mix air (switch "Circulate when rooms
  disagree"). If one room is too cold while another is too hot, it only circulates, unless a room is more
  than "All rooms: condition beyond" (3 °F) past its setpoint; then it serves that side until that room is 1 °F back inside the limit (so a room sitting at the line doesn't short-cycle). Heat-only mode stops heating once any room reaches cool-to; cool-only mode stops cooling once
  any room reaches heat-to. Too-cold rooms show blue, too-hot orange; the room being served gets the check.
- **Bedrooms at night**: with "Prioritize bedrooms at night" on, between "Night starts" and "Night ends"
  (8 PM - 7 AM) All rooms holds only the rooms ticked "Bedroom" (default Bedroom 1, Bedroom 2 and Main Bedroom), so a warm
  or cold living room can't stop it heating or cooling them. With no bedroom reading it uses the usual set.
  Set on the panel (Rooms > Night) or in HA; "Bedrooms prioritized (night)" shows when it's active.
- **Changeover delay**: in any mode, no cooling within "Heat/cool changeover delay" (30 min) of heating, and
  vice versa. The screen says "Waiting to switch" while it holds.
- **Door pause**: an exterior door (HA helper "Thermostat exterior doors") open for "Door pause after"
  (20 min) stops heating, cooling and mixing until it closes. Freeze protection and fan On still work.
- **Freeze protection**: any room (included in All rooms or not) below "Freeze protection below" (50 °F)
  forces W1 on in every mode, Off included, until the coldest room is 2 °F above it.
- **AC lockout**: no Y1 while it's below "AC off below (outside)" (55 °F) outdoors; ignored if the outdoor
  reading is missing or HA has been gone 5 minutes.
- **Faults**: "Heat not working" / "Cooling not working" when W1/Y1 has run "Fault after" (45) minutes
  without a 0.5 °F move in the served temperature; "24 VAC lost" when the base board is there but the
  furnace transformer isn't (60 s). Shown in the rotating banner under the top bar and sent to the phone by
  the HA automation in `homeassistant/deploy.py`.
- **Filter**: counts blower hours (W1, Y1 or G) to "Filter change after" (300 h); reset with Settings >
  Replaced (hold) or the HA button.
- **Data**: Heating/Cooling/Blower runtime (hours) and cycle counts are `total_increasing` and survive
  reboots, so HA's long-term statistics give per-day/month runtime (the Thermostat dashboard in HA). They
  only count while the base board and 24 VAC are present.
- **Pages**: the gear opens Settings (brightness, dim, sensor offset, freeze/AC limits, filter, today's
  runtime, device info, screen off, restart); "Rooms in All rooms" picks the rooms All rooms holds and which are bedrooms (Night > sets the hours). The
  power icon turns the screen off (touch to wake). Idle returns to the main page.
- **Data page** (list icon in the top bar): "24 hours" (served temperature, heat-to/cool-to, outdoor on its
  own right-hand scale, heating/cooling minutes per half hour), "Rooms" (every room, 24 h), "2 weeks"
  (heating and cooling hours per day, 7/14-day totals). The panel records this itself (ESPHome can't read
  HA's history): one sample a minute into 10-minute slots, saved to flash when a slot closes (~144
  writes/day), so it survives reboots but starts empty. HA's dashboard has the long-term version.
  LVGL's chart widget is switched on with `-DLV_USE_CHART=1`; the charts are built in C++
  (`history.h`). The history is persisted with the preferences API, not a global, because ESPHome inserts
  `includes` after the globals.
- **Relays**: heat = W1; cool = Y1 + G; fan On = G in any mode. W1 and Y1 are interlocked.
- **Equipment protection**: heat min run/off 3 min; cooling min run 3 min, min off 5 min; ±0.5 °F
  hysteresis; Auto keeps heat-to and cool-to at least 3 °F apart. After a reboot it waits out the minimum
  off times ("Waiting" on the screen).
- **Offline**: no Wi-Fi or HA reboot timeouts, no fallback AP. Setpoints and mode survive reboots; the RTC
  keeps the clock.
- **Watchdog**: TCA9554 P4 toggles every 100 ms from the main loop. If the firmware stalls, the base board's
  74LVC1G123 cuts relay power within ~1 s. Without the base board, the heartbeat stays off and the
  screen says "Base board not connected".
- **Screen**: dims to "Screen dim brightness" after "Screen dim after" seconds; a transparent shield then
  takes the first touch, so waking it never presses a button.
- **Units**: °C inside ESPHome (HA shows °F), °F on the screen; ± steps whole °F.

## Panel facts (V1.2/V1.3)

From Elecrow's repo (`Eagle_SCH&PCB/Version 1.3/readme.md`, `example/V1.2_and_V1.3`):

- RGB pins and timings match ESPHome's `mipi_rgb` model `CROWPANEL-ADVANCE-7`; 18 MHz pixel clock.
- STC8H1K28 at 0x30, one-byte commands: 0..245 backlight (**0 = brightest, 245 = off**), 248 speaker amp on,
  250 release/recover touch. V1.1 boards use different values.
- GT911 at 0x5D; its reset belongs to the STC8H, INT is GPIO1 (pulse low 120 ms after command 250, then input).
- PCF8563 RTC at 0x51 with a CR1220.
- I2C 100 kHz on GPIO15/16, shared with the base board (0x20, 0x44). 400 kHz gave TCA9554 NACKs every few seconds.
