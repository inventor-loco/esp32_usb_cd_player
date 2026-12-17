"""Parametric 3D-printed stacked 2-tier enclosure for ESP32-S3-DevKitC N16R8 + Innomaker HiFi DAC HAT + 9.5mm Slim ODD.

Architecture (3 printable parts, 100% support-free FDM, fits any 220 x 220 mm print bed):
  - Lower tier (Z = 0..16 mm):  9.5 mm Slim SATA ODD + full-width 43 mm rear SATA connector & JMicron bridge bay
  - Upper tier (Z = 16..50 mm): Innomaker HiFi DAC HAT (jacks out left wall) + ESP32-S3-DevKitC (USB-C facing rear
                                into full-height open rear cable drop bay)
  - Top lid   (Z = 50..58 mm):  6x Cherry MX mechanical keyswitch cutouts (1.5 mm snap-in plate) + U-slot cap tabs

Generates:
  - cad/enclosure_lower.step & cad/enclosure_lower.stl  (bottom ODD + SATA bay shell, print right-side up)
  - cad/enclosure_upper.step & cad/enclosure_upper.stl  (stacked electronics deck shell, print right-side up)
  - cad/enclosure_lid.step   & cad/enclosure_lid.stl    (top lid with 6x Cherry MX sockets, print 180 deg upside-down)
  - cad/enclosure_assembly.step & cad/enclosure_assembly.FCStd (full multi-body reference assembly)

Run headless via FreeCAD:
  freecadcmd cad/build_enclosure.py
"""

import os
import math
import FreeCAD
import Part
import MeshPart
from FreeCAD import Vector

# ---------------------------------------------------------------------------
# Parametric Dimensions (all units in mm)
# ---------------------------------------------------------------------------
# Compact stacked outer envelope (156 x 176 x 58 mm — 40 mm shorter than flat layout)
OUTER_W = 156.0          # X: width
OUTER_D = 176.0          # Y: depth (3 wall + 127 ODD + 43 SATA/bridge bay + 3 wall)
LOWER_H = 16.0           # Z: lower shell height (ODD bay split plane)
UPPER_H = 34.0           # Z: upper electronics shell height (Z = 16..50 mm)
UPPER_Z0 = LOWER_H       # 16.0 mm
LID_Z0 = LOWER_H + UPPER_H  # 50.0 mm
LID_H = 8.0              # Z: top lid height (Z = 50..58 mm)
TOTAL_H = LID_Z0 + LID_H # 58.0 mm

CORNER_R = 5.0           # vertical corner fillet radius
WALL_T = 3.0             # outer perimeter wall thickness
LOWER_FLOOR_T = 2.4      # lower shell floor thickness
UPPER_FLOOR_T = 2.5      # upper electronics deck thickness (Z = 16.0..18.5 mm)
UPPER_DECK_Z = UPPER_Z0 + UPPER_FLOOR_T  # 18.5 mm
LID_TOP_T = 3.0          # top lid deck thickness (ceiling at Z = 55.0 mm)
FDM_CLEAR = 0.25         # mating clearance for lip, tabs, and alignment pins

# 6x M3 perimeter bosses (4 corners bolt Lower<->Upper from bottom + all 6 bolt Lid<->Upper from top)
BOSS_CORNERS = [
    (7.5, 7.5),
    (OUTER_W - 7.5, 7.5),
    (7.5, OUTER_D - 7.5),
    (OUTER_W - 7.5, OUTER_D - 7.5),
]
BOSS_MIDS = [
    (7.5, 130.0),
    (OUTER_W - 7.5, 130.0),
]
BOSS_ALL = BOSS_CORNERS + BOSS_MIDS

M3_BOSS_OD = 8.6
M3_INSERT_DIA = 4.6      # standard M3 heat-set insert hole (M3x5)
M3_INSERT_DEPTH = 7.0
M3_CLEAR_DIA = 3.4       # M3 through clearance hole
M3_CBORE_DIA = 6.2       # M3 SHCS counterbore diameter
M3_CBORE_DEPTH = 3.2     # flush SHCS head recess

# --- Lower Tier: Slimtype DA8AESH 9.5 mm Ultra-Slim SATA ODD (SFF-8551) ---
ODD_W = 128.0
ODD_D = 127.0
ODD_H = 9.5
ODD_CLEAR = 0.4
ODD_X0 = (OUTER_W - ODD_W) / 2.0      # 14.0 mm (X = 14..142)
ODD_Y0 = WALL_T                       # 3.0 mm  (Y = 3..130; leaves Y = 130..173 = 43 mm rear SATA bay!)
ODD_RAIL_H = 2.0
ODD_Z0 = LOWER_FLOOR_T + ODD_RAIL_H   # 4.4 mm  (ODD top = 13.9 mm -> 2.1 mm clearance to Upper deck!)

# Rear open drop-bay behind ODD (full height Z = 2.4..55 mm for Slimline SATA plug + JMicron bridge + cables)
REAR_BAY_X0 = 14.0
REAR_BAY_X1 = OUTER_W - 14.0          # 142.0 mm (128 mm wide)
REAR_BAY_Y0 = ODD_Y0 + ODD_D + 0.5    # 130.5 mm
REAR_BAY_Y1 = OUTER_D - WALL_T - 4.0  # 169.0 mm (38.5 mm open floor drop; 43 mm full lower chamber)

# --- Upper Tier (Left): Innomaker HiFi DAC HAT (56 x 65 mm, jacks out LEFT wall X=0) ---
HAT_W = 56.0             # X
HAT_D = 65.0             # Y
HAT_T = 1.6              # PCB thickness
HAT_X0 = 4.0             # 1 mm inside left inner wall (X=3) so 3.5mm & RCA jacks exit left wall cleanly
HAT_Y0 = 58.0            # Y = [58..123]: 100% over solid Upper deck, clear of front MX keys & mid-left boss (130)
HAT_STANDOFF_H = 11.0    # clears 8.5 mm underside 40-pin female socket with 2.5 mm margin
HAT_Z0 = UPPER_DECK_Z + HAT_STANDOFF_H  # 29.5 mm (PCB top = 31.1 mm, RCA top = 44.6 mm)
HAT_HOLE_INSET = 3.5     # 49 x 58 mm M2.5 mounting pattern
M25_BOSS_OD = 6.2
M25_INSERT_DIA = 3.6     # M2.5 brass heat-set insert

# Left-wall jack U-slots (open at Z=LID_Z0 on Upper shell; framed cleanly by Lid cap tabs)
JACK35_Y0, JACK35_Y1 = HAT_Y0 + 40.5, HAT_Y0 + 54.5   # Y = 98.5..112.5 (14 mm wide)
JACK35_Z0, JACK35_Z1 = 30.5, 43.5                      # final closed window height 13.0 mm
RCA_Y0, RCA_Y1 = HAT_Y0 + 6.5, HAT_Y0 + 36.5           # Y = 64.5..94.5 (30 mm wide)
RCA_Z0, RCA_Z1 = 30.5, 46.2                            # final closed window height 15.7 mm

# --- Upper Tier (Right): ESP32-S3-DevKitC-1 N16R8 (28 x 69 mm, USB-C ports facing REAR into open bay) ---
ESP_W = 28.0             # X (width across pin headers)
ESP_D = 69.0             # Y (length along Y; USB-C ports at rear edge Y = ESP_Y0 + ESP_D = 125 mm)
ESP_T = 1.6
ESP_X0 = 104.0           # X = [104..132]: 44 mm straight hop for 8x Dupont jumpers from HAT 40-pin header!
ESP_Y0 = 56.0            # Y = [56..125]: leaves 48 mm straight plug/bend space to rear wall (Y=173)!
ESP_STANDOFF_H = 5.5     # center pin-free saddle clears underside pins
ESP_Z0 = UPPER_DECK_Z + ESP_STANDOFF_H  # 24.0 mm (PCB top = 25.6 mm)

# Rear-wall USB-C power/UART cable pass-through U-slot (aligned behind ESP32)
PWR_X0, PWR_X1 = 110.5, 125.5   # 15 mm wide
PWR_Z0, PWR_Z1 = 24.0, 36.0     # final closed window 12 mm tall (capped from above by Lid tab)

# --- Top Lid: 6x Cherry MX Mechanical Keyswitches (Prev | Play/Pause | Stop | Next | Vol- | Vol+) ---
MX_COUNT = 6
MX_PITCH = 19.05         # standard 1U keyboard spacing
MX_CUTOUT = 14.0         # exact Cherry MX plate cutout
MX_PLATE_T = 1.5         # exact Cherry MX snap-in clip thickness
MX_Y_CENTER = 25.0       # front deck row over open front cavity (zero electronics underneath!)
MX_X_START = (OUTER_W - (MX_COUNT - 1) * MX_PITCH) / 2.0


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
def make_rounded_rect_prism(x0, y0, w, d, z0, h, r):
    """Create a vertical prism with filleted vertical corners of radius r."""
    r = min(r, w * 0.45, d * 0.45)
    p1 = Vector(x0 + r, y0, z0)
    p2 = Vector(x0 + w - r, y0, z0)
    p3 = Vector(x0 + w, y0 + r, z0)
    p4 = Vector(x0 + w, y0 + d - r, z0)
    p5 = Vector(x0 + w - r, y0 + d, z0)
    p6 = Vector(x0 + r, y0 + d, z0)
    p7 = Vector(x0, y0 + d - r, z0)
    p8 = Vector(x0, y0 + r, z0)

    s2 = r * (1.0 - math.sqrt(0.5))
    c_br = Vector(x0 + w - s2, y0 + s2, z0)
    c_tr = Vector(x0 + w - s2, y0 + d - s2, z0)
    c_tl = Vector(x0 + s2, y0 + d - s2, z0)
    c_bl = Vector(x0 + s2, y0 + s2, z0)

    edges = [
        Part.LineSegment(p1, p2).toShape(),
        Part.Arc(p2, c_br, p3).toShape(),
        Part.LineSegment(p3, p4).toShape(),
        Part.Arc(p4, c_tr, p5).toShape(),
        Part.LineSegment(p5, p6).toShape(),
        Part.Arc(p6, c_tl, p7).toShape(),
        Part.LineSegment(p7, p8).toShape(),
        Part.Arc(p8, c_bl, p1).toShape(),
    ]
    wire = Part.Wire(edges)
    face = Part.Face(wire)
    return face.extrude(Vector(0, 0, h))


def make_slot_prism_z(cx, cy, length_x, width_y, z0, h):
    """Create a vertical stadium/pill-shaped prism centered at (cx, cy)."""
    return make_rounded_rect_prism(cx - length_x / 2.0, cy - width_y / 2.0, length_x, width_y, z0, h, min(length_x, width_y) / 2.0 - 0.01)


def make_box(x, y, z, dx, dy, dz):
    return Part.makeBox(dx, dy, dz, Vector(x, y, z))


def make_cyl(cx, cy, z0, r, h):
    return Part.makeCylinder(r, h, Vector(cx, cy, z0), Vector(0, 0, 1))


# ---------------------------------------------------------------------------
# 1. Printable Lower Shell (Z = 0..16 mm, prints right-side up, ZERO supports)
# ---------------------------------------------------------------------------
def build_lower():
    outer = make_rounded_rect_prism(0, 0, OUTER_W, OUTER_D, 0, LOWER_H, CORNER_R)
    inner = make_rounded_rect_prism(
        WALL_T, WALL_T,
        OUTER_W - 2 * WALL_T, OUTER_D - 2 * WALL_T,
        LOWER_FLOOR_T, LOWER_H - LOWER_FLOOR_T + 2.0,
        max(1.5, CORNER_R - WALL_T),
    )
    lower = outer.cut(inner)

    adds = []
    # 6x perimeter M3 bosses rising to LOWER_H (16.0 mm) + wall tie ribs
    for bx, by in BOSS_ALL:
        adds.append(make_cyl(bx, by, LOWER_FLOOR_T, M3_BOSS_OD / 2.0, LOWER_H - LOWER_FLOOR_T))
        if bx < OUTER_W / 2.0:
            adds.append(make_box(WALL_T - 0.5, by - 2.0, LOWER_FLOOR_T, bx - WALL_T + 0.5, 4.0, LOWER_H - LOWER_FLOOR_T))
        else:
            adds.append(make_box(bx, by - 2.0, LOWER_FLOOR_T, (OUTER_W - WALL_T) - bx + 0.5, 4.0, LOWER_H - LOWER_FLOOR_T))
        if by < 30.0:
            adds.append(make_box(bx - 2.0, WALL_T - 0.5, LOWER_FLOOR_T, 4.0, by - WALL_T + 0.5, LOWER_H - LOWER_FLOOR_T))
        elif by > OUTER_D - 30.0:
            adds.append(make_box(bx - 2.0, by, LOWER_FLOOR_T, 4.0, (OUTER_D - WALL_T) - by + 0.5, LOWER_H - LOWER_FLOOR_T))

    # 2x mid-side upward alignment pins (Ø4.0 x 1.8 mm) on BOSS_MIDS to register Upper shell flush
    for bx, by in BOSS_MIDS:
        adds.append(make_cyl(bx, by, LOWER_H - 0.2, 2.0, 2.0))

    # Slimtype 9.5 mm ODD cradle: 3 support rails + left/right guide walls + rear stop tabs
    adds.append(make_box(ODD_X0 + 3.0, ODD_Y0 + 2.0, LOWER_FLOOR_T, 5.0, ODD_D - 4.0, ODD_RAIL_H))
    adds.append(make_box(ODD_X0 + ODD_W - 8.0, ODD_Y0 + 2.0, LOWER_FLOOR_T, 5.0, ODD_D - 4.0, ODD_RAIL_H))
    adds.append(make_box(OUTER_W / 2.0 - 2.5, ODD_Y0 + 10.0, LOWER_FLOOR_T, 5.0, ODD_D - 20.0, ODD_RAIL_H))

    # Side cradle walls flanking ODD (X = 11.4..13.6 and 142.4..144.6 -> clear of corner bosses & ODD!)
    odd_wall_h = ODD_RAIL_H + ODD_H + 1.0  # up to Z = 14.9 mm (1.1 mm below split plane)
    adds.append(make_box(ODD_X0 - ODD_CLEAR - 2.0, ODD_Y0 + 11.0, LOWER_FLOOR_T, 2.0, ODD_D - 15.0, odd_wall_h))
    adds.append(make_box(ODD_X0 + ODD_W + ODD_CLEAR, ODD_Y0 + 11.0, LOWER_FLOOR_T, 2.0, ODD_D - 15.0, odd_wall_h))

    # Rear stop tabs behind ODD (left half + far right edge ONLY — Slimline SATA port X=[72..134] stays 100% open!)
    adds.append(make_box(ODD_X0 + 2.0, ODD_Y0 + ODD_D + ODD_CLEAR, LOWER_FLOOR_T, 34.0, 2.2, odd_wall_h))
    adds.append(make_box(ODD_X0 + ODD_W - 6.0, ODD_Y0 + ODD_D + ODD_CLEAR, LOWER_FLOOR_T, 6.0, 2.2, odd_wall_h))

    # Rear SATA-to-USB bridge bay retaining posts & zip-tie anchors (Y = 135..170, left side for JMicron bridge)
    # JMicron bridge dummy sits at X = [20..70], Y = [146..166], Z = [2.4..12.4]
    adds.append(make_box(17.0, 143.0, LOWER_FLOOR_T, 2.4, 24.0, 10.0))   # left bridge bumper
    adds.append(make_box(71.5, 143.0, LOWER_FLOOR_T, 2.4, 24.0, 10.0))   # divider between bridge & SATA plug zone
    adds.append(make_cyl(32.0, 141.0, LOWER_FLOOR_T, 2.4, 11.0))         # front-left zip-tie post
    adds.append(make_cyl(58.0, 141.0, LOWER_FLOOR_T, 2.4, 11.0))         # front-right zip-tie post
    adds.append(make_cyl(134.0, 165.0, LOWER_FLOOR_T, 2.6, 11.0))        # rear-right cable strain-relief post

    for a in adds:
        lower = lower.fuse(a)

    cuts = []
    # 1. Front Slimtype 9.5 mm ODD tray U-cutout (open at top Z=LOWER_H -> ZERO overhangs/bridging!)
    cuts.append(make_box(ODD_X0 - 0.8, -1.0, ODD_Z0 - 0.4, ODD_W + 1.6, WALL_T + 2.0, LOWER_H - (ODD_Z0 - 0.4) + 1.0))

    # 2. ODD side M2 screw access notches in inner cradle walls (Y = 27 and 107 from front)
    for my in (ODD_Y0 + 24.0, ODD_Y0 + 104.0):
        cuts.append(make_box(ODD_X0 - 3.5, my - 2.0, ODD_Z0 + 3.5, 5.5, 4.0, 2.5))
        cuts.append(make_box(ODD_X0 + ODD_W - 2.0, my - 2.0, ODD_Z0 + 3.5, 5.5, 4.0, 2.5))

    # 3. 4x corner M3 through-holes + bottom counterbores (bolts Lower -> Upper from underside!)
    for bx, by in BOSS_CORNERS:
        cuts.append(make_cyl(bx, by, -1.0, M3_CLEAR_DIA / 2.0, LOWER_H + 2.0))
        cuts.append(make_cyl(bx, by, -0.5, M3_CBORE_DIA / 2.0, M3_CBORE_DEPTH + 0.5))

    # 4. 4x Ø12.5 mm rubber-foot recesses (shifted clear of the 4 corner screw heads!)
    for fx, fy in [(22.0, 14.0), (OUTER_W - 22.0, 14.0), (22.0, OUTER_D - 14.0), (OUTER_W - 22.0, OUTER_D - 14.0)]:
        cuts.append(make_cyl(fx, fy, -0.2, 6.25, 1.0))

    # 5. Bottom intake vent slots under ODD & rear SATA/bridge bay
    for vx in range(28, 130, 12):
        cuts.append(make_slot_prism_z(vx, 154.0, 3.4, 16.0, -0.5, LOWER_FLOOR_T + 1.0))

    for c in cuts:
        lower = lower.cut(c)

    return lower.removeSplitter()


# ---------------------------------------------------------------------------
# 2. Printable Upper Shell (Z = 16..50 mm, prints flat on Z=16, ZERO supports)
# ---------------------------------------------------------------------------
def build_upper():
    # Outer shell with floor at Z = 16.0..18.5 mm
    outer = make_rounded_rect_prism(0, 0, OUTER_W, OUTER_D, UPPER_Z0, UPPER_H, CORNER_R)
    inner = make_rounded_rect_prism(
        WALL_T, WALL_T,
        OUTER_W - 2 * WALL_T, OUTER_D - 2 * WALL_T,
        UPPER_DECK_Z, UPPER_H - UPPER_FLOOR_T + 2.0,
        max(1.5, CORNER_R - WALL_T),
    )
    upper = outer.cut(inner)

    adds = []
    # 6x M3 perimeter bosses rising full height from UPPER_DECK_Z to LID_Z0 (50.0 mm)
    # Stop wall-tie ribs 3.5 mm below LID_Z0 so Lid alignment lip clears them cleanly!
    rib_h = (LID_Z0 - 3.5) - UPPER_DECK_Z
    for bx, by in BOSS_ALL:
        adds.append(make_cyl(bx, by, UPPER_Z0, M3_BOSS_OD / 2.0, UPPER_H))
        if bx < OUTER_W / 2.0:
            adds.append(make_box(WALL_T - 0.5, by - 2.0, UPPER_DECK_Z, bx - WALL_T + 0.5, 4.0, rib_h))
        else:
            adds.append(make_box(bx, by - 2.0, UPPER_DECK_Z, (OUTER_W - WALL_T) - bx + 0.5, 4.0, rib_h))
        if by < 30.0:
            adds.append(make_box(bx - 2.0, WALL_T - 0.5, UPPER_DECK_Z, 4.0, by - WALL_T + 0.5, rib_h))
        elif by > OUTER_D - 30.0:
            adds.append(make_box(bx - 2.0, by, UPPER_DECK_Z, 4.0, (OUTER_D - WALL_T) - by + 0.5, rib_h))

    # Innomaker DAC HAT: 4x M2.5 standoffs (49 x 58 mm pattern, 10.0 mm tall above UPPER_DECK_Z)
    hat_holes = [
        (HAT_X0 + HAT_HOLE_INSET, HAT_Y0 + HAT_HOLE_INSET),
        (HAT_X0 + HAT_W - HAT_HOLE_INSET, HAT_Y0 + HAT_HOLE_INSET),
        (HAT_X0 + HAT_HOLE_INSET, HAT_Y0 + HAT_D - HAT_HOLE_INSET),
        (HAT_X0 + HAT_W - HAT_HOLE_INSET, HAT_Y0 + HAT_D - HAT_HOLE_INSET),
    ]
    for hx, hy in hat_holes:
        adds.append(make_cyl(hx, hy, UPPER_DECK_Z, M25_BOSS_OD / 2.0, HAT_STANDOFF_H))
        adds.append(make_cyl(hx, hy, UPPER_DECK_Z, M25_BOSS_OD / 2.0 + 1.0, 1.5))

    # ESP32-S3-DevKitC cradle (length along Y, USB-C facing REAR into open drop bay!)
    # Center pin-free saddle (between the two 22-pin header rows along X!)
    esp_c = 0.4
    adds.append(make_box(ESP_X0 + 6.0, ESP_Y0 + 4.0, UPPER_DECK_Z, ESP_W - 12.0, ESP_D - 8.0, ESP_STANDOFF_H))
    # Perimeter locating walls: Left, Right, and Front (REAR edge at Y = ESP_Y0 + ESP_D stays 100% open for USB-C!)
    lip_h = ESP_STANDOFF_H + ESP_T + 2.5
    adds.append(make_box(ESP_X0 - esp_c - 2.2, ESP_Y0 + 6.0, UPPER_DECK_Z, 2.2, ESP_D - 12.0, lip_h))
    adds.append(make_box(ESP_X0 + ESP_W + esp_c, ESP_Y0 + 6.0, UPPER_DECK_Z, 2.2, ESP_D - 12.0, lip_h))
    adds.append(make_box(ESP_X0 + 4.0, ESP_Y0 - esp_c - 2.2, UPPER_DECK_Z, ESP_W - 8.0, 2.2, lip_h))

    # Internal jumper-wire guide comb / tie posts between HAT (X=60) and ESP32 (X=104)
    adds.append(make_cyl(82.0, 74.0, UPPER_DECK_Z, 2.4, 12.0))
    adds.append(make_cyl(82.0, 108.0, UPPER_DECK_Z, 2.4, 12.0))

    # Reinforcing rib along front edge of rear open drop-bay (Y = 128..130.5; 3.0 mm tall so thick USB-C plug shells clear!)
    adds.append(make_box(REAR_BAY_X0, REAR_BAY_Y0 - 2.5, UPPER_DECK_Z, REAR_BAY_X1 - REAR_BAY_X0, 2.5, 3.0))

    for a in adds:
        upper = upper.fuse(a)

    cuts = []
    # 1. FULL-HEIGHT REAR CABLE & SATA CONNECTOR DROP BAY CUTOUT through Upper deck floor!
    # Unifies the 43 mm rear space behind the ODD all the way up into the Upper shell (Z = 2.4..55 mm)!
    cuts.append(make_rounded_rect_prism(
        REAR_BAY_X0, REAR_BAY_Y0,
        REAR_BAY_X1 - REAR_BAY_X0, REAR_BAY_Y1 - REAR_BAY_Y0,
        UPPER_Z0 - 1.0, UPPER_FLOOR_T + 2.0, 4.0,
    ))

    # 2. Left wall (X = 0..WALL_T): Open-top U-slots for 3.5 mm jack & Dual RCA (ZERO overhangs, straight drop-in!)
    cuts.append(make_box(-1.0, JACK35_Y0, JACK35_Z0, WALL_T + 2.5, JACK35_Y1 - JACK35_Y0, LID_Z0 - JACK35_Z0 + 1.0))
    cuts.append(make_box(-1.0, RCA_Y0, RCA_Z0, WALL_T + 2.5, RCA_Y1 - RCA_Y0, LID_Z0 - RCA_Z0 + 1.0))

    # 3. Rear wall (Y = OUTER_D - WALL_T..OUTER_D): Open-top U-slot for USB-C Power/UART cable (ZERO overhangs!)
    cuts.append(make_box(PWR_X0, OUTER_D - WALL_T - 1.0, PWR_Z0, PWR_X1 - PWR_X0, WALL_T + 2.5, LID_Z0 - PWR_Z0 + 1.0))

    # 4. Rear wall comb-style exhaust vent slots (open at top Z=LID_Z0 -> ZERO overhangs, capped by Lid!)
    for vx in range(22, 102, 8):
        cuts.append(make_box(vx, OUTER_D - WALL_T - 1.0, 32.0, 3.2, WALL_T + 2.5, LID_Z0 - 32.0 + 1.0))

    # 5. Upper deck ventilation slots over front ODD bay (under open MX keyswitch zone)
    for vx in range(24, 134, 14):
        cuts.append(make_slot_prism_z(vx, 34.0, 4.0, 18.0, UPPER_Z0 - 0.5, UPPER_FLOOR_T + 1.0))

    # 6. 6x TOP M3 heat-set insert bores (Lid -> Upper)
    for bx, by in BOSS_ALL:
        cuts.append(make_cyl(bx, by, LID_Z0 - M3_INSERT_DEPTH, M3_INSERT_DIA / 2.0, M3_INSERT_DEPTH + 1.0))

    # 7. 4x BOTTOM M3 heat-set insert bores (Lower -> Upper from underside!)
    for bx, by in BOSS_CORNERS:
        cuts.append(make_cyl(bx, by, UPPER_Z0 - 0.5, M3_INSERT_DIA / 2.0, M3_INSERT_DEPTH + 0.5))

    # 8. 2x BOTTOM mid-side alignment pin sockets (Ø4.5 x 2.4 mm blind pockets on BOSS_MIDS)
    for bx, by in BOSS_MIDS:
        cuts.append(make_cyl(bx, by, UPPER_Z0 - 0.2, 2.25, 2.6))

    # 9. 4x M2.5 heat-set insert bores in DAC HAT standoffs
    for hx, hy in hat_holes:
        cuts.append(make_cyl(hx, hy, HAT_Z0 - 6.0, M25_INSERT_DIA / 2.0, 7.0))

    for c in cuts:
        upper = upper.cut(c)

    return upper.removeSplitter()


# ---------------------------------------------------------------------------
# 3. Printable Top Lid (Z = 50..58 mm, prints 180 deg upside-down, ZERO supports)
# ---------------------------------------------------------------------------
def build_lid():
    outer = make_rounded_rect_prism(0, 0, OUTER_W, OUTER_D, LID_Z0, LID_H, CORNER_R)
    inner = make_rounded_rect_prism(
        WALL_T, WALL_T,
        OUTER_W - 2 * WALL_T, OUTER_D - 2 * WALL_T,
        LID_Z0 - 1.0, (LID_H - LID_TOP_T) + 1.0,
        max(1.5, CORNER_R - WALL_T),
    )
    lid = outer.cut(inner)

    adds = []
    # Perimeter alignment lip fused solidly into lid ceiling (Z = LID_Z0 - 2.5 up to TOTAL_H - LID_TOP_T + 1.0)
    lip_x = WALL_T + FDM_CLEAR
    lip_w = OUTER_W - 2 * lip_x
    lip_d = OUTER_D - 2 * lip_x
    lip_z0 = LID_Z0 - 2.5
    lip_h = (TOTAL_H - LID_TOP_T + 1.0) - lip_z0  # 8.5 mm
    lip_outer = make_rounded_rect_prism(lip_x, lip_x, lip_w, lip_d, lip_z0, lip_h, max(1.2, CORNER_R - lip_x))
    lip_inner = make_rounded_rect_prism(lip_x + 1.8, lip_x + 1.8, lip_w - 3.6, lip_d - 3.6, lip_z0 - 0.5, lip_h + 1.0, max(0.8, CORNER_R - lip_x - 1.8))
    lip = lip_outer.cut(lip_inner)

    # Trim alignment lip cleanly around the 6 M3 bosses + clear the left/rear U-slot cap zones
    for bx, by in BOSS_ALL:
        lip = lip.cut(make_cyl(bx, by, lip_z0 - 1.0, M3_BOSS_OD / 2.0 + 0.8, lip_h + 2.0))
    # Clear lip behind the left jack cap tabs and rear power cap tab so there's zero interference
    lip = lip.cut(make_box(0.0, RCA_Y0 - 1.0, lip_z0 - 1.0, WALL_T + 3.0, (JACK35_Y1 - RCA_Y0) + 2.0, lip_h + 2.0))
    lip = lip.cut(make_box(PWR_X0 - 1.0, OUTER_D - WALL_T - 3.0, lip_z0 - 1.0, (PWR_X1 - PWR_X0) + 2.0, WALL_T + 4.0, lip_h + 2.0))
    adds.append(lip)

    # Downward U-slot cap tabs in the outer wall plane (point STRAIGHT UP when printed upside-down -> ZERO supports!)
    # 1. Left wall 3.5 mm jack top frame tab (closes U-slot down to Z = JACK35_Z1 = 42.5 mm)
    adds.append(make_box(0.0, JACK35_Y0 + FDM_CLEAR, JACK35_Z1, WALL_T, (JACK35_Y1 - JACK35_Y0) - 2 * FDM_CLEAR, (LID_Z0 - JACK35_Z1) + 1.0))
    # 2. Left wall Dual RCA top frame tab (closes U-slot down to Z = RCA_Z1 = 45.2 mm)
    adds.append(make_box(0.0, RCA_Y0 + FDM_CLEAR, RCA_Z1, WALL_T, (RCA_Y1 - RCA_Y0) - 2 * FDM_CLEAR, (LID_Z0 - RCA_Z1) + 1.0))
    # 3. Rear wall USB-C Power/UART top frame tab (closes U-slot down to Z = PWR_Z1 = 36.0 mm)
    adds.append(make_box(PWR_X0 + FDM_CLEAR, OUTER_D - WALL_T, PWR_Z1, (PWR_X1 - PWR_X0) - 2 * FDM_CLEAR, WALL_T, (LID_Z0 - PWR_Z1) + 1.0))

    # 6x M3 boss seats inside lid
    for bx, by in BOSS_ALL:
        adds.append(make_cyl(bx, by, LID_Z0, M3_BOSS_OD / 2.0, LID_H - 0.5))

    for a in adds:
        lid = lid.fuse(a)

    cuts = []
    # 1. 6x Cherry MX mechanical keyswitch cutouts (14.0 x 14.0 mm) + underside clip pockets (1.5 mm plate!)
    for i in range(MX_COUNT):
        mx_x = MX_X_START + i * MX_PITCH
        cuts.append(make_box(mx_x - MX_CUTOUT / 2.0, MX_Y_CENTER - MX_CUTOUT / 2.0, TOTAL_H - LID_TOP_T - 1.0,
                             MX_CUTOUT, MX_CUTOUT, LID_TOP_T + 2.0))
        pocket_h = LID_TOP_T - MX_PLATE_T  # 1.5 mm
        cuts.append(make_box(mx_x - 8.1, MX_Y_CENTER - 8.1, TOTAL_H - LID_TOP_T - 0.5,
                             16.2, 16.2, pocket_h + 0.5))

    # 2. Top cooling / LED glow vent slots over HAT + ESP32 + rear bay (Y = [78..146])
    for vx in range(20, 140, 10):
        cuts.append(make_slot_prism_z(vx, 112.0, 3.2, 54.0, TOTAL_H - LID_TOP_T - 1.0, LID_TOP_T + 2.0))

    # 3. 6x M3 clearance holes + flush top counterbores
    for bx, by in BOSS_ALL:
        cuts.append(make_cyl(bx, by, LID_Z0 - 1.0, M3_CLEAR_DIA / 2.0, LID_H + 2.0))
        cuts.append(make_cyl(bx, by, TOTAL_H - M3_CBORE_DEPTH, M3_CBORE_DIA / 2.0, M3_CBORE_DEPTH + 1.0))

    for c in cuts:
        lid = lid.cut(c)

    return lid.removeSplitter()


# ---------------------------------------------------------------------------
# 4. Reference Internal Hardware Dummies (for exact clearance & interference audit)
# ---------------------------------------------------------------------------
def build_odd_dummy():
    return make_box(ODD_X0, ODD_Y0, ODD_Z0, ODD_W, ODD_D, ODD_H)


def build_sata_plug_dummy():
    # Slimline SATA 13-pin connector plugged into the rear-right of the ODD (Y = 130..149 mm)
    # Plus cable bend envelope behind it
    plug = make_box(ODD_X0 + 78.0, ODD_Y0 + ODD_D + 0.2, ODD_Z0 + 0.5, 32.0, 18.0, 8.5)
    boot = make_box(ODD_X0 + 84.0, ODD_Y0 + ODD_D + 18.2, ODD_Z0 + 1.5, 20.0, 10.0, 6.5)
    return plug.fuse(boot)


def build_sata_bridge_dummy():
    # Compact JMicron USB-SATA bridge tucked in the rear-left pocket behind the ODD
    return make_box(20.0, 146.0, LOWER_FLOOR_T + 0.1, 50.0, 20.0, 10.0)


def build_dac_hat_dummy():
    pcb = make_rounded_rect_prism(HAT_X0, HAT_Y0, HAT_W, HAT_D, HAT_Z0, HAT_T, 3.0)
    # 40-pin underside female header (along right edge X = HAT_X0 + HAT_W - 6.0)
    hdr_bot = make_box(HAT_X0 + HAT_W - 6.0, HAT_Y0 + 7.0, HAT_Z0 - 8.5, 5.0, 51.0, 8.5)
    # 3.5 mm stereo jack (Y = HAT_Y0 + 42..53 -> centered in JACK35_Y0..Y1)
    jack35 = make_box(HAT_X0 - 2.5, HAT_Y0 + 42.0, HAT_Z0 + HAT_T, 14.5, 11.0, 10.5)
    # White & Red RCA jacks (Y = HAT_Y0 + 14.5 & HAT_Y0 + 28.5 -> centered in RCA_Y0..Y1)
    rca_w = make_cyl(HAT_X0, HAT_Y0 + 28.5, HAT_Z0 + HAT_T + 6.5, 5.0, 10.0)
    rca_w.rotate(Vector(HAT_X0, HAT_Y0 + 28.5, HAT_Z0 + HAT_T + 6.5), Vector(0, 1, 0), -90)
    rca_r = make_cyl(HAT_X0, HAT_Y0 + 14.5, HAT_Z0 + HAT_T + 6.5, 5.0, 10.0)
    rca_r.rotate(Vector(HAT_X0, HAT_Y0 + 14.5, HAT_Z0 + HAT_T + 6.5), Vector(0, 1, 0), -90)
    rca_blk = make_box(HAT_X0, HAT_Y0 + 8.5, HAT_Z0 + HAT_T, 14.0, 26.0, 13.5)
    # 4x red WIMA film caps
    caps = make_box(HAT_X0 + 18.0, HAT_Y0 + 18.0, HAT_Z0 + HAT_T, 14.0, 32.0, 11.5)
    return pcb.fuse(hdr_bot).fuse(jack35).fuse(rca_blk).fuse(rca_w).fuse(rca_r).fuse(caps)


def build_esp32_dummy():
    pcb = make_box(ESP_X0, ESP_Y0, ESP_Z0, ESP_W, ESP_D, ESP_T)
    # RF module shield at FRONT end (Y = ESP_Y0 + 2..20)
    rf = make_box(ESP_X0 + 5.0, ESP_Y0 + 2.0, ESP_Z0 + ESP_T, 18.0, 18.0, 3.2)
    # Two USB-C receptacles at REAR edge (Y = ESP_Y0 + ESP_D = 125 mm, facing rear drop bay!)
    usb1 = make_box(ESP_X0 + 4.0, ESP_Y0 + ESP_D - 6.0, ESP_Z0 + ESP_T, 9.0, 7.5, 3.2)
    usb2 = make_box(ESP_X0 + 15.0, ESP_Y0 + ESP_D - 6.0, ESP_Z0 + ESP_T, 9.0, 7.5, 3.2)
    # Underside pin headers (straddling the center pin-free saddle!)
    pin1 = make_box(ESP_X0 + 1.5, ESP_Y0 + 6.0, ESP_Z0 - 4.5, 2.5, 56.0, 4.5)
    pin2 = make_box(ESP_X0 + ESP_W - 4.0, ESP_Y0 + 6.0, ESP_Z0 - 4.5, 2.5, 56.0, 4.5)
    return pcb.fuse(rf).fuse(usb1).fuse(usb2).fuse(pin1).fuse(pin2)


def build_mx_switches_dummy():
    shapes = []
    for i in range(MX_COUNT):
        mx_x = MX_X_START + i * MX_PITCH
        lower = make_box(mx_x - 6.8, MX_Y_CENTER - 6.8, TOTAL_H - 8.3, 13.6, 13.6, 8.3)
        upper = make_box(mx_x - 6.8, MX_Y_CENTER - 6.8, TOTAL_H, 13.6, 13.6, 5.0)
        cap = make_rounded_rect_prism(mx_x - 8.8, MX_Y_CENTER - 8.8, 17.6, 17.6, TOTAL_H + 5.0, 7.0, 1.5)
        shapes.append(lower.fuse(upper).fuse(cap))
    out = shapes[0]
    for s in shapes[1:]:
        out = out.fuse(s)
    return out


# ---------------------------------------------------------------------------
# Build, Verify, and Export
# ---------------------------------------------------------------------------
repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) if "__file__" in globals() else os.getcwd()
out_dir = os.path.join(repo_root, "cad")
os.makedirs(out_dir, exist_ok=True)

lower_shape = build_lower()
upper_shape = build_upper()
lid_shape = build_lid()
odd_shape = build_odd_dummy()
sata_plug_shape = build_sata_plug_dummy()
bridge_shape = build_sata_bridge_dummy()
hat_shape = build_dac_hat_dummy()
esp_shape = build_esp32_dummy()
mx_shape = build_mx_switches_dummy()

# Export individual print-ready STEP and high-res STL files
printable = [
    ("enclosure_lower", lower_shape),
    ("enclosure_upper", upper_shape),
    ("enclosure_lid", lid_shape),
]
for stem, shp in printable:
    shp.exportStep(os.path.join(out_dir, f"{stem}.step"))
    MeshPart.meshFromShape(Shape=shp, LinearDeflection=0.08, AngularDeflection=0.25, Relative=False).write(
        os.path.join(out_dir, f"{stem}.stl")
    )

# Add all parts to the active FreeCAD document for the full assembly export
doc_local = doc if "doc" in globals() else FreeCAD.newDocument("cd_player_enclosure_stacked")

parts = [
    ("Enclosure_Lower", lower_shape),
    ("Enclosure_Upper", upper_shape),
    ("Enclosure_Lid", lid_shape),
    ("Slimtype_9_5mm_ODD", odd_shape),
    ("Slimline_SATA_Plug", sata_plug_shape),
    ("JMicron_SATA_Bridge", bridge_shape),
    ("Innomaker_DAC_HAT", hat_shape),
    ("ESP32_S3_DevKitC", esp_shape),
    ("MX_Keyswitches", mx_shape),
]
for name, shp in parts:
    obj = doc_local.addObject("Part::Feature", name)
    obj.Shape = shp

doc_local.recompute()

# Per-part B-Rep audit, pairwise interference audit, key clearances, and STL manifold audit
import Mesh
audit_lines = ["=== PER-PART OPEN-CASCADE B-REP AUDIT (STACKED 2-TIER) ==="]
for name, shp in parts:
    bb = shp.BoundBox
    audit_lines.append(
        f"{name:22s}: solids={len(shp.Solids)} valid={shp.isValid()} closed={shp.isClosed()} "
        f"vol={shp.Volume/1000.0:7.2f} cm3 bbox=({bb.XMin:.1f}..{bb.XMax:.1f}, {bb.YMin:.1f}..{bb.YMax:.1f}, {bb.ZMin:.1f}..{bb.ZMax:.1f})"
    )

audit_lines.append("\n=== PAIRWISE B-REP INTERFERENCE AUDIT (common.Volume > 0.01 mm3) ===")
overlaps = []
for i in range(len(parts)):
    for j in range(i + 1, len(parts)):
        n1, s1 = parts[i]
        n2, s2 = parts[j]
        common = s1.common(s2)
        if common.Volume > 0.01:
            overlaps.append((n1, n2, common.Volume))
            audit_lines.append(f"  OVERLAP: {n1} <-> {n2}: {common.Volume:.3f} mm3")
if not overlaps:
    audit_lines.append("  ZERO INTERFERENCES (all 36 pairs < 0.01 mm3)!")

audit_lines.append("\n=== KEY CLEARANCES (mm) ===")
pmap = dict(parts)
for a_name, b_name in [
    ("Slimtype_9_5mm_ODD", "Enclosure_Upper"),
    ("Slimline_SATA_Plug", "JMicron_SATA_Bridge"),
    ("Slimline_SATA_Plug", "Enclosure_Lower"),
    ("Slimline_SATA_Plug", "Enclosure_Upper"),
    ("Innomaker_DAC_HAT", "ESP32_S3_DevKitC"),
    ("Innomaker_DAC_HAT", "Enclosure_Lid"),
    ("ESP32_S3_DevKitC", "Enclosure_Lid"),
    ("MX_Keyswitches", "Innomaker_DAC_HAT"),
    ("MX_Keyswitches", "ESP32_S3_DevKitC"),
    ("MX_Keyswitches", "Enclosure_Upper"),
]:
    d = pmap[a_name].distToShape(pmap[b_name])[0]
    audit_lines.append(f"  dist({a_name}, {b_name}) = {d:.2f} mm")

audit_lines.append("\n=== PRINTABLE STL MANIFOLD AUDIT ===")
for stem, _ in printable:
    fn = f"{stem}.stl"
    m = Mesh.Mesh(os.path.join(out_dir, fn))
    audit_lines.append(
        f"  {fn:20s}: facets={m.CountFacets} solid={m.isSolid()} non_manifold={m.hasNonManifolds()} "
        f"self_int={m.hasSelfIntersections()} vol={m.Volume/1000.0:.2f} cm3"
    )

scratch_dir = r"C:\Users\Y6082772\.gemini\antigravity\brain\9ea3201d-cd68-4518-8873-a222f088cbb3\scratch\cad_render_stacked"
os.makedirs(scratch_dir, exist_ok=True)
for name, shp in parts:
    MeshPart.meshFromShape(Shape=shp, LinearDeflection=0.1, AngularDeflection=0.3, Relative=False).write(
        os.path.join(scratch_dir, f"{name}.stl")
    )
with open(os.path.join(scratch_dir, "audit_report.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(audit_lines) + "\n")

for stem, shp in printable:
    assert len(shp.Solids) == 1 and shp.isValid(), f"{stem} invalid: solids={len(shp.Solids)}"
assert not overlaps, f"Interferences found: {overlaps}"

result = Part.makeCompound([s for _, s in parts])
