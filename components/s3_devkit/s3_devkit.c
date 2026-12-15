/*
 * ESP32-S3-DevKitC N16R8: audio DAC initialization
 *
 * Supports the Innomaker HiFi DAC HAT (TI PCM5122 at I2C 0x4D, Allo Boss compatible):
 * disables the HAT's onboard oscillators so SCK stays quiet, then runs the PCM5122 in
 * 3-wire I2S slave mode with its internal auto-clock PLL locked to 64*fs BCK (2.8224 MHz).
 * Also supports a generic hardware-mode PCM5102A.
 *
 * SPDX-License-Identifier: Unlicense OR CC0-1.0
 */

#include "board.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"

#if CONFIG_S3_DEVKIT_DAC_INNOMAKER_PCM5122

static const char *TAG = "s3_devkit_dac";

#define PCM5122_I2C_ADDR          0x4D

/* PCM5122 Page 0 registers */
#define PCM5122_REG_PAGE          0x00
#define PCM5122_REG_RESET         0x01
#define PCM5122_REG_POWER         0x02  /* bit 4: RQST (standby), bit 0: RQPD (powerdown) */
#define PCM5122_REG_MUTE          0x03  /* bit 4: RQML, bit 0: RQMR */
#define PCM5122_REG_PLL_EN        0x04  /* bit 4: PLCK (0=locked), bit 0: PLLE */
#define PCM5122_REG_GPIO_EN       0x08  /* bit 5: G6OE, bit 3: G4OE, bit 2: G3OE */
#define PCM5122_REG_PLL_REF       0x0D  /* bits 6:4 SREF: 0x10 = BCK */
#define PCM5122_REG_DAC_REF       0x0E  /* bits 6:4 SDAC: 0x00 = auto-select */
#define PCM5122_REG_ERROR_DETECT  0x25  /* bit 4: IDSK, bit 3: IDCH (0x18 = ignore SCK for 3-wire BCK-PLL) */
#define PCM5122_REG_I2S_1         0x28  /* bits 5:4 AFMT (0=I2S), bits 1:0 ALEN (0=16-bit) */
#define PCM5122_REG_I2S_2         0x29  /* data offset = 0 */
#define PCM5122_REG_VOL_L         0x3D  /* 0x30 = 0.0 dB */
#define PCM5122_REG_VOL_R         0x3E  /* 0x30 = 0.0 dB */
#define PCM5122_REG_GPIO_OUT_3    0x52  /* 0x02 = register output (49.152 MHz osc enable) */
#define PCM5122_REG_GPIO_OUT_4    0x53  /* 0x02 = register output (activity LED D2) */
#define PCM5122_REG_GPIO_OUT_6    0x55  /* 0x02 = register output (45.1584 MHz osc enable) */
#define PCM5122_REG_GPIO_CTRL_1   0x56  /* bit 5: GPIO6, bit 3: GPIO4, bit 2: GPIO3 */
#define PCM5122_REG_RATE_DET_1    0x5B
#define PCM5122_REG_RATE_DET_3    0x5D
#define PCM5122_REG_RATE_DET_4    0x5E
#define PCM5122_REG_CLOCK_STATUS  0x5F
#define PCM5122_REG_POWER_STATE   0x76  /* bit 7: BOTM (1=booted), bits 3:0 PSTM (5=Run) */

static esp_err_t pcm5122_write(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t val)
{
    uint8_t buf[2] = {reg, val};
    return i2c_master_transmit(dev, buf, sizeof(buf), 100);
}

static esp_err_t pcm5122_read(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *val)
{
    return i2c_master_transmit_receive(dev, &reg, 1, val, 1, 100);
}

static esp_err_t pcm5122_update_bits(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t mask, uint8_t val)
{
    uint8_t cur = 0;
    ESP_RETURN_ON_ERROR(pcm5122_read(dev, reg, &cur), TAG, "read reg 0x%02X", reg);
    return pcm5122_write(dev, reg, (cur & ~mask) | (val & mask));
}

esp_err_t board_audio_init(void)
{
    /* Hold DMUTE low (muted) during reset to prevent output pops */
#if BOARD_PIN_DAC_MUTE >= 0
    const gpio_config_t mute_cfg = {
        .mode = GPIO_MODE_OUTPUT,
        .pin_bit_mask = BIT64(BOARD_PIN_DAC_MUTE),
    };
    ESP_RETURN_ON_ERROR(gpio_config(&mute_cfg), TAG, "mute gpio");
    gpio_set_level(BOARD_PIN_DAC_MUTE, 0);
#endif

    i2c_master_bus_handle_t bus = NULL;
    const i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = BOARD_PIN_I2C_SDA,
        .scl_io_num = BOARD_PIN_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    ESP_RETURN_ON_ERROR(i2c_new_master_bus(&bus_cfg, &bus), TAG, "i2c bus");

    esp_err_t err = i2c_master_probe(bus, PCM5122_I2C_ADDR, 100);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "PCM5122 not detected at I2C 0x%02X (SDA GPIO%d, SCL GPIO%d): %s",
                 PCM5122_I2C_ADDR, BOARD_PIN_I2C_SDA, BOARD_PIN_I2C_SCL, esp_err_to_name(err));
        return err;
    }

    i2c_master_dev_handle_t dev = NULL;
    const i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = PCM5122_I2C_ADDR,
        .scl_speed_hz = 100000,
    };
    ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(bus, &dev_cfg, &dev), TAG, "i2c dev");

    /* Soft reset into a known state */
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_PAGE, 0x00), TAG, "page 0");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_POWER, 0x10), TAG, "standby");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_RESET, 0x11), TAG, "reset");
    vTaskDelay(pdMS_TO_TICKS(10));
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_RESET, 0x00), TAG, "reset clear");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_POWER, 0x00), TAG, "active");

    /* Turn OFF both onboard oscillators (GPIO6=0, GPIO3=0) so SCK stays quiet for 3-wire BCK-PLL,
     * and turn ON the HAT activity LED D2 (GPIO4=1). */
    ESP_RETURN_ON_ERROR(pcm5122_update_bits(dev, PCM5122_REG_GPIO_EN, 0x2C, 0x2C), TAG, "gpio en");
    ESP_RETURN_ON_ERROR(pcm5122_update_bits(dev, PCM5122_REG_GPIO_OUT_3, 0x0F, 0x02), TAG, "gpio3");
    ESP_RETURN_ON_ERROR(pcm5122_update_bits(dev, PCM5122_REG_GPIO_OUT_4, 0x0F, 0x02), TAG, "gpio4");
    ESP_RETURN_ON_ERROR(pcm5122_update_bits(dev, PCM5122_REG_GPIO_OUT_6, 0x0F, 0x02), TAG, "gpio6");
    ESP_RETURN_ON_ERROR(pcm5122_update_bits(dev, PCM5122_REG_GPIO_CTRL_1, 0x2C, 0x08), TAG, "noclk + led");
    vTaskDelay(pdMS_TO_TICKS(20));

    /* 3-wire Philips I2S (16-bit data in 32-bit slots = 64*fs BCK = 2.8224 MHz):
     * auto-clock PLL referenced to BCK, ignoring SCK halt/ratio errors. */
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_I2S_1, 0x00), TAG, "i2s 16b");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_I2S_2, 0x00), TAG, "i2s offset");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_PLL_REF, 0x10), TAG, "pll ref bck");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_DAC_REF, 0x00), TAG, "dac ref auto");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_ERROR_DETECT, 0x18), TAG, "ignore sck");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_PLL_EN, 0x01), TAG, "pll on");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_VOL_L, 0x30), TAG, "vol L 0dB");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_VOL_R, 0x30), TAG, "vol R 0dB");
    ESP_RETURN_ON_ERROR(pcm5122_write(dev, PCM5122_REG_MUTE, 0x00), TAG, "unmute");

#if BOARD_PIN_DAC_MUTE >= 0
    gpio_set_level(BOARD_PIN_DAC_MUTE, 1);
#endif
    vTaskDelay(pdMS_TO_TICKS(150));

    uint8_t r4 = 0, r1 = 0, r3 = 0, r94 = 0, clk = 0, pwr = 0;
    pcm5122_read(dev, PCM5122_REG_PLL_EN, &r4);
    pcm5122_read(dev, PCM5122_REG_RATE_DET_1, &r1);
    pcm5122_read(dev, PCM5122_REG_RATE_DET_3, &r3);
    pcm5122_read(dev, PCM5122_REG_RATE_DET_4, &r94);
    pcm5122_read(dev, PCM5122_REG_CLOCK_STATUS, &clk);
    pcm5122_read(dev, PCM5122_REG_POWER_STATE, &pwr);
    ESP_LOGI(TAG, "PCM5122 (0x%02X) ready: PLL %s, BCK=%u*fs, rdet=%02X/%02X clk=%02X pwr=%02X",
             PCM5122_I2C_ADDR, (r4 & 0x10) ? "UNLOCKED" : "LOCKED", r3, r1, r94, clk, pwr);
    return ESP_OK;
}

#else

esp_err_t board_audio_init(void)
{
    return ESP_OK;
}

#endif
