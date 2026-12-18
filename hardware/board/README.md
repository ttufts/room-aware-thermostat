# Thermostat base board (rev B)

2 layers, 110 x 75 mm, 1.6 mm thick, 1 oz copper. It's designed for JLCPCB to build and partly assemble; "rev B" is
printed on the board.

| File | What |
|---|---|
| `thermostat_jlc.kicad_pro` / `.kicad_sch` / `.kicad_pcb` | The KiCad project. These are the source of truth |
| `jlc/` | Gerbers, fab BOM and placement file, renders, DRC report |
| [`bom.csv`](bom.csv) | Every part |
| `design.py` | The same parts and nets as a commented list, with the reasons behind them |
| `assembly/` | Builds the interactive soldering guide |

## Building it
- Interactive soldering guide: [open it in your browser](https://ttufts.github.io/room-aware-thermostat/assembly/) (source: [`docs/assembly/`](../../docs/assembly/))
- Whole build, start to finish: [`docs/BUILD.md`](../../docs/BUILD.md)
- Every part: [`bom.csv`](bom.csv). What the fab places: `jlc/thermostat_jlc_bom.csv`
- The guide is generated: fill the zones on a copy of the board, then run `assembly/gen_board_map.py` and
  `assembly/build_guide.py`.

## Who places what
- **JLC (economic assembly, top side): basic parts only.** 23 parts on 9 BOM lines (`jlc/thermostat_jlc_bom.csv`,
  `_cpl.csv`): the 0805 R/C, Q1 (AO3401A, C15127) and Q2.
- **Hand-soldered** (JLC extended parts, which cost about $64 extra to have placed):
  - U2 (LMR51610), L1 (33 µH), C2 (2.2 µF 100 V), D2 (B540C, band toward the top +5V pad), F1 (0468001.NR
    slow-blow), R8 (18k), TVS1/2/4/6 (SMBJ43CA, bidirectional).
  - K1, K3, K5 (AQV252GAX), U3 (TCA9554DWR), U6 (SN74LVC1G123DCTR). Pin 1: relays top-right, U2 bottom-right,
    U3 and U6 bottom-left (by the silkscreen triangle).
  - U5 (SHT40) and C21, on the front, on and beside the tongue.
  - The THT parts: J1, J8, D1, C1 and C9.

## Order files
The fab script isn't in this repo. On a temporary copy it gives the GND pours thermal reliefs on the THT pads,
refills them, and runs DRC with schematic parity. It writes `jlc/thermostat_jlc_gerbers.zip`, the BOM, the CPL and `drc.rpt`. The only
DRC warnings left are footprint-library mismatches, because the silkscreen was trimmed.

## Design notes
- **Trace widths match the load** (rise under about 10 °C):

  | Nets | Width |
  |---|---|
  | R, RC_F, W1, Y1, G (24 VAC; W1/Y1/G are unfused) | 1.0 mm |
  | VRECT, BUCK_SW, +5V_BUCK, +5V, GND tracks | 0.8 mm |
  | +3V3 | 0.4 mm |
  | BUCK_CB | 0.3 mm |
  | Signals (I2C, FB/EN, watchdog, relay LEDs, SENSE) | 0.25 mm |

  Vias are 0.8/0.4 mm.
- **Clearances:** 0.2 mm by default, 0.4 mm on the HVAC nets for the field wiring and surges, 0.3 mm for zones and
  copper to edge. C21's pad sits 0.325 mm from the tongue edge.
- **C1 and C9 sit down in cutouts**, so the board takes less depth in the case.
  - C1: 28.6 x 13.2 mm cutout. C9: 15.5 x 8.8 mm cutout. Both have 0.5 mm corner radii.
  - Each cutout is about 0.3 mm wider than the cap on each side. The lead end stops 0.3 mm short of the pad
    copper, and the far end has about 2.5 mm spare for body-length tolerance and the vent.
  - Set each cap so it stands **no more than 4.2 mm above the front (wall side)**, level with L1 and the relays. The
    case leaves 5 mm there. C1 then sticks out about 6.7 mm on the panel side, which is fine. Put a dab of RTV
    under each one.
- **One panel connector:** J8, a right-angle XH-5 (S5B-XH-A) on the back, opening toward the board center.
  - Pins: 1 SCL, 2 SDA, 3 +3V3, 4 GND, 5 +5V.
  - The Y harness splits it at the panel end: pins 1-4 go straight through to I2C-OUT (HY2.0-4P, Grove
    order). Pin 4 (GND, spliced) and pin 5 (+5V) go to UART0-IN pins 1-2 (XH-4).
  - Check pin 1 on both panel connectors with a meter before powering.
- **LCSC numbers:** the parts JLC places have a hidden `LCSC` field in KiCad.

## Changing the board
Edit the schematic in KiCad, press F8 to update the PCB, then run DRC and export new gerbers, BOM and placement files.
Update `design.py` and `bom.csv` to match.
