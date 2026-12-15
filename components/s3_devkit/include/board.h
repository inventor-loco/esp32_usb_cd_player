/*
 * Board interface used by the application (every board component provides this header)
 *
 * Generic ESP32-S3-DevKitC N16R8 (16 MB quad flash, 8 MB octal PSRAM). No display: the player
 * is driven over serial (UART0 via the on-board USB-UART bridge) and the web UI.
 * The USB optical drive connects to the native USB-OTG port (GPIO19/20).
 * Audio: Innomaker HiFi DAC HAT (PCM5122 via I2C 0x4D, 3-wire I2S) or generic PCM5102A.
 *
 * SPDX-License-Identifier: Unlicense OR CC0-1.0
 */

#pragma once

#include "sdkconfig.h"
#include "esp_err.h"

#define BOARD_NAME            "ESP32-S3-DevKitC N16R8"
#define BOARD_HAS_DISPLAY     0   /* headless: no UI, LVGL isn't built */
#define BOARD_HAS_TOUCH       0
#define BOARD_HAS_ETH         0
#define BOARD_LCD_H_RES       0
#define BOARD_LCD_V_RES       0

/* External I2S DAC wiring (configurable in menuconfig) */
#if CONFIG_S3_DEVKIT_DAC_INNOMAKER_PCM5122
#define BOARD_I2S_BCK_64FS    1                          /* 32-bit slots (64*fs BCK = 2.8224 MHz) for PCM5122 BCK-PLL */
#define BOARD_I2S_MCLK        (-1)                       /* 3-wire I2S (BCK/LRCK/DIN) */
#define BOARD_PIN_I2C_SDA     CONFIG_S3_DEVKIT_I2C_SDA   /* HAT pin 3 (SDA1) */
#define BOARD_PIN_I2C_SCL     CONFIG_S3_DEVKIT_I2C_SCL   /* HAT pin 5 (SCL1) */
#define BOARD_PIN_DAC_MUTE    CONFIG_S3_DEVKIT_DAC_MUTE_GPIO /* HAT pin 31 (DMUTE, high = unmuted) */
#else
#define BOARD_I2S_MCLK        CONFIG_S3_DEVKIT_I2S_MCLK  /* PCM5102 SCK */
#endif
#define BOARD_I2S_BCLK        CONFIG_S3_DEVKIT_I2S_BCLK  /* HAT pin 12 / PCM5102 BCK */
#define BOARD_I2S_WS          CONFIG_S3_DEVKIT_I2S_WS    /* HAT pin 35 / PCM5102 LCK */
#define BOARD_I2S_DOUT        CONFIG_S3_DEVKIT_I2S_DOUT  /* HAT pin 40 / PCM5102 DIN */
#define BOARD_AUDIO_MONO      0   /* stereo */

/** Called once the I2S clocks run: initializes the PCM5122 over I2C and unmutes DMUTE (if selected). */
esp_err_t board_audio_init(void);
