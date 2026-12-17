# Stacked 2-Tier 3D-Printed Desktop Enclosure (`s3_devkit`)

Parametric, **3-piece stacked, 100% support-free** 3D-printed desktop CD player enclosure designed in FreeCAD (OpenCASCADE B-Rep) for the **ESP32-S3-DevKitC N16R8 + Innomaker HiFi DAC HAT + 9.5 mm Slim SATA ODD + 6× Cherry MX mechanical keyswitches**.

Stacking the electronics directly above the optical drive shrinks the desk footprint to **`156 × 176 × 58 mm`** while leaving a dedicated, full-height **`43 mm` rear SATA connector & cable bay** behind the optical drive.

![Assembled stacked enclosure hero render](../docs/img/enclosure_hero.png)

![Open-lid upper electronics deck and rear SATA drop-bay render](../docs/img/enclosure_interior.png)

![Exploded 3-tier vertical stack render](../docs/img/enclosure_exploded.png)

## Printable & Reference Files

| File | Purpose |
|---|---|
| [`enclosure_lower.stl`](enclosure_lower.stl) / [`enclosure_lower.step`](enclosure_lower.step) | **Tier 1 (Bottom Shell):** 9.5 mm Slim ODD bay + `43 mm` rear SATA connector & JMicron bridge bay (`156 × 176 × 16 mm`, `102.1 cm³`, print flat right-side up, **0% supports**) |
| [`enclosure_upper.stl`](enclosure_upper.stl) / [`enclosure_upper.step`](enclosure_upper.step) | **Tier 2 (Upper Electronics Deck):** Innomaker DAC HAT standoffs, ESP32-S3 saddle, open-top jack U-slots, and full-height rear SATA/USB drop-bay cutout (`156 × 176 × 34 mm`, `131.4 cm³`, print flat right-side up, **0% supports**) |
| [`enclosure_lid.stl`](enclosure_lid.stl) / [`enclosure_lid.step`](enclosure_lid.step) | **Tier 3 (Top Lid):** 6× Cherry MX `1.5 mm` snap-in cutouts, top vent/LED slots, and downward U-slot cap tabs (`156 × 176 × 22 mm` incl. rear tab, `90.5 cm³`, **print 180° upside-down, 0% supports**) |
| [`enclosure_assembly.step`](enclosure_assembly.step) / [`enclosure_assembly.FCStd`](enclosure_assembly.FCStd) | Full 14-solid reference assembly (Lower, Upper, Lid, Slimtype 9.5 mm ODD, Slimline SATA plug, JMicron bridge, Innomaker DAC HAT, ESP32-S3-DevKitC, 6× MX keyswitches) |
| [`build_enclosure.py`](build_enclosure.py) | Parametric FreeCAD Python generator (`freecadcmd cad/build_enclosure.py`) with automated OpenCASCADE B-Rep validity, manifold STL, and 36-pair zero-interference assertions |

## Stacked 2-Tier Architecture (`156 × 176 × 58 mm`)

- **Compact desktop footprint:** Fits comfortably on any standard **220 × 220 mm** print bed (Ender 3, Prusa MK4, Bambu A1/P1S/X1C). Height is `58.0 mm` (`70.0 mm` to top of MX keycaps).
- **Tier 1 — Lower Shell (`Z = 0..16 mm`, Optical Drive + SATA Connector Bay):**
  - Precision cradle (`128.8 × 127.8 mm`) for the 9.5 mm Slimtype ODD on `2.0 mm` raised rails with side M2 screw access notches and an **open-top front tray cutout** (`129.6 × 12.0 mm`, capped flat by the Upper Shell floor so there is **zero 130 mm overhang/bridging**).
  - **Full-width `43.0 mm` rear space behind the ODD (`Y = 130..173 mm`):** Dedicated room for the Slimline SATA 13-pin connector (`~18 mm` plug + `25 mm` bend clearance behind it) plus a zip-tie retained pocket on the rear-left for the **JMicron SATA-to-USB bridge**.
  - Bolts upward into the Upper Shell via **4× M3 bottom counterbored corner screws** plus **2× mid-side alignment pins**, so you can service the ODD or open the top lid independently.
- **Tier 2 — Upper Shell (`Z = 16..50 mm`, DAC HAT + ESP32-S3 + Open Rear Drop-Bay):**
  - Solid `2.5 mm` deck directly over the ODD (`Y = 3..130 mm`), and **completely open** across `X = 14..142 mm`, `Y = 130.5..169 mm` — uniting the rear SATA bay into a single **`52 mm` tall** vertical cable chamber!
  - **Left side — Innomaker HiFi DAC HAT:** 4× `11.0 mm` M2.5 standoffs (`49 × 58 mm` Pi HAT pattern) clearing the `8.5 mm` underside 40-pin socket while aligning the **3.5 mm headphone jack** and **White/Red RCA jacks** cleanly through open-top left-wall U-slots (zero overhangs, drop-in assembly).
  - **Right side — ESP32-S3-DevKitC:** `5.5 mm` center pin-free saddle (`28.8 × 69.8 mm` pocket, both 22-pin header rows clear in air) running parallel to the HAT's 40-pin header (`44 mm` straight jumper-wire hop with dual guide posts). Both **USB-C ports face straight REAR** into `48 mm` of open space directly over the SATA drop-bay — USB-OTG loops down to the JMicron bridge while USB-C power/UART exits straight out the rear wall U-slot (`15 × 12 mm`).
- **Tier 3 — Top Lid (`Z = 50..58 mm`, 6× Cherry MX Switches + Jack Cap Tabs):**
  - **6× Cherry MX mechanical keyswitches** across the front deck (`19.05 mm` / 1U pitch, `14.0 × 14.0 mm` cutouts with underside pockets leaving exact **`1.5 mm`** snap-in plate thickness) sitting over the open front cavity (`32+ mm` clear of HAT and ESP32). Suggested mapping: `Prev | Play/Pause | Stop | Next | Vol− | Vol+` wired to `GPIO10`–`GPIO15` to `GND`.
  - **Integral U-slot cap tabs** drop down from the Lid (pointing straight UP when printed upside-down = zero supports) to cleanly frame the 3.5 mm jack, dual RCA jacks, and rear USB-C power slot.
  - Top vent slots let heat escape and allow the HAT's green `D2`/`D3` LEDs to glow through.

## Print Settings & Hardware BOM

### Recommended FDM Settings (PLA / PETG)
- **Nozzle:** 0.4 mm · **Layer height:** 0.20 mm · **Perimeters:** 3–4 walls · **Infill:** 20–25% gyroid
- **Supports:** **None required on any of the 3 parts**
  - Print `enclosure_lower.stl` flat on its bottom (`Z = 0` on bed).
  - Print `enclosure_upper.stl` flat on its bottom (`Z = 16` deck face on bed).
  - Print `enclosure_lid.stl` **flipped 180° upside-down** (top face `Z = 58` flat on the print bed).
- **Estimated filament:** ~220–270 g total across all 3 parts at 25% infill.

### Fasteners & Hardware BOM
- **10×** M3 × 10 mm socket-head cap screws + **10×** M3 × 5 mm brass heat-set inserts (`Ø4.6 mm` bores: 4× bottom of Upper Shell for Lower↔Upper, 6× top of Upper Shell for Lid↔Upper)
- **4×** M2.5 × 6 mm screws + **4×** M2.5 × 4 mm brass heat-set inserts (`Ø3.6 mm` bores in DAC HAT standoffs)
- **2–4×** M2 × 4 mm flat/pan-head screws *(optional — side-mount the Slimtype ODD through the lower cradle slots)*
- **6×** Cherry MX-compatible mechanical keyswitches + 1U keycaps *(optional until buttons are wired)*
- **4×** 12 mm adhesive silicone rubber feet + small zip ties for the internal SATA-USB bridge and power cable

## Verification Summary (OpenCASCADE 7.8.1 / FreeCAD 1.0.2)

- `Enclosure_Lower`: **1 valid closed B-Rep solid**, `102.08 cm³`; `enclosure_lower.stl` verified manifold (`7,260` facets, `solid=True`, `non_manifold=False`, `self_int=False`).
- `Enclosure_Upper`: **1 valid closed B-Rep solid**, `131.45 cm³`; `enclosure_upper.stl` verified manifold (`9,438` facets, `solid=True`, `non_manifold=False`, `self_int=False`).
- `Enclosure_Lid`: **1 valid closed B-Rep solid**, `90.46 cm³`; `enclosure_lid.stl` verified manifold (`7,620` facets, `solid=True`, `non_manifold=False`, `self_int=False`).
- **Pairwise 3D B-Rep interference check:** `0.000 mm³` overlap across all **36** solid pairs (`Lower`, `Upper`, `Lid`, `ODD`, `Slimline SATA Plug`, `JMicron Bridge`, `DAC HAT`, `ESP32-S3`, `6× MX Switches`).
- **Key verified clearances:** ODD → Upper Shell `2.10 mm` · SATA Plug → JMicron Bridge `22.00 mm` · DAC HAT → ESP32-S3 `44.17 mm` · MX Switches → DAC HAT `32.13 mm` · MX Switches → ESP32-S3 `33.51 mm`.
