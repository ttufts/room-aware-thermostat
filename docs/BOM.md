# Bill of materials

Everything for one thermostat. The board's list is also in [`hardware/board/bom.csv`](../hardware/board/bom.csv).
Check stock and part numbers before ordering.

## Base board: hand-soldered

| Refs | Qty | Value | Part | DigiKey | LCSC | Notes |
|---|---|---|---|---|---|---|
| C1 | 1 | 470µF 63V low-ESR | Nichicon UPW1J471MHD | 493-1948-ND | - | 12.5 mm diameter, 25 mm long, low ESR |
| C2 | 1 | 2.2µF 100V X7R | Taiyo Yuden HMK325B7225KN-T | 587-1778-1-ND | C92775 |  |
| C9 | 1 | 470µF 16V | KEMET ESE477M016AG3AA | 399-ESE477M016AG3AA-ND | - |  |
| C21 | 1 | 10µF 25V | KEMET C0805C106K3PAC7210 | 399-C0805C106K3PAC7210CT-ND | C15850 |  |
| D1 | 1 | 1N4007 | any 1N4007 | - | - | 1 A 1000 V, DO-41 |
| D2 | 1 | B540C | Diodes Inc B540C-13-F | B540C-FDICT-ND | C72264 | SMC Schottky |
| F1 | 1 | 1A 63V | Littelfuse 0468001.NR | F2658CT-ND | C45157 | Slow-blow. The fast 0466001.NR blows on C1 inrush |
| J1 | 1 | HVAC | Tnisesm TN-T03B | - | - | 5.00 mm pitch screw terminal, 3-way + 2-way interlocked. TN-T03B shown; any MKDS-1,5 footprint part fits |
| J8 | 1 | TO PANEL | JST S5B-XH-A | - | - | Right-angle XH-5 header, 2.5 mm |
| K1, K3, K5 | 3 | AQV252GAX | Panasonic AQV252GAX | 255-AQV252GAXCT-ND | C425149 |  |
| L1 | 1 | 33µH | Bourns SRN6045TA-330M | SRN6045TA-330MCT-ND | C2044311 |  |
| R8 | 1 | 18k | any | - | C17506 | 1%, 0805, 1/8 W |
| TVS1, TVS2, TVS4, TVS6 | 4 | SMBJ43CA | Diodes Inc SMBJ43CA-13-F | 31-SMBJ43CA-13-FCT-ND | C135075 | Bidirectional |
| U2 | 1 | LMR51610XDBVR | Texas Instruments LMR51610XDBVR | 296-LMR51610XDBVRCT-ND | C20539658 |  |
| U3 | 1 | TCA9554DWR | Texas Instruments TCA9554DWR | 296-51632-1-ND | C2867511 |  |
| U5 | 1 | SHT40-AD1B | Sensirion SHT40-AD1B-R2 | 1649-SHT40-AD1B-R2CT-ND | C2909890 | Keep dry and flux-free |
| U6 | 1 | SN74LVC1G123DCTR | Texas Instruments SN74LVC1G123DCTR | 296-18758-1-ND | C123302 |  |

## Base board: placed by the fab

These are JLCPCB basic parts. If you order bare boards, solder them yourself.

| Refs | Qty | Value | Part | DigiKey | LCSC | Notes |
|---|---|---|---|---|---|---|
| C4 | 1 | 0.1µF 50V X7R | KEMET C0805C104K5RACTU | 399-C0805C104K5RACTUCT-ND | C49678 | Buck bootstrap |
| C7, C8, C10, C11, C12, C13, C14 | 7 | 10µF 25V | KEMET C0805C106K3PAC7210 | 399-C0805C106K3PAC7210CT-ND | C15850 | X5R 0805 |
| Q1 | 1 | AO3401A | Alpha & Omega AO3401A | - | C15127 | P-channel, SOT-23 |
| Q2 | 1 | 2N7002 | onsemi 2N7002 | 2N7002NCT-ND | C8545 |  |
| R3, R7, R10, R11, R12 | 5 | 100k | any | - | C149504 | 1%, 0805, 1/8 W |
| R4, R13 | 2 | 10k | any | - | C17414 | 1%, 0805, 1/8 W |
| R14 | 1 | 15k | any | - | C17475 | 1%, 0805, 1/8 W |
| R21, R22 | 2 | 4.7k | any | - | C17673 | 1%, 0805, 1/8 W |
| R30, R32, R34 | 3 | 330 | any | - | C17630 | 1%, 0805, 1/8 W |

## Panel and harness

| Item | Qty | Notes |
|---|---|---|
| Elecrow CrowPanel Advance 5.0" (DIS02050A) | 1 | Board V1.2 or V1.3 |
| JST XH 5-pin housing + contacts | 1 | Base board end (J8) |
| JST XH 4-pin housing + contacts | 1 | Panel UART0-IN; only pins 1 and 2 are used |
| HY2.0 4-pin (Grove) plug or lead | 1 | Panel I2C-OUT |
| Hook-up wire, about 24 AWG | 5 colors | Long enough to open the cover beside the mount |
| 1S Li-ion/LiPo cell with protection, PH2.0 plug | optional | Keeps the panel up to report lost furnace power. **Check the plug's polarity against the panel: it isn't standardized** |

## Enclosure

| Item | Qty | Notes |
|---|---|---|
| `cover_front`, `cover_back`, `wall_mount` | 1 each | Printed; STLs in [`enclosure/out/`](../enclosure/out/) |
| `spacer` | 4 | Printed |
| M3 heat-set insert, 5.7 mm long x 4.6 mm OD | 3 | Wall mount standoffs |
| M3 x 8 screw | 3 | Base board to mount |
| M3 x 16 button or socket head screw | 4 | Cover, panel and spacers. Not longer: x18 bottoms out |
| 6 x 2 mm disc magnet | 4 | Catch, two pairs, glued with CA |
| #8 / 4 mm flat-head screw + drywall anchor | 4 | Mount to wall |
