#!/usr/bin/env python3
"""
Z-axis up/down cycler for Bambu Lab printers (rail / lead screw cleaning).

Builds a complete, printable .gcode.3mf from scratch (no dummy/sliced file needed),
including thumbnail PNGs, plus a plain .gcode copy. Pure standard-library Python.

Bambu firmware has no G-code loop command, so the "infinite" loop is unrolled:
the default 200 cycles runs for hours. Stop the job on the printer to exit.

Usage:
  python bed_cycle.py --list                    -> show supported printers and Z limits
  python bed_cycle.py                           -> H2D: bed_cycle_h2d.gcode(.3mf)
  python bed_cycle.py --printer x1c --speed 5   -> bed_cycle_x1c.gcode(.3mf)
  python bed_cycle.py --printer all             -> one file pair per printer
Options: --printer NAME|all --top 10 --bottom (printer max - 5) --speed 10 --dwell 10 --cycles 200 --out NAME

Printer IDs and build volumes come from Bambu Studio's official printer profiles.
A1 / A1 mini: Z moves the gantry, not the bed; the same file cycles their Z screws.
"""
import argparse, hashlib, json, struct, sys, zipfile, zlib
from datetime import date

# ---------------------------------------------------------------- printer table
STUDIO_VER = "02.08.02.61"
BED_TYPE, BED_TYPE_KEY = "Textured PEI Plate", "textured_plate"   # display only; nothing is printed
PRINTERS = {
    'a1mini': {'name': 'Bambu Lab A1 mini', 'model_id': 'N1', 'tag': 'A1 MINI', 'zmax': 180.0, 'area': ['0x0', '180x0', '180x180', '0x180'], 'height': '180', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL A1M', 'filament_profile': 'Bambu PLA Basic @BBL A1M', 'gantry_z': True},
    'a1': {'name': 'Bambu Lab A1', 'model_id': 'N2S', 'tag': 'A1', 'zmax': 256.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '256', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL A1', 'filament_profile': 'Bambu PLA Basic @BBL A1', 'gantry_z': True},
    'a2l': {'name': 'Bambu Lab A2L', 'model_id': 'N9', 'tag': 'A2L', 'zmax': 325.0, 'area': ['0x0', '330x0', '330x320', '0x320'], 'height': '325', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL A2L', 'filament_profile': 'Bambu PLA Basic @BBL A2L 0.4 nozzle', 'gantry_z': False},
    'h2c': {'name': 'Bambu Lab H2C', 'model_id': 'O1C2', 'tag': 'H2C', 'zmax': 320.0, 'area': ['0x0', '330x0', '330x320', '0x320'], 'height': '325', 'ext_types': ['Direct Drive', 'Direct Drive'], 'ext_area': ['0x0,325x0,325x320,0x320', '25x0,330x0,330x320,25x320'], 'ext_h': ['320', '325'], 'phys': ['1', '0'], 'master': '2', 'print_profile': '0.20mm Standard @BBL H2C', 'filament_profile': 'Bambu PLA Basic @BBL H2C', 'gantry_z': False},
    'h2dpro': {'name': 'Bambu Lab H2D Pro', 'model_id': 'O1E', 'tag': 'H2D PRO', 'zmax': 320.0, 'area': ['0x0', '350x0', '350x320', '0x320'], 'height': '325', 'ext_types': ['Direct Drive', 'Direct Drive'], 'ext_area': ['0x0,325x0,325x320,0x320', '25x0,350x0,350x320,25x320'], 'ext_h': ['320', '325'], 'phys': ['1', '0'], 'master': '2', 'print_profile': '0.20mm Standard @BBL H2DP', 'filament_profile': 'Bambu PLA Basic @BBL H2DP', 'gantry_z': False},
    'h2d': {'name': 'Bambu Lab H2D', 'model_id': 'O1D', 'tag': 'H2D', 'zmax': 320.0, 'area': ['0x0', '350x0', '350x320', '0x320'], 'height': '325', 'ext_types': ['Direct Drive', 'Direct Drive'], 'ext_area': ['0x0,325x0,325x320,0x320', '25x0,350x0,350x320,25x320'], 'ext_h': ['320', '325'], 'phys': ['1', '0'], 'master': '2', 'print_profile': '0.20mm Standard @BBL H2D', 'filament_profile': 'Bambu PLA Basic @BBL H2D', 'gantry_z': False},
    'h2s': {'name': 'Bambu Lab H2S', 'model_id': 'O1S', 'tag': 'H2S', 'zmax': 340.0, 'area': ['0x0', '340x0', '340x320', '0x320'], 'height': '340', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL H2S', 'filament_profile': 'Bambu PLA Basic @BBL H2S', 'gantry_z': False},
    'h3c': {'name': 'Bambu Lab H3C', 'model_id': 'N10', 'tag': 'H3C', 'zmax': 325.0, 'area': ['0x0', '330x0', '330x320', '0x320'], 'height': '325', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL H3C', 'filament_profile': 'Bambu PLA Basic @BBL H3C', 'gantry_z': False},
    'p1p': {'name': 'Bambu Lab P1P', 'model_id': 'C11', 'tag': 'P1P', 'zmax': 250.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '250', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL P1P', 'filament_profile': 'Bambu PLA Basic @BBL P1P', 'gantry_z': False},
    'p1s': {'name': 'Bambu Lab P1S', 'model_id': 'C12', 'tag': 'P1S', 'zmax': 250.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '250', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL X1C', 'filament_profile': 'Bambu PLA Basic @BBL P1S 0.4 nozzle', 'gantry_z': False},
    'p2s': {'name': 'Bambu Lab P2S', 'model_id': 'N7', 'tag': 'P2S', 'zmax': 256.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '256', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL P2S', 'filament_profile': 'Bambu PLA Basic @BBL P2S', 'gantry_z': False},
    'p3c': {'name': 'Bambu Lab P3C', 'model_id': 'N11', 'tag': 'P3C', 'zmax': 260.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '260', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL P3C', 'filament_profile': 'Bambu PLA Basic @BBL P3C', 'gantry_z': False},
    'x1c': {'name': 'Bambu Lab X1 Carbon', 'model_id': 'BL-P001', 'tag': 'X1C', 'zmax': 250.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '250', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL X1C', 'filament_profile': 'Bambu PLA Basic @BBL X1C', 'gantry_z': False},
    'x1': {'name': 'Bambu Lab X1', 'model_id': 'BL-P002', 'tag': 'X1', 'zmax': 250.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '250', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL X1C', 'filament_profile': 'Bambu PLA Basic @BBL X1', 'gantry_z': False},
    'x1e': {'name': 'Bambu Lab X1E', 'model_id': 'C13', 'tag': 'X1E', 'zmax': 250.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '250', 'ext_types': ['Direct Drive'], 'ext_area': [], 'ext_h': [], 'phys': ['0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL X1C', 'filament_profile': 'Bambu PLA Basic @BBL X1C', 'gantry_z': False},
    'x2d': {'name': 'Bambu Lab X2D', 'model_id': 'N6', 'tag': 'X2D', 'zmax': 256.0, 'area': ['0x0', '256x0', '256x256', '0x256'], 'height': '261', 'ext_types': ['Direct Drive', 'Bowden'], 'ext_area': ['0x0,256x0,256x256,0x256', '20.5x0,256x0,256x256,20.5x256'], 'ext_h': ['261', '256'], 'phys': ['1', '0'], 'master': '1', 'print_profile': '0.20mm Standard @BBL X2D', 'filament_profile': 'Bambu PLA Basic @BBL X2D 0.4 nozzle', 'gantry_z': False},
}

# ---------------------------------------------------------------- args
p = argparse.ArgumentParser(description="Bambu Lab Z up/down cycler for rail cleaning")
p.add_argument("--printer", default="h2d", help="printer key (see --list), or 'all'. Default h2d")
p.add_argument("--list", action="store_true", help="list supported printers and exit")
p.add_argument("--top", type=float, default=10.0, help="Z at top of travel, mm (bed nearest nozzle). Keep >= 5")
p.add_argument("--bottom", type=float, default=None, help="Z at bottom of travel, mm (default: printer max - 5)")
p.add_argument("--speed", type=float, default=10.0, help="Z speed, mm/s (all models allow >= 20)")
p.add_argument("--dwell", type=int, default=10, help="pause at top and at bottom, seconds")
p.add_argument("--cycles", type=int, default=200, help="number of full up/down cycles")
p.add_argument("--out", default=None, help="output base name (default bed_cycle_<printer>)")
args = p.parse_args()

if args.list:
    print(f"{'key':8} {'printer':22} {'Z max':>6}  default range")
    for k, v in PRINTERS.items():
        note = "  (gantry moves)" if v["gantry_z"] else ""
        print(f"{k:8} {v['name']:22} {v['zmax']:6g}  Z{args.top:g}-{v['zmax'] - 5:g}{note}")
    sys.exit(0)

key = args.printer.lower().replace(" ", "").replace("-", "").replace("_", "")
key = {"x1carbon": "x1c", "h3": "h3c", "a1m": "a1mini", "h2dp": "h2dpro"}.get(key, key)
if key == "all":
    import subprocess
    rest, skip = [], False
    for x in sys.argv[1:]:
        if skip: skip = False; continue
        if x == "--printer": skip = True; continue
        if x.startswith("--printer="): continue
        rest.append(x)
    for k in PRINTERS:
        subprocess.run([sys.executable, sys.argv[0], "--printer", k] + rest, check=True)
    sys.exit(0)
if key not in PRINTERS:
    p.error(f"unknown printer '{args.printer}'. Choose one of: {', '.join(PRINTERS)}, all")

a = args
P = PRINTERS[key]
if a.bottom is None:
    a.bottom = P["zmax"] - 5
if a.out is None:
    a.out = f"bed_cycle_{key}"
if a.top < 5 or a.bottom > P["zmax"] or a.bottom <= a.top:
    p.error(f"{P['tag']}: need 5 <= top < bottom <= {P['zmax']:g}")

PRINTER_MODEL, PRINTER_MODEL_ID, SHORT = P["name"], P["model_id"], P["tag"]
PRINTER_SETTINGS_ID = P["name"] + " 0.4 nozzle"
N = len(P["ext_types"])
EXT_ID = P["master"]                                   # extruder that carries the placeholder filament
EXT_TYPE = " ".join("1" if t == "Bowden" else "0" for t in P["ext_types"])
NOZ_DIAMS = ",".join(["0.4"] * N)
NOZ_LIST = json.dumps(["0.4"] * N)
EXTRUDER_TYPE = json.dumps(P["ext_types"])
VOL_TYPE = json.dumps(["Standard"] * N)
DUAL_EXTRA = ""
if N > 1:
    DUAL_EXTRA = (f'\n    "physical_extruder_map": {json.dumps(P["phys"])},'
                  f'\n    "master_extruder_id": "{P["master"]}",'
                  f'\n    "extruder_printable_area": {json.dumps(P["ext_area"])},'
                  f'\n    "extruder_printable_height": {json.dumps(P["ext_h"])},')
FIL_PROFILE = P["filament_profile"]
LABEL = ("Z CYCLE " if P["gantry_z"] else "BED CYCLE ") + SHORT

base = a.out
for ext in (".gcode.3mf", ".3mf", ".gcode"):
    if base.lower().endswith(ext):
        base = base[: -len(ext)]

f = int(a.speed * 60)
travel = a.bottom - a.top
cycle_s = 2 * (travel / a.speed) + 2 * a.dwell
total_s = int(cycle_s * a.cycles)
hms = f"{total_s // 3600}h {total_s % 3600 // 60}m {total_s % 60}s"

# ---------------------------------------------------------------- G-code
L = [
    "; HEADER_BLOCK_START",
    "; generated by bed_cycle.py (Z cycle for rail cleaning, not sliced)",
    f"; model printing time: {hms}; total estimated time: {hms}",
    "; total layer number: 1",
    "; total filament length [mm] : 0.00",
    "; total filament volume [cm^3] : 0.00",
    "; total filament weight [g] : 0.00",
    f"; max_z_height: {a.bottom:.2f}",
    "; filament: 1",
    "; HEADER_BLOCK_END",
    "",
    "; Bed cycle for rail/screw cleaning - stop the job to exit",
    f"; top Z{a.top}  bottom Z{a.bottom}  {a.speed} mm/s  dwell {a.dwell}s  {a.cycles} cycles (~{hms})",
    "M104 S0 ; nozzle heater off",
    "M140 S0 ; bed heater off",
    "M106 S0 ; part fan off",
    "G90 ; absolute positioning",
    "M17 ; motors on",
    "G28 ; home all axes (Z home needed for known position)",
    f"G1 Z{a.top} F600 ; go to top",
    "M400",
]
for i in range(a.cycles):
    L += [
        f"M73 P{int(100 * i / a.cycles)} R{int((total_s - i * cycle_s) / 60)}",
        f"G1 Z{a.bottom} F{f} ; down",
        "M400",
        f"G4 S{a.dwell} ; pause at bottom",
        f"G1 Z{a.top} F{f} ; up",
        "M400",
        f"G4 S{a.dwell} ; pause at top",
    ]
L += ["M73 P100 R0", "M84 ; motors off", ""]
gcode = "\n".join(L).encode()
md5 = hashlib.md5(gcode).hexdigest().upper()

# ---------------------------------------------------------------- tiny raster + PNG writer
FONT = {  # 5x7 bitmap font, rows top->bottom, 5 bits each
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    " ": "00000 00000 00000 00000 00000 00000 00000", "-": "00000 00000 00000 11111 00000 00000 00000",
    ".": "00000 00000 00000 00000 00000 01100 01100", "/": "00001 00010 00010 00100 01000 01000 10000",
    ":": "00000 01100 01100 00000 01100 01100 00000",
}


class Canvas:
    def __init__(self, w, h, bg=(0, 0, 0, 0)):
        self.w, self.h = w, h
        self.px = [list(bg) for _ in range(w * h)]

    def rect(self, x0, y0, x1, y1, c):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(self.w, int(x1)), min(self.h, int(y1))
        for y in range(y0, y1):
            row = y * self.w
            for x in range(x0, x1):
                self.px[row + x] = list(c)

    def poly(self, pts, c):
        ys = [q[1] for q in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            yc = y + 0.5
            xs = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.rect(round(xs[i]), y, round(xs[i + 1]), y + 1, c)

    def text(self, s, cx, y, size, c):
        """Draw text centred on cx; size = pixel height of a glyph."""
        u = size / 7.0
        width = len(s) * 6 * u - u
        x = cx - width / 2
        for ch in s.upper():
            rows = FONT.get(ch, FONT[" "]).split()
            for r, bits in enumerate(rows):
                for col, b in enumerate(bits):
                    if b == "1":
                        self.rect(x + col * u, y + r * u, x + (col + 1) * u + 0.999, y + (r + 1) * u + 0.999, c)
            x += 6 * u

    def downsample(self, k):
        out = Canvas(self.w // k, self.h // k)
        for y in range(out.h):
            for x in range(out.w):
                acc = [0, 0, 0, 0]
                for dy in range(k):
                    row = (y * k + dy) * self.w + x * k
                    for dx in range(k):
                        r, g, b, al = self.px[row + dx]
                        acc[0] += r * al; acc[1] += g * al; acc[2] += b * al; acc[3] += al
                n = k * k
                al = acc[3]
                out.px[y * out.w + x] = [acc[0] // al, acc[1] // al, acc[2] // al, al // n] if al else [0, 0, 0, 0]
        return out

    def png(self):
        raw = bytearray()
        for y in range(self.h):
            raw.append(0)
            for p_ in self.px[y * self.w:(y + 1) * self.w]:
                raw.extend(p_)
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def draw_icon(size, lit=True, labels=True, ss=2):
    """Front view of the gantry: rails, lead screws, bed, and an up/down arrow."""
    S = size * ss
    k = S / 512.0
    c = Canvas(S, S)
    sh = 1.0 if lit else 0.7
    def col(r, g, b, al=255):
        return (int(r * sh), int(g * sh), int(b * sh), al)
    frame, rail, screw = col(70, 74, 80), col(165, 170, 178), col(205, 160, 70)
    bed, bedtop, green = col(40, 42, 46), col(120, 125, 132), col(0, 174, 66)
    white = col(240, 240, 240)
    R = lambda x0, y0, x1, y1, cc: c.rect(x0 * k, y0 * k, x1 * k, y1 * k, cc)
    # frame (top bar with nozzle, base)
    R(56, 70, 456, 92, frame)
    c.poly([(246 * k, 92 * k), (266 * k, 92 * k), (260 * k, 108 * k), (252 * k, 108 * k)], col(200, 200, 200))
    R(56, 430, 456, 452, frame)
    # rails + lead screws (threads as stripes)
    for x in (80, 412):
        R(x, 92, x + 20, 430, rail)
    for x in (130, 368):
        R(x + 4, 92, x + 10, 430, col(150, 115, 45))
        for y in range(96, 428, 14):
            R(x, y, x + 14, y + 6, screw)
    # bed at mid-height
    R(70, 236, 442, 252, bedtop)
    R(70, 252, 442, 270, bed)
    # double arrow (up and down) centred on the bed
    cx = 256
    c.poly([(cx * k, 112 * k), ((cx + 46) * k, 170 * k), ((cx + 18) * k, 170 * k), ((cx + 18) * k, 226 * k),
            ((cx - 18) * k, 226 * k), ((cx - 18) * k, 170 * k), ((cx - 46) * k, 170 * k)], green)
    c.poly([(cx * k, 412 * k), ((cx + 46) * k, 354 * k), ((cx + 18) * k, 354 * k), ((cx + 18) * k, 280 * k),
            ((cx - 18) * k, 280 * k), ((cx - 18) * k, 354 * k), ((cx - 46) * k, 354 * k)], green)
    if labels:
        c.text(LABEL, 256 * k, 14 * k, min(40, 470 * 7 / (6 * len(LABEL))) * k, white)
        c.text(f"Z{a.top:g}-{a.bottom:g}  {a.speed:g}MM/S", 256 * k, 466 * k, 22 * k, white)
        c.text(f"DWELL {a.dwell}S  X{a.cycles}", 256 * k, 494 * k, 14 * k, white)
    return c.downsample(ss) if ss > 1 else c


def draw_top(size=512):
    """Top view of the empty plate."""
    c = Canvas(size, size)
    k = size / 512.0
    c.rect(36 * k, 56 * k, 476 * k, 456 * k, (90, 94, 100, 255))
    c.rect(48 * k, 68 * k, 464 * k, 444 * k, (150, 155, 162, 255))
    c.text("NO OBJECTS", 256 * k, 236 * k, 40 * k, (40, 42, 46, 255))
    return c


print("drawing thumbnails...")
png_plate = draw_icon(512, lit=True).png()
png_nolight = draw_icon(512, lit=False).png()
png_small = draw_icon(128, lit=True, labels=False, ss=4).png()
png_top = draw_top().png()
png_pick = Canvas(512, 512).png()  # pick map: no objects -> fully transparent

# ---------------------------------------------------------------- package XML/JSON
today = date.today().isoformat()
content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
 <Default Extension="png" ContentType="image/png"/>
 <Default Extension="gcode" ContentType="text/x.gcode"/>
</Types>
"""
rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
 <Relationship Target="/Metadata/plate_1.png" Id="rel-2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"/>
 <Relationship Target="/Metadata/plate_1.png" Id="rel-4" Type="http://schemas.bambulab.com/package/2021/cover-thumbnail-middle"/>
 <Relationship Target="/Metadata/plate_1_small.png" Id="rel-5" Type="http://schemas.bambulab.com/package/2021/cover-thumbnail-small"/>
</Relationships>
"""
model = f"""<?xml version="1.0" encoding="UTF-8"?>
<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">
 <metadata name="Application">BambuStudio-{STUDIO_VER}</metadata>
 <metadata name="BambuStudio:3mfVersion">1</metadata>
 <metadata name="CreationDate">{today}</metadata>
 <metadata name="ModificationDate">{today}</metadata>
 <metadata name="Thumbnail_Middle">/Metadata/plate_1.png</metadata>
 <metadata name="Thumbnail_Small">/Metadata/plate_1_small.png</metadata>
 <metadata name="Title">Bed Cycle {SHORT} - Rail Cleaning</metadata>
 <resources>
 </resources>
 <build/>
</model>
"""
model_settings = f"""<?xml version="1.0" encoding="UTF-8"?>
<config>
  <plate>
    <metadata key="plater_id" value="1"/>
    <metadata key="plater_name" value="Bed Cycle"/>
    <metadata key="locked" value="false"/>
    <metadata key="filament_map_mode" value="Auto For Flush"/>
    <metadata key="filament_maps" value="{EXT_ID}"/>
    <metadata key="filament_volume_maps" value="0"/>
    <metadata key="gcode_file" value="Metadata/plate_1.gcode"/>
    <metadata key="thumbnail_file" value="Metadata/plate_1.png"/>
    <metadata key="thumbnail_no_light_file" value="Metadata/plate_no_light_1.png"/>
    <metadata key="top_file" value="Metadata/top_1.png"/>
    <metadata key="pick_file" value="Metadata/pick_1.png"/>
    <metadata key="pattern_bbox_file" value="Metadata/plate_1.json"/>
  </plate>
</config>
"""
model_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Target="/Metadata/plate_1.gcode" Id="rel-1" Type="http://schemas.bambulab.com/package/2021/gcode"/>
</Relationships>
"""
# One placeholder filament (0 g used) so the printer / send dialog has something to map.
slice_info = f"""<?xml version="1.0" encoding="UTF-8"?>
<config>
  <header>
    <header_item key="X-BBL-Client-Type" value="slicer"/>
    <header_item key="X-BBL-Client-Version" value="{STUDIO_VER}"/>
  </header>
  <plate>
    <metadata key="index" value="1"/>
    <metadata key="extruder_type" value="{EXT_TYPE}"/>
    <metadata key="nozzle_volume_type" value="{EXT_TYPE}"/>
    <metadata key="printer_model_id" value="{PRINTER_MODEL_ID}"/>
    <metadata key="nozzle_diameters" value="{NOZ_DIAMS}"/>
    <metadata key="timelapse_type" value="0"/>
    <metadata key="prediction" value="{total_s}"/>
    <metadata key="weight" value="0.00"/>
    <metadata key="pause_count" value="0"/>
    <metadata key="first_layer_time" value="0"/>
    <metadata key="outside" value="false"/>
    <metadata key="support_used" value="false"/>
    <metadata key="label_object_enabled" value="false"/>
    <metadata key="support_material_on_wipe_tower" value="false"/>
    <metadata key="enable_filament_dynamic_map" value="false"/>
    <metadata key="has_filament_switcher" value="false"/>
    <metadata key="filament_maps" value="{EXT_ID}"/>
    <metadata key="limit_filament_maps" value="0"/>
    <filament id="1" tray_info_idx="GFA00" type="PLA" color="#FFFFFF" used_m="0.00" used_g="0.00" group_id="1" nozzle_diameter="0.40" volume_type="Standard" used_for_object="true" used_for_support="false" total_load_time="0.00" total_unload_time="0.00"/>
    <nozzle id="1" extruder_id="{EXT_ID}" nozzle_diameter="0.4" volume_type="Standard"/>
    <layer_filament_lists>
      <layer_filament_list filament_list="0" layer_ranges="0 0" />
    </layer_filament_lists>
  </plate>
</config>
"""
plate_json = ('{"bbox_all":[0,0,0,0],"bbox_objects":[],"bed_type":"%s","filament_colors":["#FFFFFF"],'
              '"filament_ids":[0],"first_extruder":0,"first_layer_time":0,"is_seq_print":false,'
              '"nozzle_diameter":0.4000000059604645,"version":2}' % BED_TYPE_KEY)
filament_seq = '{"plate_1":{"nozzle_sequence":[1],"optimal_assignment":[0],"sequence":[1]}}'
# Minimal project settings: enough for Bambu Studio / Handy to identify the printer.
project_settings = f"""{{
    "from": "project",
    "name": "project_settings",
    "version": "{STUDIO_VER}",
    "printer_technology": "FFF",
    "gcode_flavor": "marlin",
    "printer_model": "{PRINTER_MODEL}",
    "printer_settings_id": "{PRINTER_SETTINGS_ID}",
    "printer_variant": "0.4",
    "print_settings_id": "{P["print_profile"]}",
    "filament_settings_id": ["{FIL_PROFILE}"],
    "filament_type": ["PLA"],
    "filament_colour": ["#FFFFFF"],
    "default_filament_profile": ["{FIL_PROFILE}"],
    "curr_bed_type": "{BED_TYPE}",
    "nozzle_diameter": {NOZ_LIST},
    "extruder_type": {EXTRUDER_TYPE},
    "nozzle_volume_type": {VOL_TYPE},{DUAL_EXTRA}
    "printable_area": {json.dumps(P["area"])},
    "printable_height": "{P["height"]}",
    "bed_exclude_area": []
}}
"""

files = [
    ("[Content_Types].xml", content_types.encode()),
    ("_rels/.rels", rels.encode()),
    ("3D/3dmodel.model", model.encode()),
    ("Metadata/plate_1.gcode", gcode),
    ("Metadata/plate_1.gcode.md5", md5.encode()),
    ("Metadata/model_settings.config", model_settings.encode()),
    ("Metadata/_rels/model_settings.config.rels", model_rels.encode()),
    ("Metadata/slice_info.config", slice_info.encode()),
    ("Metadata/project_settings.config", project_settings.encode()),
    ("Metadata/plate_1.json", plate_json.encode()),
    ("Metadata/filament_sequence.json", filament_seq.encode()),
    ("Metadata/plate_1.png", png_plate),
    ("Metadata/plate_1_small.png", png_small),
    ("Metadata/plate_no_light_1.png", png_nolight),
    ("Metadata/top_1.png", png_top),
    ("Metadata/pick_1.png", png_pick),
]

with open(base + ".gcode", "wb") as fh:
    fh.write(gcode)
with zipfile.ZipFile(base + ".gcode.3mf", "w", zipfile.ZIP_DEFLATED) as z:
    for name, data in files:
        z.writestr(name, data)

print(f"wrote {base}.gcode and {base}.gcode.3mf: {a.cycles} cycles, ~{hms}")
