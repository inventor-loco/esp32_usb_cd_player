# ESP32-S3-DevKitC N16R8 + Innomaker HiFi DAC HAT

Hardware guide, wiring, build instructions, and technical notes for the `s3_devkit` board preset added in this fork of [`kilrah/esp32_usb_cd_player`](https://github.com/kilrah/esp32_usb_cd_player).

## Overview

This fork adds headless (`BOARD_HAS_DISPLAY 0`, no LVGL) support for a standard **ESP32-S3-DevKitC-1 N16R8** (16 MB QIO flash, 8 MB octal PSRAM) paired with an **Innomaker Raspberry Pi HiFi DAC HAT** (TI PCM5122 DAC at I2C `0x4D` + TPA6133 headphone amplifier, Allo Boss compatible), controlled over the web UI (`http://cdplayer.local/`) and UART0 serial console.

All upstream board presets (`default` LilyGO T-Display S3, `p4` Guition JC1060P470-V2, `s31` ESP32-S31-Function-CoreBoard-1) remain intact.

![ESP32-S3-DevKitC N16R8 wired to Innomaker HiFi DAC HAT and Slimtype USB DVD drive](img/s3-devkit-innomaker-dac.jpg)

## Tested Hardware

| Component | Details |
|---|---|
| MCU board | ESP32-S3-DevKitC-1 N16R8 (chip rev v0.2, 16 MB QIO flash @ 80 MHz, 8 MB octal PSRAM @ 80 MHz, CH343 USB-UART on UART0) |
| Audio DAC | Innomaker HiFi DAC HAT — TI PCM5122 (I2C `0x4D`), TPA6133 headphone amp (3.5 mm jack + gold-plated RCA, 2.1 Vrms) |
| Optical drive | Slimtype `DVD A  DA8AESH` (rev `XA11`) behind a JMicron USB bridge (`VID 0x152d`, `PID 0x2338`, subclass `0x06`) |

## Wiring

![ESP32-S3-DevKitC to Innomaker HiFi DAC HAT Wiring Diagram](wiring_s3_devkit_innomaker_dac.svg)

Only **8 jumper wires** are required between the ESP32-S3-DevKitC header and the HAT's 40-pin Raspberry Pi header:

| ESP32-S3-DevKitC | HAT 40-Pin Header | Signal | Notes |
|---|---|---|---|
| `5V` | Pin 2 | `+5V` | Supplies the HAT's three onboard 3.3 V LDOs (`U4`, `U7`, `U9`); Pin 4 is tied to Pin 2 on the HAT |
| `GND` | Pin 6 | `GND` | Common ground |
| `GPIO8` | Pin 3 | `SDA1` | I2C data to PCM5122 (`0x4D`); HAT has onboard 4.7 kΩ pull-ups |
| `GPIO9` | Pin 5 | `SCL1` | I2C clock to PCM5122 (`0x4D`) |
| `GPIO5` | Pin 12 | `I2S_BCLK` | Bit clock (`64 × fS` = `2.8224 MHz`) |
| `GPIO6` | Pin 35 | `I2S_LRCLK` | Word select / LRCK (`44.1 kHz`, 50% duty cycle) |
| `GPIO7` | Pin 40 | `I2S_DOUT` | Serial audio data (ESP32-S3 → PCM5122 `DIN`) |
| `GPIO4` | Pin 31 | `DMUTE` | Active-low hardware mute (`XSMT`); held low during init, driven high to unmute |

### Important Wiring Checks

- **Leave HAT Pins 1 and 17 (`3.3V`) disconnected.** Per the Innomaker schematic, Pins 1 and 17 are not connected on the HAT, and the HAT generates its own isolated 3.3 V rails from `+5V` via three LDOs (`U4` digital, `U7` analog/clocks, `U9` TPA6133). Connecting the ESP32's 3.3 V rail is unnecessary and risks back-feeding regulators on other HAT revisions.
- **Verify Pin 1 orientation before counting pins.** Looking at the top (component) side of the HAT, **Pin 1** is the **square solder pad** on the **inner row** closest to the **3.5 mm headphone jack** corner. The outer row (board edge) is EVEN (`2, 4, ..., 40`) and the inner row is ODD (`1, 3, ..., 39`).
- **USB optical drive** connects to the ESP32-S3-DevKitC's native **USB-OTG** port (`GPIO19/20`), while the **UART** USB port (`GPIO43/44`) is used for flashing and serial console.
- **Generic PCM5102A fallback:** You can switch the DAC in `idf.py --preset s3_devkit menuconfig` under *Board: ESP32-S3-DevKitC N16R8 → Audio DAC* (`CONFIG_S3_DEVKIT_DAC_PCM5102`) and customize any GPIO assignments there.

## How the PCM5122 Driver Works

Implemented in [`components/s3_devkit/s3_devkit.c`](../components/s3_devkit/s3_devkit.c), [`components/s3_devkit/include/board.h`](../components/s3_devkit/include/board.h), and [`main/audio_out.c`](../main/audio_out.c):

1. **Disabling the HAT's onboard crystal oscillators (`NOCLOCK`):** On power-up / soft reset, the HAT's pull-up resistors leave PCM5122 `GPIO6` (`45.1584 MHz` enable) and `GPIO3` (`49.152 MHz` enable) high. Per the TI PCM5122 datasheet (SLAS763C §8.3.6.3), 3-wire BCK-PLL mode requires `SCK` to remain quiet. `board_audio_init()` configures `GPIO_EN (0x08)` and `GPIO_OUT_3/4/6` as register outputs and writes `GPIO_CTRL_1 (0x56) = 0x08` (`GPIO6=0`, `GPIO3=0`, `GPIO4=1` to light the green activity LED `D2`).
2. **64×fS 3-wire I2S (`2.8224 MHz` BCK) with 32-BCK `WS`:** Setting `BOARD_I2S_BCK_64FS 1` configures the ESP32-S3 I2S transmitter for 16-bit Philips audio inside 32-bit slots (`slot_bit_width = I2S_SLOT_BIT_WIDTH_32BIT`) **and** `ws_width = I2S_SLOT_BIT_WIDTH_32BIT` so `LRCK` maintains an exact 50% duty cycle (32 BCK clocks per channel). Without setting `ws_width`, ESP-IDF's `I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(16BIT, STEREO)` leaves `ws_width` at 16 BCKs, causing the right channel to latch the left channel's 16 trailing zeros and auto-mute (mono output).
3. **Auto-clock BCK-PLL lock:** With `PLL_REF (0x0D) = 0x10` (BCK), `DAC_REF (0x0E) = 0x00` (auto-select), `ERROR_DETECT (0x25) = 0x18` (ignore `SCK` halt/ratio only, keeping clock autoset active), and `PLL_EN (0x04) = 0x01`, the PCM5122 locks cleanly and transitions to `Run` state (`POWER_STATE 0x76 = 0x85`). On boot it logs:
   ```text
   I (1131) s3_devkit_dac: PCM5122 (0x4D) ready: PLL LOCKED, BCK=64*fs, rdet=30/40 clk=10 pwr=85
   ```

## Building, Flashing, and OTA Updates

Requires **ESP-IDF v6.1** (tested with v6.1.1).

### First-Time Build and Cable Flash

```powershell
# Activate ESP-IDF v6.1 (use your local ESP-IDF export/profile script)
. C:\esp\v6.1.1\esp-idf\export.ps1

# Build the headless ESP32-S3-DevKitC preset
idf.py --preset s3_devkit build

# Full flash (bootloader, partition table, app) over the board's UART USB port
idf.py --preset s3_devkit -p COM12 flash monitor
```

For subsequent USB app-only flashes:

```powershell
idf.py --preset s3_devkit -p COM12 app-flash
```

### Over-the-Air (Wi-Fi OTA) Updates

Once Wi-Fi is configured (via the `CDPlayer-XXXX` setup AP or the `W` serial command), updates take ~4 seconds over Wi-Fi and preserve the USB optical drive connection cleanly across reboot:

```powershell
idf.py --preset s3_devkit build
python tools/ota.py cdplayer.local build_s3_devkit/usbhost_cd.bin
```

You can also upload `build_s3_devkit/usbhost_cd.bin` directly in the web UI at `http://cdplayer.local/`.

## Verification & Troubleshooting

- **I2S clock check (`a` serial command):** Should report `AUDIO BCK GPIO5 ~2822400 Hz` and `AUDIO LCK (WS) GPIO6 ~44100 Hz` with no `<-- WRONG` markers.
- **Headphone volume safety:** The TPA6133 headphone output is rated at 2.1 Vrms and gets very loud near 100%. Start at 15–30% volume in the web UI or via `-` on serial. Note that the `t` serial command plays a 1 kHz test tone at a fixed `-12 dBFS` regardless of player volume.
- **Optical drive not responding after hard reset:** Some JMicron USB-IDE/SATA bridges (`152d:2338`) wedge if the ESP32 is hard-reset over USB/RTS (`Drive not responding - power-cycle it`). Unplugging and replugging the optical drive (or power-cycling USB) restores it immediately; clean software reboots via Wi-Fi OTA generally keep the drive alive.
- **HAT LEDs:** Both `D3` (power, near Pin 2) and `D2` (activity, driven by PCM5122 `GPIO4` near the red RCA jack) should be lit once firmware boots.

## Files Added / Changed in This Fork

- [`CMakePresets.json`](../CMakePresets.json) — added `s3_devkit` preset (`build_s3_devkit/`, `sdkconfig.s3_devkit`, `CD_BOARD=s3_devkit`).
- [`CMakeLists.txt`](../CMakeLists.txt) & [`main/CMakeLists.txt`](../main/CMakeLists.txt) — propagate `CD_BOARD` during early expansion, exclude the inactive ESP32-S3 board component (`tdisplay_s3` vs `s3_devkit`), and build headless (`has_display=OFF`).
- [`main/idf_component.yml`](../main/idf_component.yml) — moved ESP32-S3 board selection to `main/CMakeLists.txt` `PRIV_REQUIRES` so `tdisplay_s3` and `s3_devkit` don't collide on `board.h`.
- [`sdkconfig.defaults.s3_devkit`](../sdkconfig.defaults.s3_devkit) — UART0 default console (`GPIO43/44`) for DevKitC.
- [`components/s3_devkit/`](../components/s3_devkit/) — board component (`board.h`, `Kconfig`, `s3_devkit.c`, `CMakeLists.txt`, `idf_component.yml`).
- [`main/audio_out.c`](../main/audio_out.c) — optional `BOARD_I2S_BCK_64FS` (`32-bit` slot + `32-BCK` `WS` width, updated `a` expected BCK frequency) and skipping unused (`< 0`) MCLK pins in `audio_out_check_pins()`.
- [`docs/wiring_s3_devkit_innomaker_dac.svg`](wiring_s3_devkit_innomaker_dac.svg) & [`docs/ESP32-S3-DevKitC-Innomaker-DAC.md`](ESP32-S3-DevKitC-Innomaker-DAC.md) — wiring diagram and documentation.
