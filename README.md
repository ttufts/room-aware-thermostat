# Room-aware thermostat

A room-aware wall thermostat I designed, built and run at home: a 5" touchscreen, a custom 24 VAC base board with
silent solid-state relays, a 3D-printed case, ESPHome + LVGL firmware and a Home Assistant integration.

![The thermostat on the wall, heating in Auto](docs/images/main-screen.jpg)

It controls a conventional single-stage system (R W1 C Y1 G). Instead of only reading the hallway, it can hold
every room you pick between a heat-to and a cool-to temperature, and prioritize the bedrooms at night. If Wi-Fi
or Home Assistant goes away, it carries on with its own sensor, saved setpoints and clock.

**Cost: about $110 in parts** for one thermostat, before tools. [See the breakdown](#cost).

> **Safety.** This switches the **24 VAC control circuit** of a furnace and AC. It is a personal project, not a
> certified product, and comes with no warranty. A wiring or firmware mistake can damage equipment, or leave a
> house with no heat or too much. It is **not** for line-voltage (120/240 V) heaters, heat pumps or two-transformer
> (RH/RC) systems. Turn off power at the furnace before touching the wires, and leave the furnace's own limit and
> safety switches alone.

## Features

- **All rooms mode**: heats for the coldest room or cools for the hottest, and runs the fan to mix air when they disagree
- **Bedrooms at night**: only the bedrooms count during the hours you set
- **Protection**: freeze protection, AC lockout when it's cold outside, minimum run/off times, heat/cool changeover delay
- **Hardware watchdog**: if the firmware hangs, every relay drops within about a second
- **Door pause**, filter hours, and alerts for "heat not working", "AC not cooling" and lost furnace power
- **On-device charts**: 24 hours, every room, and two weeks of runtime, recorded on the panel itself
- **Home Assistant**: alerts, a dashboard, stuck-sensor detection and ceiling fans ([setup guide](homeassistant/README.md))

## Building one

- **[Build guide](docs/BUILD.md)**: ordering, soldering, bench tests, harness, firmware, case and installation
- **[Interactive soldering guide](https://ttufts.github.io/room-aware-thermostat/assembly/)**: every part on a zoomable map of the board, step by step
- **[Bill of materials](docs/BOM.md)**
- **[Home Assistant setup](homeassistant/README.md)**: room helpers, and the optional alerts and dashboard
- **Using an AI coding agent?** Have it read [AGENTS.md](AGENTS.md) first

## Ceiling fans

The optional "Thermostat fans" automation in [`deploy.py`](homeassistant/deploy.py) runs ceiling fans alongside the
thermostat:

- **Bedroom fans** give a forward breeze when the room is warm (low from cool-to minus 1 °F, medium at cool-to) and stay
  off when it's cold.
- **The stairs fan** evens out the upper and main floors when they're 2 °F or more apart. The season sets its direction.
- **Manual changes win**: changing a fan by hand leaves it alone for 4 hours, or until "Night ends" at night.
- **Master switch**: `input_boolean.thermostat_use_ceiling_fans`.

## Gallery

Room names in the photos have been swapped for generic ones.

| | |
|---|---|
| ![24 hour chart](docs/images/data-24h.jpg) | ![Two weeks of runtime](docs/images/data-2-weeks.jpg) |
| Served temperature, setpoints, outdoors and runtime | Heating and cooling hours per day |
| ![Settings page](docs/images/settings-screen.jpg) | ![Every room over 24 hours](docs/images/data-rooms.jpg) |
| Settings | Every room (names replaced) |
| ![Cover open beside the wall mount](docs/images/open-on-wall.jpg) | ![Base board wired on the wall mount](docs/images/wall-mount-wired.jpg) |
| The cover lifts off its hinge bars; one harness joins the halves | Base board on the wall mount |
| ![Panel in the cover](docs/images/panel-in-case.jpg) | ![Harness](docs/images/harness.jpg) |
| CrowPanel in the printed cover, with backup battery | The harness: XH-5 to I2C and 5 V |
| ![Assembled base board](docs/images/base-board-assembled.jpg) | ![Board from the fab](docs/images/base-board-top.jpg) |
| Assembled base board | The board as it arrives, basic parts placed by the fab ([other side](docs/images/base-board-bottom.jpg)) |

![Home Assistant dashboard](docs/images/ha-dashboard.jpg)

The [Home Assistant dashboard](homeassistant/README.md#the-dashboard), with [paste-ready YAML](homeassistant/dashboard.yaml).

| Runtime and settings | Rooms it holds | Ceiling fans |
|---|---|---|
| ![Runtime charts and settings](docs/images/ha-dashboard-use.jpg) | ![Room switches](docs/images/ha-dashboard-rooms.jpg) | ![Fan history and log](docs/images/ha-dashboard-fans.jpg) |

## What's here

| Path | What |
|---|---|
| [`hardware/board/`](hardware/board/) | **The base board**: KiCad project, gerbers, BOM and placement files for JLCPCB |
| [`enclosure/`](enclosure/) | CadQuery source, STL/STEP files, print and assembly notes |
| [`firmware/esphome/`](firmware/esphome/) | ESPHome + LVGL firmware, plus a desktop preview that needs no hardware |
| [`homeassistant/`](homeassistant/) | Setup guide, plus a script for alerts, a dashboard, floor heat and ceiling fans. An example to adapt |

## Cost

**About $110 for one thermostat.** This is what the parts in one unit cost me in late 2026, in US dollars, counting only
what I used from each pack or order.

| What | Cost | Notes |
|---|---|---|
| CrowPanel Advance 5.0" | $53 | $49.99 on Amazon, plus tax |
| Hand-soldered parts | $34 | The three relays are about half of it |
| Base board from JLCPCB, part-assembled | $14 | One board, with its share of shipping and import tax |
| Backup battery (optional) | $4.50 | One from a 4-pack |
| Terminals, connectors, screws, inserts, magnets | about $3 | Shares of larger packs |
| Printed case | $2 | Under 100 g of filament |
| **Total** | **about $110** | |

**Expect to spend more on your first one.** JLCPCB's minimum is 5 boards, with at least 2 assembled, and small parts come
in packs. My batch of 5 came to $39, sharing its shipping with other boards. Shipping on the parts, tools, room sensors and a
Home Assistant server aren't included.

## Architecture

```
 24 VAC (R, C) --> BASE BOARD (wall)                            CROWPANEL ADVANCE 5.0" (front)
                   1N4007 half-wave -> LMR51610 5 V --+
                   TCA9554 -> 3x AQV252GAX -> W1 Y1 G |
                   SHT40 (tongue)                     J8 (XH-5) --+--> UART0-IN (GND, 5 V in)
                   74LVC1G123 relay watchdog                      +--> I2C-OUT  (SCL SDA 3V3 GND)
                                                                  ESP32-S3, GT911 0x5D, STC8H 0x30, RTC 0x51
```

- **Panel**: CrowPanel Advance 5.0" HMI, SKU DIS02050A. Check its board version (V1.1 / V1.2 /
  V1.3): backlight commands to the STC8H (0x30) differ between versions.
- **Power**: 24 VAC from R/C, half-wave rectified (1N4007), so **board GND = C**. LMR51610 (65 V, 1 A) makes
  5.24 V for the panel's UART0-IN connector. B540C stops the panel's USB-C back-feeding the buck.
  - Why not a bridge rectifier: with a bridge, board GND swings ~34 V relative to C every cycle. C is often grounded at
    the furnace, so plugging USB into a PC while on 24 VAC would short through the bridge.
- **I2C + 3.3 V** come from the panel's I2C-OUT (HY2.0 = Grove pin order). The base board's 3.3 V parts
  (expander, watchdog, sensor, relay LEDs) all run from the panel.
- **Relays**: 3x Panasonic AQV252GAX PhotoMOS (60 V 2.5 A, silent): W1, Y1, G, all switched from R. Sized for
  my house (single transformer, single-stage heat and cool, no heat pump): no W2/Y2 and no RH/RC split.
  K2 and K4 are skipped in the numbering. An SMBJ43CA across each switch
  clamps coil kick.
- **Relay driver**: TCA9554 at 0x20. P1, P2, P3 sink the relay LEDs (low = on). At power-up every pin is an input,
  so every relay starts off.
- **Hardware watchdog**: firmware must toggle **P4 at 2 Hz or faster**. Each falling edge retriggers a 74LVC1G123
  (~1 s, R10 x C13). While it runs, Q2/Q1 put 3.3 V on the relay LEDs. If the panel hangs, crashes or loses power,
  every relay drops within a second, whatever the expander says.
- **24 VAC sense**: P0 reads the buck output through R13/R14 (high = 24 VAC present). Useful with an optional
  1S Li-ion on the panel's BAT connector (PH2.0, the panel has its own charger): the panel stays up and can report
  "furnace power lost" instead of just going offline.
- **Sensor**: SHT40 at 0x44 on a slotted tongue at the right edge, near the expander. No pour on the tongue or neck.
- **Terminals**: blue stackable 5 mm screw terminals, 3 + 2 locked into one 5-way row:
  R W1 C Y1 G (C is labeled GND on the silkscreen).
- **Panel harness**: J8 pins are SCL, SDA, 3V3, GND, 5V. The panel's I2C-OUT is in Grove order (SCL SDA 3V3 GND) and its
  UART0-IN is GND, 5V_IN, TX0, RX0. See the [build guide](docs/BUILD.md#4-make-the-harness).
- **Board**: 2 layers, 110 x 75 mm, plated holes. Every part is on the front (wall side) except J1 and J8.
  [More on the board](hardware/board/README.md).

### I2C map

| Address | Device | Where |
|---|---|---|
| 0x20 | TCA9554 relay expander | base board |
| 0x30 | STC8H1K28 (backlight, buzzer, touch reset) | panel V1.1+ |
| 0x44 | SHT40 | base board |
| 0x51 | RTC | panel |
| 0x5D | GT911 touch | panel |

### Expander pins

| Pin | Function |
|---|---|
| P0 | 24 VAC present (input, high = present) |
| P1 / P2 / P3 | Relays W1 / Y1 / G (low = on) |
| P4 | Watchdog heartbeat (output, toggle at >= 2 Hz) |
| P5, P6, P7 | spare |

## License

- Firmware, scripts and everything else not listed below: [MIT](LICENSE)
- `hardware/` and `enclosure/` designs: [CERN-OHL-P-2.0](hardware/LICENSE)
- KiCad library symbols and footprints, including the modified ones in `thermostat.pretty`, stay under the
  [KiCad library license](https://www.kicad.org/libraries/license/) (CC-BY-SA 4.0 with a design exception)

Elecrow's CAD model of the panel isn't included; the enclosure README says where to get it. This project isn't
affiliated with Elecrow. Much of it was built with Claude Code.
