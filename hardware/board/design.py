"""
Thermostat base board, rev B: the parts and nets as a commented list, with the reasons
behind them. The KiCad schematic is the source of truth; keep this in step when you change a part or net.
assembly/ uses it for the soldering guide. Run it to print the nets.

Architecture: the UI is an Elecrow CrowPanel Advance 5.0" (ESP32-S3-WROOM-1-N16R8,
800x480 IPS, GT911 touch, DIS02050A). This board sits behind it on the wall and does
the HVAC side:
  - 24 VAC (R + C) -> half-wave -> LMR51610 -> 5 V, fed to the panel's UART0-IN (XH2.54) connector.
  - The panel's I2C-OUT (HY2.0/Grove order: SCL SDA 3V3 GND) brings I2C + 3.3 V down to this board:
      TCA9554 port expander (0x20) -> 3 PhotoMOS relays (W1 Y1 G), heartbeat, 24 VAC sense
      SHT40 (0x44) on a slotted tongue
    The panel already has GT911 touch (0x5D), an STC8H backlight/buzzer MCU (0x30) and an RTC (0x51).
  - Hardware watchdog: firmware toggles expander P4 (heartbeat). Every falling edge retriggers a
    74LVC1G123 (~1 s). While it runs, Q2/Q1 switch 3.3 V onto the relay LEDs. If the panel hangs, crashes
    or loses power, the pulse ends and every relay drops, whatever the expander outputs say.
  - 24 VAC sense: expander P0 reads the buck output through a divider. With a Li-ion cell on the panel's
    BAT connector (optional, nothing on this board), firmware can tell "furnace power lost" from a crash.

Why half-wave, not a bridge: with a bridge, board GND swings ~34 V relative to C every cycle. C is
often grounded at the furnace, so USB to a PC on 24 VAC would short through the bridge. GND = C avoids it.

Each part: (ref, lib:symbol, value, footprint, {pin: net}, block, mfr, mpn, dk)
  dk: DigiKey part number (cut tape)
"""

FP_R = "Resistor_SMD:R_0805_2012Metric_Pad1.20x1.40mm_HandSolder"
FP_C = "Capacitor_SMD:C_0805_2012Metric_Pad1.18x1.45mm_HandSolder"
FP_SOT23 = "Package_TO_SOT_SMD:SOT-23"
FP_XH5 = "Connector_JST:JST_XH_S5B-XH-A_1x05_P2.50mm_Horizontal"

C10U = ("KEMET", "C0805C106K3PAC7210", "399-C0805C106K3PAC7210CT-ND")

PARTS = []


def part(ref, sym, value, fp, pins, block, mfr="", mpn="", dk=""):
    PARTS.append(dict(ref=ref, sym=sym, value=value, fp=fp, pins=pins, block=block, mfr=mfr, mpn=mpn, dk=dk))


def R(ref, value, a, b, block):
    part(ref, "Device:R", value, FP_R, {"1": a, "2": b}, block)


def C10(ref, a, b, block):
    """10µF 25V X5R 0805: every general-purpose cap on the board, from stock."""
    part(ref, "Device:C", "10µF 25V", FP_C, {"1": a, "2": b}, block, *C10U)


# ======================================================================== HVAC terminals
# Blue stackable 5.00 mm screw terminals (Tnisesm TN-T03B 2/3-pin set, Amazon B088LVP6ML, on hand),
# interlocked 3 + 2 into one 5-way row. 1 R 2 W1 3 C 4 Y1 5 G.
# Sized for the house as wired (Nest: R, W1, C, Y1, G): single transformer, single-stage heat and cool.
# No W2/Y2 and no separate RH/RC: one R feeds the board and every relay.
part("J1", "Connector:Screw_Terminal_01x05", "HVAC",
     "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-5_1x05_P5.00mm_Horizontal",
     {"1": "R", "2": "W1", "3": "GND", "4": "Y1", "5": "G"}, "HVAC",
     "Tnisesm", "TN-T03B 5 mm, 3+2 stacked (Amazon B088LVP6ML)")

# ======================================================================== panel connectors
# J8 -> both panel connectors through one Y harness.
# Right-angle XH-5 on the bottom, opening toward the board center.
# Pins: 1 SCL, 2 SDA, 3 +3V3, 4 GND, 5 +5V (+5V sits next to GND, away from +3V3).
# Harness: XH-5 here -> panel I2C-OUT (HY2.0-4P, Grove order SCL SDA 3V3 GND) from pins 1-4, and
# panel UART0-IN (XH2.54-4P: GND, 5V_IN, TX, RX; pins 1-2 only) from pin 4 (GND, spliced) and pin 5 (+5V).
# +5V is 2 A max; 3.3 V comes FROM the panel (1 A max).
# CHECK PIN 1 ON BOTH PANEL CONNECTORS WITH A METER BEFORE POWERING.
part("J8", "Connector_Generic:Conn_01x05", "TO PANEL", FP_XH5,
     {"1": "I2C_SCL", "2": "I2C_SDA", "3": "+3V3", "4": "GND", "5": "+5V"}, "Panel", "JST", "S5B-XH-A")
R("R21", "4.7k", "+3V3", "I2C_SDA", "Panel")      # the panel has its own pull-ups; these help over the cable
R("R22", "4.7k", "+3V3", "I2C_SCL", "Panel")
C10("C11", "+3V3", "GND", "Panel")

# ======================================================================== 24 VAC input -> VRECT (~34 V DC)
part("F1", "Device:Fuse", "1A 63V", "Fuse:Fuse_1206_3216Metric", {"1": "R", "2": "RC_F"}, "24VAC in",
     "Littelfuse", "0468001.NR", "F2658CT-ND")   # slow-blow: the fast 0466 blew on C1 inrush
part("TVS1", "Device:D_TVS", "SMBJ43CA", "Diode_SMD:D_SMB_Handsoldering", {"1": "RC_F", "2": "GND"}, "24VAC in",
     "Diodes Inc", "SMBJ43CA-13-F", "31-SMBJ43CA-13-FCT-ND")
part("D1", "Device:D", "1N4007", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal", {"1": "VRECT", "2": "RC_F"},
     "24VAC in")
# The panel can draw ~0.5-0.8 A at 5 V (backlight + Wi-Fi + speaker amp) = ~0.15 A from VRECT.
# Half-wave ripple: 0.15 A / (60 Hz x 470 uF) = ~5 V p-p, fine with the buck's 4 V minimum input.
# Ripple current is ~0.4 A RMS: low-ESR part. Tall (12.5 x 20-25 mm): bend it flat if the enclosure needs.
part("C1", "Device:C_Polarized", "470µF 63V low-ESR", "thermostat:CP_Radial_D12.5mm_L25.0mm_P5.00mm_LyingDown",
     {"1": "VRECT", "2": "GND"}, "24VAC in", "Nichicon", "UPW1J471MHD", "493-1948-ND")
part("C2", "Device:C", "2.2µF 100V X7R", "Capacitor_SMD:C_1210_3225Metric_Pad1.33x2.70mm_HandSolder",
     {"1": "VRECT", "2": "GND"}, "24VAC in", "Taiyo Yuden", "HMK325B7225KN-T", "587-1778-1-ND")

# ======================================================================== 5 V buck (LMR51610X: 65 V 1 A, 400 kHz, synchronous)
# LMR51610 datasheet (SLUSEY1B) Table 8-1, 400 kHz / 5 V / 1 A: L = 33 uH, COUT = 22 uF 25 V,
# RFBT 118k / RFBB 22.1k. With kit values: VOUT = 0.8 x (1 + 100k / 18k) = 5.24 V (kit has no 120k).
# EN: 1.227 V rising / 1.0 V falling threshold -> 100k/10k starts at ~13.5 V, stops at ~11 V.
# Pin-compatible with LMR50410 / LMR16006 / TPS560430 (the LMR50410 symbol is used).
# Absolute max VIN is 70 V: TVS1 clamps a surge near its 47.8 V breakdown, 69.4 V at the full 8.7 A.
part("U2", "Regulator_Switching:LMR50410", "LMR51610XDBVR", "thermostat:SOT-23-6_NarrowPad",
     {"1": "BUCK_CB", "2": "GND", "3": "BUCK_FB", "4": "BUCK_EN", "5": "VRECT", "6": "BUCK_SW"}, "5V buck",
     "Texas Instruments", "LMR51610XDBVR", "296-LMR51610XDBVRCT-ND")
R("R3", "100k", "VRECT", "BUCK_EN", "5V buck")
R("R4", "10k", "BUCK_EN", "GND", "5V buck")
part("C4", "Device:C", "0.1µF 50V X7R", FP_C, {"1": "BUCK_CB", "2": "BUCK_SW"}, "5V buck",
     "KEMET", "C0805C104K5RACTU", "399-C0805C104K5RACTUCT-ND")
part("L1", "Device:L", "33µH", "Inductor_SMD:L_Bourns_SRN6045TA", {"1": "BUCK_SW", "2": "+5V_BUCK"}, "5V buck",
     "Bourns", "SRN6045TA-330M", "SRN6045TA-330MCT-ND")
R("R7", "100k", "+5V_BUCK", "BUCK_FB", "5V buck")          # RFBT
R("R8", "18k", "BUCK_FB", "GND", "5V buck")                # RFBB
C10("C7", "+5V_BUCK", "GND", "5V buck")                     # 3 x 10 µF = the datasheet's 22 µF 25 V after DC bias
C10("C8", "+5V_BUCK", "GND", "5V buck")
C10("C10", "+5V_BUCK", "GND", "5V buck")

# ======================================================================== +5V to the panel
# D2 stops the panel's own USB-C 5 V (when plugged in for flashing) back-feeding the buck.
part("D2", "Device:D_Schottky", "B540C", "Diode_SMD:D_SMC_Handsoldering", {"1": "+5V", "2": "+5V_BUCK"}, "5V",
     "Diodes Inc", "B540C-13-F", "B540C-FDICT-ND")
part("C9", "Device:C_Polarized", "470µF 16V", "thermostat:CP_Radial_D8.0mm_L12.5mm_P3.50mm_LyingDown", {"1": "+5V", "2": "GND"},
     "5V", "KEMET", "ESE477M016AG3AA", "399-ESE477M016AG3AA-ND")

# ======================================================================== relay port expander
# TCA9554 at 0x20 (A2..A0 = GND). P1-P3 sink the relay LEDs (W1 Y1 G, low = on). At power-up every pin is an
# input with a weak pull-up, so all relays start off. P0 = 24 VAC sense (input), P4 = watchdog heartbeat.
part("U3", "Interface_Expansion:TCA9554DW", "TCA9554DWR", "Package_SO:SOIC-16W_7.5x10.3mm_P1.27mm",
     {"1": "GND", "2": "GND", "3": "GND", "4": "SENSE_24V", "5": "RLY_W1", "6": "RLY_Y1", "7": "RLY_G", "8": "GND",
      "9": "WD_HB", "14": "I2C_SCL", "15": "I2C_SDA", "16": "+3V3"}, "Expander",
     "Texas Instruments", "TCA9554DWR", "296-51632-1-ND")
C10("C12", "+3V3", "GND", "Expander")
# 24 VAC sense: buck output (5.24 V) x 15k / 25k = 3.1 V = high. 24 VAC gone (panel on battery/USB) = low.
R("R13", "10k", "+5V_BUCK", "SENSE_24V", "Expander")
R("R14", "15k", "SENSE_24V", "GND", "Expander")

# ======================================================================== watchdog: relay power only while the heartbeat runs
# 74LVC1G123: A = heartbeat, B = CLR = 3V3. Each falling edge on A restarts a ~R x C pulse on Q
# (100k x 10 µF = ~1 s; check on the bench). Firmware must toggle WD_HB at 2 Hz or faster.
# Q high -> Q2 (2N7002) pulls RLY_EN_N low -> Q1 (AO3401A) puts 3.3 V on RLY_PWR (the relay LEDs' supply).
# Power-up: the '123 holds Q low, so the relays stay off until firmware starts the heartbeat.
part("U6", "74xGxx:74LVC1G123", "SN74LVC1G123DCTR", "Package_SO:SSOP-8_2.95x2.8mm_P0.65mm",
     {"1": "WD_HB", "2": "+3V3", "3": "+3V3", "4": "GND", "5": "WD_Q", "6": "WD_C", "7": "WD_RC", "8": "+3V3"},
     "Watchdog", "Texas Instruments", "SN74LVC1G123DCTR", "296-18758-1-ND")
R("R10", "100k", "+3V3", "WD_RC", "Watchdog")            # Rext
C10("C13", "WD_RC", "WD_C", "Watchdog")                   # Cext: + side on Rext/Cext (pin 7)
C10("C14", "+3V3", "GND", "Watchdog")
R("R11", "100k", "WD_Q", "GND", "Watchdog")
part("Q2", "Transistor_FET:2N7002", "2N7002", FP_SOT23, {"1": "WD_Q", "2": "GND", "3": "RLY_EN_N"}, "Watchdog",
     "onsemi", "2N7002", "2N7002NCT-ND")
R("R12", "100k", "+3V3", "RLY_EN_N", "Watchdog")
# AO3401A: a JLC basic part. The gate only swings 0-3.3 V, inside its +-12 V.
part("Q1", "Transistor_FET:AO3401A", "AO3401A", FP_SOT23, {"1": "RLY_EN_N", "2": "+3V3", "3": "RLY_PWR"}, "Watchdog",
     "Alpha & Omega", "AO3401A", "")

# ======================================================================== relays
# AQV252GAX: 1 LED A, 2 LED K, 3 NC, 4 D, 5 S (common), 6 D. For AC, the load switches between 4 and 6.
# LED: RLY_PWR -> 330R -> LED -> expander pin (low = on): (3.3 - 1.14) / 330 = 6.5 mA (3 mA max to turn on).
# SMBJ43CA across each switch clamps the coil kick when a contactor or gas valve turns off. At coil-kick
# currents (<1 A) it clamps near its 47.8 V breakdown, under the relay's 60 V rating.
# K2/K4 and TVS3/TVS5 are skipped: those numbers were for W2/Y2, which this board doesn't have.
RELAYS = [(0, "K1", "W1"), (2, "K3", "Y1"), (4, "K5", "G")]
src = "R"
for i, k, out in RELAYS:
    led = f"RLY_{out}_A"
    blk = f"Relay {out}"
    R(f"R{30 + i}", "330", "RLY_PWR", led, blk)
    part(k, "Relay_SolidState:TLP3543", "AQV252GAX", "Package_DIP:SMDIP-6_W9.53mm",
         {"1": led, "2": f"RLY_{out}", "4": src, "6": out}, blk, "Panasonic", "AQV252GAX", "255-AQV252GAXCT-ND")
    part(f"TVS{2 + i}", "Device:D_TVS", "SMBJ43CA", "Diode_SMD:D_SMB_Handsoldering", {"1": src, "2": out}, blk,
         "Diodes Inc", "SMBJ43CA-13-F", "31-SMBJ43CA-13-FCT-ND")

# ======================================================================== temperature / humidity + expansion
# SHT40 on the slotted tongue. Route only these 4 nets across the neck, and keep pours off the tongue.
part("U5", "Sensor_Humidity:SHT4x", "SHT40-AD1B", "thermostat:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_LongPads",
     {"1": "I2C_SDA", "2": "I2C_SCL", "3": "+3V3", "4": "GND"}, "Sensor", "Sensirion", "SHT40-AD1B-R2",
     "1649-SHT40-AD1B-R2CT-ND")
C10("C21", "+3V3", "GND", "Sensor")

# ======================================================================== mounting holes
for i in range(1, 5):
    part(f"H{i}", "Mechanical:MountingHole", "M3", "MountingHole:MountingHole_3.2mm_M3", {}, "Mechanical")

# ======================================================================== JLC assembly
# LCSC numbers for the SMD parts JLC places (economic assembly, top side only).
# U5 (SHT40, LCSC C2909890) and C21 are on the top side, on and beside the tongue. They are hand-soldered and get
# no LCSC field. THT parts (J1, J8, D1, C1, C9) are hand-soldered too.
LCSC_BY_VALUE = {
    ("Device:R", "100k"): "C149504", ("Device:R", "10k"): "C17414", ("Device:R", "4.7k"): "C17673",
    ("Device:R", "15k"): "C17475", ("Device:R", "18k"): "C17506", ("Device:R", "330"): "C17630",
    ("Device:C", "10µF 25V"): "C15850",          # Samsung CL21A106KAYNNNE, 10 µF 25 V X5R 0805
    ("Device:C", "0.1µF 50V X7R"): "C49678",     # Yageo CC0805KRX7R9BB104
}
LCSC_BY_REF = {
    "C2": "C92775",       # Taiyo Yuden HMK325B7225KN-T
    "F1": "C45157",       # Littelfuse 0468001.NRHF (halogen-free 0468001.NR)
    "TVS1": "C135075", "TVS2": "C135075", "TVS4": "C135075", "TVS6": "C135075",   # Diodes SMBJ43CA-13-F
    "U2": "C20539658",    # TI LMR51610XDBVR
    "L1": "C2044311",     # Bourns SRN6045TA-330M
    "D2": "C72264",       # Diodes B540C-13-F
    "U3": "C2867511",     # TI TCA9554DWR
    "U6": "C123302",      # TI SN74LVC1G123DCTR
    "Q2": "C8545",        # 2N7002 (CJ, basic part)
    "Q1": "C15127",       # AOS AO3401A (basic part)
    "K1": "C425149", "K3": "C425149", "K5": "C425149",   # Panasonic AQV252GAX
}
# Every JLC extended part is hand-soldered, which saves about $64 in loading fees:
# K1/K3/K5, U3, U6, U2, L1, C2, D2, F1, R8 and the TVS diodes. JLC places only basic parts.
# Their LCSC numbers stay in LCSC_BY_REF for reference.
HAND_SOLDER = {"U5", "C21", "K1", "K3", "K5", "U3", "U6",
               "U2", "L1", "C2", "D2", "F1", "R8", "TVS1", "TVS2", "TVS4", "TVS6"}
for p in PARTS:
    if p["ref"] in HAND_SOLDER or p["fp"].startswith(("Connector", "TerminalBlock", "Diode_THT", "MountingHole",
                                                      "thermostat:CP_")):
        continue
    p["lcsc"] = LCSC_BY_REF.get(p["ref"]) or LCSC_BY_VALUE[(p["sym"], p["value"])]

# PCB net classes: (track mm, clearance mm, via dia, via drill, nets). 1 oz outer copper, sized for load:
# HVAC 1.0 mm (24 VAC coils < 1 A; W1/Y1/G are unfused, so ~2 A until the transformer or relay limits it);
# Power 0.8 mm (buck in/out and the panel's 5 V, 1 A max). Default 0.25 mm signals; +3V3 tracks are 0.4 mm and
# GND tracks 0.8 mm on the board. HVAC keeps 0.4 mm clearance for field wiring and surges (TVS clamps ~70 V).
NETCLASSES = {
    "HVAC": (1.0, 0.4, 1.0, 0.5, ["R", "RC_F", "W1", "Y1", "G"]),
    "Power": (0.8, 0.2, 0.8, 0.4, ["VRECT", "+5V", "+5V_BUCK", "BUCK_SW"]),
}
DEFAULT_CLASS = (0.25, 0.2, 0.8, 0.4)
GLOBAL_NETS = ["+5V", "+3V3", "GND"]
# ERC needs a PWR_FLAG on these: fed from off-board (transformer, the panel's 3.3 V), or by regulator
# outputs whose symbol pins aren't typed as power outputs
FLAG_NETS = ["VRECT", "GND", "+5V_BUCK", "+5V", "+3V3", "RLY_PWR"]


def nets():
    out = {}
    for p in PARTS:
        for pin, net in p["pins"].items():
            out.setdefault(net, []).append((p["ref"], pin))
    return out


if __name__ == "__main__":
    for net, pins in sorted(nets().items()):
        print(f"{net:14} {' '.join(f'{r}.{p}' for r, p in pins)}")
    singles = [n for n, p in nets().items() if len(p) < 2]
    print(f"\n{len(PARTS)} parts, {len(nets())} nets; single-pin nets: {singles or 'none'}")
