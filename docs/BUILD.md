# Build guide

From bare board to a working thermostat. Parts are in [BOM.md](BOM.md).

> **Turn off the furnace and AC at the breaker before touching thermostat wires, and check with a meter.** Photograph
> the old thermostat's wiring first. This is for a 24 VAC, single-transformer, single-stage system with a C wire.
> If you have thick wires with wire nuts (line voltage), a heat pump, or separate RH and RC wires, stop: this board
> isn't for that system.

**Tools:** temperature-controlled iron with a fine tip, flux, 0.5 mm solder, wick, tweezers, loupe, multimeter, a
current-limited bench supply, XH/PH crimper, 3D printer, hex drivers. Hot air helps with L1 and D2.

## 1. Order the board

Upload `hardware/board/jlc/thermostat_jlc_gerbers.zip` (2 layers, 1.6 mm, 1 oz). For assembly, choose top side and
add the BOM and CPL files from the same folder. The fab then places 23 small parts; you solder the other 22.

![The board as it arrives](images/base-board-top.jpg)

## 2. Solder the board

The [**interactive soldering guide**](assembly/index.html) shows every part on a zoomable map of both sides and remembers
what you've done. GitHub shows its source, so download the file and open it in a browser.

The front faces the wall and has "THERMOSTAT BASE rev B" on it. The back faces the touch panel.

| Step | Parts | Watch for |
|---|---|---|
| 1. Check the fab's work | 23 parts | Loupe over every joint |
| 2. Fine-pitch chips | U6, U2, U3 | Pin 1: U2 bottom-right, U3 and U6 bottom-left, at the silkscreen triangle. Tack one corner, check, then the rest |
| 3. Other front SMD | R8, C2, F1, TVS1/2/4/6, D2, K1/K3/K5, L1 | D2's band goes toward the +5V pad at the top. Relay pin 1 is top-right. TVS diodes go either way round |
| 4. Sensor | C21, then U5 | Clean off flux **before** U5, then don't wash the board. Keep flux away from the opening on top of U5 |
| 5. D1 | D1 | Band at the square pad, as on the silkscreen |
| 6. Connectors | J8, J1 | Both on the **back**. J8 opens toward the board center. Slide J1's 3-way and 2-way together first; its wire openings face the round hole |
| 7. Capacitors | C9, C1 | Long leg (+) in the square pad. Lay each can in its cutout, **no more than 4.2 mm above the front**, with a dab of RTV under it |

Orientations are with the board's title the right way up.

![Assembled front](images/base-board-assembled.jpg)

## 3. Test it on the bench

Nothing connected to J1 or J8 yet. A reading that climbs is just a capacitor charging; a steady 0 Ω is a short.

| Check | Where | Expect |
|---|---|---|
| 24 V input | J1 R to C | Not a short |
| 5 V rail | J8 pin 5 to pin 4 | Climbs, not a short |
| 3.3 V rail | J8 pin 3 to pin 4 | Climbs, not a short |
| 5 V to 3.3 V | J8 pin 5 to pin 3 | Not a short |
| Relays off | J1 R to W1, Y1 and G | Open, all three |
| I2C | J8 pin 1 to pin 3, and pin 2 to pin 3 | About 4.7 kΩ each |

Then set a bench supply to **24 V DC, 100 mA limit**, + to R and − to C, panel still unplugged:

| Check | Where | Expect |
|---|---|---|
| Current | Supply display | A few mA once the capacitors charge. If it stays in limit, switch off |
| Rectified input | C1 + to C | About 23 V |
| 5 V to the panel | J8 pin 5 to pin 4 | 5.0 to 5.4 V. **Over 5.5 V, stop:** don't plug in the panel |

## 4. Make the harness

| J8 pin (XH-5) | Signal | Goes to |
|---|---|---|
| 1 | SCL | I2C-OUT, SCL |
| 2 | SDA | I2C-OUT, SDA |
| 3 | 3V3 (from the panel) | I2C-OUT, 3V3 |
| 4 | GND | UART0-IN, GND. The design also splices it to I2C-OUT GND |
| 5 | 5V (to the panel) | UART0-IN, 5V_IN |

Go by the names printed on the panel, not by wire color or pin count: pre-crimped leads vary. **Check every wire with
a meter before plugging in.** Swapping 5V and 3V3 will destroy the panel.

![Harness](images/harness.jpg)

## 5. Flash the firmware

1. Open [`control.yaml`](../firmware/esphome/common/control.yaml) and follow the steps in its comments: make a Home
   Assistant helper for each room, then fill in your room names and entity IDs.
2. Copy `secrets.yaml.example` to `secrets.yaml` and fill it in.
3. Build and flash over USB, following the [firmware README](../firmware/esphome/README.md).
4. Add the ESPHome device in Home Assistant. The [Home Assistant guide](../homeassistant/README.md) covers this, plus the
   optional alerts and dashboard.

Plug the harness in, raise the bench supply's limit to 500 mA and power up. The panel should start and stop showing
"Base board not connected".

**Test the relays before wiring the furnace.** Call for heat and meter J1 R to W1: closed, then open when you turn it off.
Do the same for cooling (Y1 and G) and the fan (G). The minimum run and off times make this slow.
`thermostat-bench.yaml` shortens them, but **flash `thermostat.yaml` again before installing**: the bench build can
short-cycle an AC compressor.

## 6. Print and assemble the case

Print settings and the full notes are in the [enclosure README](../enclosure/README.md).

1. Melt the 3 inserts into the wall mount. The fourth corner has a printed pin instead.
2. Glue in the 4 magnets. Check that each pair attracts before the glue goes in.
3. Lay the front cover face down and drop the panel in, glass first.
4. Push the M3 x 16 screws through the back cover, add a spacer to each, and screw it to the front.
5. Plug I2C-OUT and UART0-IN into the panel, and the battery if you're using one.

![Panel in the cover](images/panel-in-case.jpg)

## 7. Install it

1. **Breaker off.** Check with a meter that there is no 24 VAC between R and C.
2. Mark the wall with `enclosure/out/wall_template.stl` and screw the mount up, hinge bars at the top.
3. Feed the wires through the board's round hole. Set the board's bottom-left corner on the pin and fit the 3 M3 x 8 screws.
4. Wire J1. The C wire goes to the terminal marked **GND**. Leave no bare copper showing.

   | Terminal | Wire | Usual color (don't rely on it) |
   |---|---|---|
   | R | 24 VAC | Red |
   | W1 | Heat | White |
   | GND | C, common | Blue or black |
   | Y1 | Cooling | Yellow |
   | G | Fan | Green |

5. Plug the harness into J8, hook the cover over the hinge bars and swing it shut.
6. Breaker on. Run heat, then cooling, then the fan. Watch the first full heating cycle, and check that the furnace
   stops when the call ends.
7. Set "Sensor offset" against a thermometer you trust, after the panel has been on for a few hours. Its own heat
   warms the sensor, so the offset can be large.

![Wired on the wall](images/wall-mount-wired.jpg)

![Cover open](images/open-on-wall.jpg)

## If something's wrong

| Symptom | Look at |
|---|---|
| No 5 V | F1, D1's direction, U2's solder joints |
| F1 blows at power-up | It must be the slow-blow 0468001.NR. Then look for a short on C1 |
| "Base board not connected" | SCL/SDA swapped, 3V3 missing at J8, U3's joints |
| Screen works but relays never close | U6, Q1 and Q2: the watchdog isn't enabling relay power |
| "24 VAC lost" with the furnace on | R13, R14, or the furnace's door switch or transformer fuse |
