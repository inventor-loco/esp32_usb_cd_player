/*
 * Direct HTTP CD-DA ripper: streams canonical 16-bit/44.1 kHz WAV tracks or an uncompressed
 * Store-mode ZIP of the whole disc directly to the browser without local SD storage.
 *
 *   GET /api/rip/track?t=<N>   single audio track as canonical 44-byte header PCM WAV
 *   GET /api/rip/disc          all audio tracks (+ cached cover.jpg) as Store-mode .zip
 *
 * Runs asynchronously in its own worker task via httpd_req_async_handler_begin() so the
 * Web UI stays responsive (/api/status progress + cancel) while streaming at full USB speed.
 *
 * SPDX-License-Identifier: Unlicense OR CC0-1.0
 */

#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"
#include "esp_http_server.h"

typedef struct {
    bool active;
    bool whole_disc;
    int track;               /*!< Current CD track number */
    int track_idx;           /*!< 1-based index among tracks being ripped */
    int track_total;         /*!< Total tracks in this rip */
    int pct;                 /*!< Overall completion 0..100 */
    uint32_t speed_x10;      /*!< Measured throughput in tenths of 1x realtime (e.g. 37 = 3.7x) */
    uint32_t read_errors;    /*!< Sector chunks that failed and were zero-filled */
} rip_status_t;

esp_err_t rip_track_handler(httpd_req_t *req);
esp_err_t rip_disc_handler(httpd_req_t *req);
void rip_cancel(void);
void rip_get_status(rip_status_t *out);
