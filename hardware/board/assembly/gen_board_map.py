"""Assembly-map data (JSON) for the rev B base board, from a zone-filled COPY of thermostat_jlc.kicad_pcb.
Usage: python3 gen_board_map.py <filled.kicad_pcb> <out.json>. Read-only on the board."""
import json, math, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sexpr import parse, find, first

T = parse(open(sys.argv[1]).read())
f = float
r2 = lambda v: round(v, 3)


def val(node, key, i=1):
    n = first(node, key)
    return n[i] if n else None


def rot(x, y, a):
    t = math.radians(-a)
    return x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)


# ---------------------------------------------------------------- copper
tracks, segs = [], []
for s in find(T, 'segment'):
    a = [f(v) for v in first(s, 'start')[1:3]]; b = [f(v) for v in first(s, 'end')[1:3]]
    w = f(val(s, 'width')); lay = val(s, 'layer'); net = val(s, 'net')
    segs.append((a, b, w, lay, net))
    tracks.append([r2(w), lay[0], f"M{r2(a[0])} {r2(a[1])}L{r2(b[0])} {r2(b[1])}"])
netname = {}
for n in find(T, 'net'):
    if len(n) >= 3 and not isinstance(n[1], list):
        netname[n[1]] = n[2]
nm = lambda n: netname.get(n, n) if n is not None else ''
vias = []
for v in find(T, 'via'):
    x, y = [f(q) for q in first(v, 'at')[1:3]]
    vias.append((x, y, f(val(v, 'size')), f(val(v, 'drill')), nm(val(v, 'net'))))
fills = {'F.Cu': [], 'B.Cu': []}
pours = []
for z in find(T, 'zone'):
    net = nm(val(z, 'net'))
    for fp in find(z, 'filled_polygon'):
        pts = [(f(p[1]), f(p[2])) for p in first(fp, 'pts') if p[0] == 'xy']
        lay = val(fp, 'layer')
        fills[lay].append((net, pts))
        pours.append([lay[0], 'M' + 'L'.join(f"{r2(x)} {r2(y)}" for x, y in pts) + 'Z'])


def inpoly(x, y, pts):
    c = False
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def island(lay, net, x, y):
    for i, (n, pts) in enumerate(fills[lay]):
        if n == net and inpoly(x, y, pts):
            return i
    return None


fed = {'F.Cu': set(), 'B.Cu': set()}
for x, y, *_, net in vias:
    for lay in fed:
        i = island(lay, net, x, y)
        if i is not None:
            fed[lay].add(i)
# An island with no via, no track and no SMD pad of its net is pour only (shielding): its THT joints are optional.
smd_pts = {'F.Cu': [], 'B.Cu': []}
for fp_ in find(T, 'footprint'):
    at_ = first(fp_, 'at'); X_, Y_ = f(at_[1]), f(at_[2]); A_ = f(at_[3]) if len(at_) > 3 else 0.0
    for p_ in find(fp_, 'pad'):
        if str(p_[2]) != 'smd':
            continue
        pa_ = first(p_, 'at'); ox_, oy_ = rot(f(pa_[1]), f(pa_[2]), A_)
        smd_pts[val(fp_, 'layer')].append((X_ + ox_, Y_ + oy_, nm(val(p_, 'net'))))
pour_only = {'F.Cu': set(), 'B.Cu': set()}
for lay in fills:
    for i, (n, pts) in enumerate(fills[lay]):
        if i in fed[lay]:
            continue
        used = any(nm(sn) == n and l == lay and (inpoly(*a, pts) or inpoly(*b, pts)) for a, b, _, l, sn in segs) \
            or any(sn == n and inpoly(x, y, pts) for x, y, sn in smd_pts[lay])
        if not used:
            pour_only[lay].add(i)
print('pour-only islands', pour_only)

# ---------------------------------------------------------------- what each part does
FN = {
    'J1': 'HVAC terminals: R, W1, C, Y1, G (left to right as drawn). The 24 VAC transformer feeds R and C.',
    'J8': 'The one connector to the panel: I2C and 3.3 V in, 5 V out.',
    'F1': '1 A fuse on R, ahead of everything.',
    'TVS1': 'Clamps surges on the 24 VAC input.',
    'D1': 'Half-wave rectifier: 24 VAC to about 34 V DC. Board GND = C.',
    'C1': 'Bulk cap after the rectifier, carries the half-wave ripple. Lies down in its board cutout.',
    'C2': 'High-frequency input cap for the buck, right at its VIN pin.',
    'U2': 'LMR51610 buck: about 34 V DC to 5.24 V.',
    'R3': 'Buck enable divider, top (starts at about 13.5 V).', 'R4': 'Buck enable divider, bottom.',
    'C4': 'Buck bootstrap cap (BOOT to SW). The only 0.1 µF on the board.',
    'L1': 'Buck inductor.',
    'R7': 'Buck feedback, top (100k/18k sets 5.24 V).', 'R8': 'Buck feedback, bottom.',
    'C7': 'Buck output cap.', 'C8': 'Buck output cap.', 'C10': 'Buck output cap.',
    'D2': 'Stops the panel’s USB-C 5 V back-feeding the buck when you plug in to flash.',
    'C9': '5 V bulk cap at the panel connector. Lies down in its board cutout.',
    'R21': 'I2C SDA pull-up (helps over the cable).', 'R22': 'I2C SCL pull-up.',
    'C11': '3.3 V decoupling at the panel connector.',
    'U3': 'TCA9554 port expander at 0x20: drives the relays, reads 24 VAC sense, sends the heartbeat.',
    'C12': 'Expander 3.3 V decoupling.',
    'R13': '24 VAC sense divider, top.', 'R14': '24 VAC sense divider, bottom (reads 3.1 V while 24 VAC is on).',
    'U6': 'Relay watchdog (74LVC1G123): relay power stays on only while the heartbeat runs.',
    'R10': 'Watchdog timing resistor (100k with C13 = about 1 s).',
    'C13': 'Watchdog timing cap.', 'C14': 'Watchdog 3.3 V decoupling.',
    'R11': 'Pulldown on the watchdog output.',
    'Q2': 'Watchdog output stage: turns Q1 on.', 'R12': 'Keeps Q1 off unless the watchdog runs.',
    'Q1': 'Switches 3.3 V onto the relay LEDs (P-channel).',
    'U5': 'SHT40 temperature/humidity sensor, on the slotted tongue.',
    'C21': 'SHT40 decoupling.',
}
for k, r, t, out in (('K1', 'R30', 'TVS2', 'W1 (heat)'), ('K3', 'R32', 'TVS4', 'Y1 (cool)'), ('K5', 'R34', 'TVS6', 'G (fan)')):
    FN[k] = f'Solid-state relay: R to {out}.'
    FN[r] = f'LED current for the {out.split()[0]} relay (about 6.5 mA).'
    FN[t] = f'Clamps the coil kick across the {out.split()[0]} relay.'

THT_BODY = {}     # C1 and C9 sit in cutouts; drawn on the front
# Parts the fab places (basic parts). Everything else is hand-soldered.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from design import PARTS
FAB = {p['ref'] for p in PARTS if p.get('lcsc')}
def stage(ref, side):
    if ref in FAB: return 'fab'
    if ref in ('U5', 'C21'): return 'sensor'
    if side == 'T': return 'tht'
    return 'fine' if ref in ('U2', 'U3', 'U6') else 'smd'


def rcode(v):
    m = re.fullmatch(r'([\d.]+)([kM]?)', v)
    ohms = float(m[1]) * {'': 1, 'k': 1e3, 'M': 1e6}[m[2]]
    e = int(math.floor(math.log10(ohms))) - 1
    three = f"{round(ohms / 10 ** e):02d}{e}"
    e4 = int(math.floor(math.log10(ohms))) - 2
    four = f"{round(ohms / 10 ** e4):03d}{e4}"
    return three, four


def kind(lib, value):
    n = lib.split(':')[-1]
    if n.startswith('R_0805'): return 'res'
    if n.startswith(('C_0805', 'C_1210')): return 'cap'
    if n.startswith('Fuse'): return 'fuse'
    if n.startswith('L_'): return 'ind'
    if n == 'SOT-23': return 'fet'
    if n.startswith(('SOT-23-6', 'SSOP', 'SOIC', 'Sensirion')): return 'ic'
    if n.startswith(('D_SMC', 'D_SMB', 'D_DO-41')): return 'diode'
    if n.startswith('SMDIP'): return 'relay'
    if n.startswith('CP_Radial'): return 'ecap'
    if n.startswith('TerminalBlock'): return 'term'
    if n.startswith('JST_XH'): return 'jst'
    if n.startswith('MountingHole'): return 'hole'
    raise ValueError(n)


def describe(ref, k, v, npads):
    """(label, bag, note)"""
    if k == 'res':
        a, b = rcode(v)
        return v, f'{v}Ω 0805 resistor', f'No polarity. Marked {a} (5%) or {b} (1%).'
    if k == 'cap':
        if v.startswith('2.2'):
            return '2.2µF', '2.2µF 100V 1210 ceramic', 'No polarity. The big 1210 ceramic, only one on the board.'
        if v.startswith('0.1'):
            return '0.1µF', '0.1µF 50V 0805 ceramic', 'No polarity. Looks exactly like the 10µF caps, so keep its tape separate.'
        return '10µF', '10µF 25V 0805 ceramic', 'No polarity. Ceramics carry no marking, so take them straight from the tape.'
    if k == 'fuse':
        return 'Fuse 1A', '1A 63V 1206 fuse', 'No polarity.'
    if k == 'ind':
        return '33µH', '33µH inductor (SRN6045TA)', 'No polarity. Big pads: preheat with the iron flat on the pad, or use hot air.'
    if k == 'fet':
        other = 'Q2 (2N7002)' if v == 'AO3401A' else 'Q1 (AO3401A)'
        return v, f'{v} MOSFET (SOT-23)', f'Three legs: the single leg (drain) goes to the lone pad. Same package as {other}, so keep the two bags apart.'
    if k == 'ic':
        if v.startswith('SHT40'):
            return 'SHT40', 'SHT40 sensor (DFN-4)', ('Pin 1 is the filled dot at the start of the “SH4x” marking: put it at the pad marked 1. '
                                                    'Tin the pads lightly, place it, then touch each long pad from the outside. '
                                                    'Keep flux and solder away from the opening on top, and don’t wash it.')
        if v.startswith('SN74'):
            return 'Watchdog', '74LVC1G123 watchdog (SSOP-8, 0.65 mm)', ('Finest pitch on the board. Pin 1 (dot) to the pad marked 1. '
                                                                       'Tack one corner, check alignment with a loupe, then drag-solder and wick any bridges.')
        if v.startswith('LMR'):
            return 'Buck', 'LMR51610 buck (SOT-23-6)', 'Pin 1 (dot or bevel) to the pad marked 1. Tack one corner pin, check alignment, then the rest.'
        return 'TCA9554', 'TCA9554 expander (SOIC-16W)', 'Pin 1 (dot or bevelled edge) to the pad marked 1. Tack two opposite corners, check alignment, then the rest.'
    if k == 'diode':
        if v == 'SMBJ43CA':
            return 'TVS', 'SMBJ43CA TVS diode (SMB)', 'Bidirectional: no polarity, either way round works.'
        if v == '1N4007':
            return '1N4007', '1N4007 diode', 'Polarized. The band (cathode) goes at the band drawn on the map, the end marked K.'
        return 'B540C', 'B540C Schottky (SMC)', 'Polarized. The band (cathode) goes at the band drawn on the map.'
    if k == 'relay':
        return 'AQV252G', 'AQV252GAX relay (SMD-6)', 'Pin 1 (dot) to the pad marked 1. Tack one pin, check the other five sit on their pads, then the rest.'
    if k == 'ecap':
        return (v.split()[0], f'{v} electrolytic',
                'Polarized. Long leg (+) goes in the square pad marked +. The can lies in the cutout beside its pads. '
                'Set it so it stands no more than 4.2 mm above the front (wall side), level with L1 and the relays: '
                'the case has 5 mm there. Put a dab of RTV under it.')
    if k == 'term':
        return ('J1 HVAC', '5-way screw terminal (3 + 2, interlocked)',
                'Slide the 3-way and 2-way blocks together first. Body on the back (panel side) with the wire openings facing the 18 mm wire hole; '
                'solder its pins on the front.')
    if k == 'jst':
        return (f'{ref}', f'JST-XH {npads}-pin right-angle header',
                'Pin 1 goes in the square-pad hole. Body on the back (panel side), opening toward the board center. Solder it on the front.')
    return 'M3', 'M3 mounting hole', 'Mounting hole. Nothing to solder.'


def arcpath(ax, ay, bx, by, cx, cy):
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    cross = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    a1 = math.atan2(ay - uy, ax - ux); a3 = math.atan2(cy - uy, cx - ux)
    sweep = 1 if cross > 0 else 0
    span = (a3 - a1) % (2 * math.pi) if sweep else (a1 - a3) % (2 * math.pi)
    return f"M{r2(ax)} {r2(ay)}A{r2(r)} {r2(r)} 0 {1 if span > math.pi else 0} {sweep} {r2(cx)} {r2(cy)}"


parts, pins, extras = [], [], []
for fp in find(T, 'footprint'):
    lib = fp[1]
    layer = val(fp, 'layer')
    at = first(fp, 'at'); X, Y = f(at[1]), f(at[2]); A = f(at[3]) if len(at) > 3 else 0.0
    props = {p[1]: p[2] for p in find(fp, 'property')}
    ref, v = props['Reference'], props['Value']
    k = kind(lib, v)
    pd_types = [str(p[2]) for p in find(fp, 'pad')]
    smd = all(t == 'smd' for t in pd_types)
    side = ('F' if layer == 'F.Cu' else 'B') if smd else 'T'
    bs = THT_BODY.get(ref, layer[0]) if side == 'T' else side
    fab = layer[0] + '.Fab'

    line, fill, solid, xs, ys = '', '', '', [], []
    for g in fp:
        if not (isinstance(g, list) and g and str(g[0]).startswith('fp_')) or val(g, 'layer') != fab:
            continue
        t = g[0]
        if t == 'fp_line':
            a = [f(q) for q in first(g, 'start')[1:3]]; b = [f(q) for q in first(g, 'end')[1:3]]
            line += f"M{r2(a[0])} {r2(a[1])}L{r2(b[0])} {r2(b[1])}"; xs += [a[0], b[0]]; ys += [a[1], b[1]]
        elif t == 'fp_rect':
            a = [f(q) for q in first(g, 'start')[1:3]]; b = [f(q) for q in first(g, 'end')[1:3]]
            x0, x1 = sorted([a[0], b[0]]); y0, y1 = sorted([a[1], b[1]])
            fill += f"M{r2(x0)} {r2(y0)}H{r2(x1)}V{r2(y1)}H{r2(x0)}Z"; xs += [x0, x1]; ys += [y0, y1]
        elif t == 'fp_circle':
            c = [f(q) for q in first(g, 'center')[1:3]]; e = [f(q) for q in first(g, 'end')[1:3]]
            r = math.hypot(e[0] - c[0], e[1] - c[1])
            fill += f"M{r2(c[0] - r)} {r2(c[1])}a{r2(r)} {r2(r)} 0 1 0 {r2(2 * r)} 0a{r2(r)} {r2(r)} 0 1 0 {r2(-2 * r)} 0Z"
            xs += [c[0] - r, c[0] + r]; ys += [c[1] - r, c[1] + r]
        elif t == 'fp_poly':
            pts = [(f(p[1]), f(p[2])) for p in first(g, 'pts') if p[0] == 'xy']
            fill += 'M' + 'L'.join(f"{r2(x)} {r2(y)}" for x, y in pts) + 'Z'; xs += [p[0] for p in pts]; ys += [p[1] for p in pts]
        elif t == 'fp_arc':
            s_ = [f(q) for q in first(g, 'start')[1:3]]; m_ = [f(q) for q in first(g, 'mid')[1:3]]; e_ = [f(q) for q in first(g, 'end')[1:3]]
            line += arcpath(*s_, *m_, *e_); xs += [s_[0], e_[0]]; ys += [s_[1], e_[1]]
    nfab = len(xs)

    pads = []
    for p in find(fp, 'pad'):
        num, ptype, shape = p[1], str(p[2]), str(p[3])
        pa = first(p, 'at'); px, py = f(pa[1]), f(pa[2]); pang = f(pa[3]) if len(pa) > 3 else 0.0
        w, h = [f(q) for q in first(p, 'size')[1:3]]
        dr = first(p, 'drill'); drill = f(dr[1]) if dr else 0.0
        net = nm(val(p, 'net'))
        ax, ay = rot(px, py, A); ax += X; ay += Y
        sh = 'c' if shape == 'circle' else ('o' if shape == 'oval' else 'r')
        conn = ''
        if ptype == 'thru_hole' and net and not net.startswith('unconnected'):
            rr = max(w, h) / 2 + 0.05
            for lay in ('F.Cu', 'B.Cu'):
                hit = any(l == lay and n == net and min(math.dist((ax, ay), a), math.dist((ax, ay), b)) <= rr
                          for a, b, _, l, n in ((a, b, w_, l, nm(n)) for a, b, w_, l, n in segs))
                isl = island(lay, net, ax, ay)
                if hit:
                    conn += lay[0]
                elif isl is not None:
                    conn += lay[0].lower() if (isl in fed[lay] or isl in pour_only[lay]) else lay[0]
        pads.append([num, sh, r2(px), r2(py), r2(pang - A), r2(w), r2(h), r2(drill), conn, net.lstrip('/')])
        xs += [px - w / 2, px + w / 2]; ys += [py - h / 2, py + h / 2]

    corners = [rot(x, y, A) for x in (min(xs), max(xs)) for y in (min(ys), max(ys))]
    bb = [r2(X + min(c[0] for c in corners)), r2(Y + min(c[1] for c in corners)),
          r2(X + max(c[0] for c in corners)), r2(Y + max(c[1] for c in corners))]

    if k in ('diode', 'relay', 'ind', 'fuse', 'term') and nfab:
        fx, fy = xs[:nfab], ys[:nfab]
        if v == '1N4007':   # body only, not the lead lines: the fab rect
            m = re.search(r'M([-\d.]+) ([-\d.]+)H([-\d.]+)V([-\d.]+)', fill)
            x0, y0, x1, y1 = (float(m[i]) for i in range(1, 5)) if m else (min(fx), min(fy), max(fx), max(fy))
            x0, x1 = sorted([x0, x1]); y0, y1 = sorted([y0, y1])
        else:
            x0, x1, y0, y1 = min(fx), max(fx), min(fy), max(fy)
        fill = f"M{r2(x0)} {r2(y0)}H{r2(x1)}V{r2(y1)}H{r2(x0)}Z"
        if k == 'diode' and v != 'SMBJ43CA':
            p1 = next(pd for pd in pads if pd[0] == '1')   # pad 1 = cathode
            long_x = (x1 - x0) >= (y1 - y0)
            if long_x:
                bw = (x1 - x0) * 0.14
                bx = x0 + (x1 - x0) * 0.08 if p1[2] < (x0 + x1) / 2 else x1 - (x1 - x0) * 0.08 - bw
                solid = f"M{r2(bx)} {r2(y0)}H{r2(bx + bw)}V{r2(y1)}H{r2(bx)}Z"
            else:
                bh = (y1 - y0) * 0.14
                by = y0 + (y1 - y0) * 0.08 if p1[3] < (y0 + y1) / 2 else y1 - (y1 - y0) * 0.08 - bh
                solid = f"M{r2(x0)} {r2(by)}H{r2(x1)}V{r2(by + bh)}H{r2(x0)}Z"
        line = ''

    label, bag, note = describe(ref, k, v, len(pads))
    # through-hole: joints needed on the BODY side (copper there, where the far-side joint can't reach it)
    top, topopt = [], []     # holes are plated: one joint per pin, on the side away from the body
    parts.append(dict(ref=ref, st=stage(ref, side), val=v, k=k, side=side, bs=bs, name=label, bag=bag, fn=FN.get(ref, ''), note=note,
                      x=r2(X), y=r2(Y), a=A, bb=bb, line=line, fill=fill, solid=solid, pads=pads, top=top, topopt=topopt))

    # pin labels: [ref, x, y, text, nx, ny, side-shown]
    def plabel(pd, txt, nx, ny, show):
        wx, wy = rot(nx, ny, A); L = math.hypot(wx, wy) or 1
        ox, oy = rot(pd[2], pd[3], A)
        pins.append([ref, r2(X + ox), r2(Y + oy), txt, r2(wx / L), r2(wy / L), show])
    cx = sum(pd[2] for pd in pads) / len(pads); cy = sum(pd[3] for pd in pads) / len(pads)
    show = side if side != 'T' else 'T'
    if k == 'fet':
        for pd in pads:
            plabel(pd, {'1': 'G', '2': 'S', '3': 'D'}[pd[0]], pd[2] - cx, pd[3] - cy, show)
    elif k in ('ic', 'relay'):
        p1 = next(pd for pd in pads if pd[0] == '1')
        plabel(p1, '1', p1[2] - cx, p1[3] - cy, show)
    elif k == 'ecap':
        p1 = next(pd for pd in pads if pd[0] == '1')
        plabel(p1, '+', p1[2] - cx, p1[3] - cy, 'T')
    elif k == 'diode' and v == '1N4007':
        p1 = next(pd for pd in pads if pd[0] == '1')
        plabel(p1, 'K', p1[2] - cx, p1[3] - cy, 'T')
    elif k in ('jst', 'term'):
        names = {'GND': 'C (GND)' if k == 'term' else 'GND', '+5V': '5V', '+3V3': '3V3', 'I2C_SCL': 'SCL', 'I2C_SDA': 'SDA'}
        spread_x = max(pd[2] for pd in pads) - min(pd[2] for pd in pads)
        for pd in pads:
            txt = names.get(pd[9], pd[9])
            if spread_x > 0.5:
                plabel(pd, txt, 0, 1 if k == 'term' else -1, 'T')
            else:
                plabel(pd, txt, -1, 0, 'T')

# outline: polygon(s) + circles on Edge.Cuts
outline, holes, xs, ys = '', [], [], []
for g in find(T, 'gr_poly'):
    if val(g, 'layer') != 'Edge.Cuts':
        continue
    pts = [(f(p[1]), f(p[2])) for p in first(g, 'pts') if p[0] == 'xy']
    outline += 'M' + 'L'.join(f"{r2(x)} {r2(y)}" for x, y in pts) + 'Z'
    xs += [p[0] for p in pts]; ys += [p[1] for p in pts]
for g in find(T, 'gr_circle'):
    if val(g, 'layer') != 'Edge.Cuts':
        continue
    c = [f(q) for q in first(g, 'center')[1:3]]; e = [f(q) for q in first(g, 'end')[1:3]]
    r = math.hypot(e[0] - c[0], e[1] - c[1])
    holes.append([r2(c[0]), r2(c[1]), r2(r)])
D = dict(board=[min(xs), min(ys), max(xs), max(ys)], outline=outline, holes=holes, parts=parts, pins=pins,
         extras=extras, tracks=tracks, pours=pours)
json.dump(D, open(sys.argv[2], 'w'), ensure_ascii=False, separators=(',', ':'))

print(D['board'], len([p for p in parts if p['k'] != 'hole']), 'parts')
