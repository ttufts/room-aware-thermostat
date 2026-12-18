# Notes for AI agents

This is a wall thermostat that switches a real furnace and AC. A bad change can damage a compressor, or leave a house with
no heat. Read this before changing or running anything. The [README](README.md) explains the project and the
[build guide](docs/BUILD.md) covers the hardware.

## Ask the person first

Don't assume any of these. If you don't know, ask:

- **Their HVAC wiring.** This is only for 24 VAC, single-transformer, single-stage heat and cool with a C wire. If they
  have a heat pump, two-stage equipment, separate RH and RC wires, or line voltage, stop and tell them it won't work.
- **Their rooms and the exact Home Assistant (HA) entity IDs.** The ones in this repo are examples. Don't guess IDs.
- **Their panel's board version.** The firmware is for CrowPanel Advance 5.0" V1.2/V1.3. V1.1 uses different backlight commands.
- **Which hardware they already have**, before telling them what to buy or print.

## Get a clear yes before

- **Flashing or updating the panel.** An update turns every relay off and reboots, so heating or cooling stops for a
  few minutes.
- **Running `homeassistant/deploy.py`.** It writes to a live HA and overwrites automations, room helpers and a dashboard.
  There's no dry run. Read [its README](homeassistant/README.md) first.
- **Turning on heat, cooling or the fan**, from HA or the panel.

Never tell someone to touch thermostat wires until the furnace breaker is off and they've checked with a meter.

## Don't weaken the safety features

Don't do any of these to fix a bug or make testing easier:

- **Shorten the minimum run and off times, or turn off `startup_delay`**, in `control_logic.yaml`. They protect the
  compressor. For bench tests use `thermostat-bench.yaml`, and never leave that build on an installed thermostat.
- **Move the watchdog heartbeat** (expander pin P4, in `baseboard.yaml`) off the main loop, or drive it from a timer
  or separate task. It has to stop when the firmware hangs, because that's what turns the relays off.
- **Switch `relay_w1`, `relay_y1` or `relay_g` anywhere except the `apply_relays` script.** Don't remove the W1/Y1 interlock
  or expose the relays to HA as switches.
- **Make it depend on Wi-Fi or HA.** It must keep heating on its own sensor. The `reboot_timeout: 0s` lines are deliberate.
- **Treat a missing reading as a number.** Missing is `NaN`, and that room is left out. HA keeps showing a dead sensor's
  last value, so the room helpers check how old each reading is.

## Where things are

| Task | File |
|---|---|
| Set it up for a house: rooms, entities, doors | `firmware/esphome/common/control.yaml`. **Usually the only firmware file to edit** |
| How it decides to heat, cool or run the fan | `common/control_logic.yaml` |
| Freeze protection, AC lockout, faults, night settings | `common/protect.yaml` |
| Screen | `common/ui.yaml` |
| Charts and saved history | `common/history.h`, `common/history.yaml` |
| Relays, watchdog, onboard sensor | `common/baseboard.yaml` |
| Alerts, dashboard, fans in HA | `homeassistant/deploy.py` |

## Easy to get wrong

- **Temperatures are °C inside ESPHome, but °F on the screen, in HA and in most settings.** Convert a difference with 5/9
  only, without the 32.
- **There are always 8 room slots**: room 0 is the onboard sensor, and 1 to 7 come from HA. Fill unused slots with
  placeholders instead of deleting them. Changing the count means editing `control_logic.yaml`, `protect.yaml`, `ui.yaml`,
  `history.yaml`, `history.h` and `preview.yaml`.
- **Room names become HA entity IDs.** Renaming one breaks the dashboard and automations that use the old ID.
- **Flash over USB at 115200 baud.** Faster speeds drop bytes on this panel. Use `serial-flash.py`, which checks the
  board's MAC address first.
- **Keep I2C at 100 kHz.** At 400 kHz the relay expander drops messages.
- **`docs/assembly/index.html` is generated** from `hardware/board/assembly/`. Edit the template, not the page.
- **The KiCad files are the source of truth for the board.** Change them with KiCad or KiCad tools, not as text. If the
  circuit changes, the gerbers, `bom.csv`, `design.py`, the soldering guide and the docs need updating too.
- **The STL files come from `enclosure/thermostat_case.py`.** It needs reference models that aren't in the repo; see the
  [enclosure README](enclosure/README.md).

## Check your work

Run these from `firmware/esphome/`, after the setup in [its README](firmware/esphome/README.md):

```sh
.venv/bin/esphome config thermostat.yaml    # checks the config; needs secrets.yaml
.venv/bin/esphome compile thermostat.yaml   # full build
./run-preview.sh                            # no hardware needed; writes screenshots to preview-shots/ (macOS)
```

Look at the screenshots after any screen change. `esphome run` and `esphome upload` flash the device, so don't use them as
checks.

There are no automated tests of the heating and cooling logic. If you change it, say so, and have the person test each
relay on the bench with a meter before connecting a furnace.

## Keep private things private

Never commit `secrets.yaml`, tokens, Wi-Fi details, MAC addresses or someone's real room names. Give `deploy.py` its
address and token through environment variables.
