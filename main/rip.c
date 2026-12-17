/*
 * Direct HTTP CD-DA ripper: streams canonical 16-bit/44.1 kHz WAV tracks or a Store-mode ZIP
 * of the whole disc directly to the browser using ESP-IDF async HTTP request handling.
 *
 * SPDX-License-Identifier: Unlicense OR CC0-1.0
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <inttypes.h>
#include <sys/param.h>
#include <sys/stat.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_rom_crc.h"
#include "esp_timer.h"
#include "player.h"
#include "meta.h"
#include "rip.h"

static const char *TAG = "rip";

#define RIP_CHUNK_SECTORS  16
#define RIP_CHUNK_BYTES    (RIP_CHUNK_SECTORS * ATAPI_CD_AUDIO_SECTOR_SIZE) /* 37,632 B */
#define WAV_HEADER_SIZE    44
#define ZIP_LOCAL_HDR_LEN  30
#define ZIP_DATA_DESC_LEN  16
#define ZIP_CD_HDR_LEN     46
#define ZIP_EOCD_LEN       22
#define ZIP_FLAGS_UTF8_DD  0x0808  /* bit 3: data descriptor, bit 11: UTF-8 filenames */
#define ZIP_DOS_DATE       0x5421  /* 2022-01-01 */
#define RIP_NAME_MAX       144

typedef struct {
    char name[RIP_NAME_MAX];
    bool is_cover;
    int track_num;
    uint32_t lba;
    uint32_t sectors;
    uint32_t size;
    uint32_t local_offset;
    uint32_t crc32;
} zip_entry_t;

typedef struct {
    httpd_req_t *req;
    bool whole_disc;
    int track_num;
} rip_job_t;

static portMUX_TYPE s_spin = portMUX_INITIALIZER_UNLOCKED;
static rip_status_t s_st;
static volatile bool s_cancel;
static volatile bool s_busy;

/* ------------------------------------------------------------------------ */
/* Little-endian & format helpers                                           */
/* ------------------------------------------------------------------------ */

static inline void put_le16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFF);
    p[1] = (uint8_t)((v >> 8) & 0xFF);
}

static inline void put_le32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)(v & 0xFF);
    p[1] = (uint8_t)((v >> 8) & 0xFF);
    p[2] = (uint8_t)((v >> 16) & 0xFF);
    p[3] = (uint8_t)((v >> 24) & 0xFF);
}

/** Canonical 44-byte 16-bit 44.1 kHz stereo PCM WAV header (compatible with Clip Jam & all players) */
static void build_wav_header(uint8_t h[WAV_HEADER_SIZE], uint32_t data_bytes)
{
    memcpy(h + 0, "RIFF", 4);
    put_le32(h + 4, 36 + data_bytes);
    memcpy(h + 8, "WAVE", 4);
    memcpy(h + 12, "fmt ", 4);
    put_le32(h + 16, 16);      /* PCM fmt chunk size */
    put_le16(h + 20, 1);       /* AudioFormat = 1 (PCM) */
    put_le16(h + 22, 2);       /* NumChannels = 2 (stereo) */
    put_le32(h + 24, 44100);   /* SampleRate */
    put_le32(h + 28, 176400);  /* ByteRate = 44100 * 2 * 2 */
    put_le16(h + 32, 4);       /* BlockAlign */
    put_le16(h + 34, 16);      /* BitsPerSample */
    memcpy(h + 36, "data", 4);
    put_le32(h + 40, data_bytes);
}

/** Sanitize UTF-8 text for cross-platform filenames (Windows/macOS/Linux/FAT32) */
static void sanitize_name(char *dst, size_t dst_size, const char *src, size_t max_bytes)
{
    size_t limit = MIN(dst_size - 1, max_bytes);
    size_t o = 0;
    bool last_space = true;
    for (const unsigned char *p = (const unsigned char *)(src ? src : ""); *p && o < limit; p++) {
        unsigned char c = *p;
        if (c < 0x20 || c == 0x7F) {
            continue;
        }
        if (c == '/' || c == '\\' || c == ':' || c == '*' || c == '?' ||
                c == '"' || c == '<' || c == '>' || c == '|') {
            c = '_';
        }
        if (c == ' ') {
            if (last_space) {
                continue;
            }
            last_space = true;
        } else {
            last_space = false;
        }
        /* Don't split a multi-byte UTF-8 sequence at the truncation boundary */
        if ((c & 0xC0) == 0xC0) {
            size_t seq = (c >= 0xF0) ? 4 : (c >= 0xE0) ? 3 : 2;
            if (o + seq > limit) {
                break;
            }
        }
        dst[o++] = (char)c;
    }
    while (o > 0 && (dst[o - 1] == ' ' || dst[o - 1] == '.')) {
        o--;
    }
    dst[o] = '\0';
}

/** Build ASCII fallback filename for Content-Disposition filename="..." */
static void make_ascii_fallback(char *dst, size_t dst_size, const char *utf8)
{
    size_t o = 0;
    for (const unsigned char *p = (const unsigned char *)utf8; *p && o + 1 < dst_size; p++) {
        unsigned char c = *p;
        if (c >= 0x20 && c <= 0x7E && c != '"' && c != '\\') {
            dst[o++] = (char)c;
        } else if (c >= 0x80) {
            /* Skip UTF-8 continuation bytes, replace lead byte with '_' */
            if ((c & 0xC0) != 0x80) {
                dst[o++] = '_';
            }
        }
    }
    dst[o] = '\0';
}

/** Percent-encode UTF-8 string for RFC 5987 filename*=UTF-8''... */
static void rfc5987_encode(char *dst, size_t dst_size, const char *utf8)
{
    static const char hex[] = "0123456789ABCDEF";
    size_t o = 0;
    for (const unsigned char *p = (const unsigned char *)utf8; *p; p++) {
        unsigned char c = *p;
        if (isalnum(c) || c == '-' || c == '_' || c == '.' || c == '~') {
            if (o + 1 >= dst_size) {
                break;
            }
            dst[o++] = (char)c;
        } else {
            if (o + 3 >= dst_size) {
                break;
            }
            dst[o++] = '%';
            dst[o++] = hex[c >> 4];
            dst[o++] = hex[c & 0x0F];
        }
    }
    dst[o] = '\0';
}

static void build_track_filename(char *out, size_t out_size, const player_rip_track_t *t)
{
    char clean[100];
    sanitize_name(clean, sizeof(clean), t->title, 88);
    if (clean[0]) {
        snprintf(out, out_size, "%02d - %s.wav", t->number, clean);
    } else {
        snprintf(out, out_size, "%02d - Track %d.wav", t->number, t->number);
    }
}

/* ------------------------------------------------------------------------ */
/* Socket streaming & status helpers                                        */
/* ------------------------------------------------------------------------ */

static esp_err_t send_all(httpd_req_t *req, const void *data, size_t len)
{
    const char *p = (const char *)data;
    while (len > 0) {
        if (s_cancel) {
            return ESP_ERR_INVALID_STATE;
        }
        int n = httpd_send(req, p, len);
        if (n == HTTPD_SOCK_ERR_TIMEOUT) {
            continue;
        }
        if (n <= 0) {
            return ESP_FAIL;
        }
        p += n;
        len -= (size_t)n;
    }
    return ESP_OK;
}

static esp_err_t send_http_headers(httpd_req_t *req, const char *content_type, uint64_t content_len,
                                   const char *filename)
{
    char ascii[RIP_NAME_MAX];
    char enc[RIP_NAME_MAX * 3];
    make_ascii_fallback(ascii, sizeof(ascii), filename);
    if (!ascii[0]) {
        strlcpy(ascii, "cd_rip.bin", sizeof(ascii));
    }
    rfc5987_encode(enc, sizeof(enc), filename);

    char *hdr = malloc(768);
    if (!hdr) {
        return ESP_ERR_NO_MEM;
    }
    int n = snprintf(hdr, 768,
                     "HTTP/1.1 200 OK\r\n"
                     "Content-Type: %s\r\n"
                     "Content-Length: %"PRIu64"\r\n"
                     "Content-Disposition: attachment; filename=\"%s\"; filename*=UTF-8''%s\r\n"
                     "Cache-Control: no-store\r\n"
                     "Connection: close\r\n\r\n",
                     content_type, content_len, ascii, enc);
    esp_err_t err = (n > 0 && n < 768) ? send_all(req, hdr, (size_t)n) : ESP_ERR_NO_MEM;
    free(hdr);
    return err;
}

static void update_progress(int track_num, int track_idx, int track_total,
                            uint32_t sectors_done, uint32_t sectors_total,
                            int64_t t_start, uint32_t read_errors)
{
    int pct = sectors_total ? (int)MIN((uint64_t)sectors_done * 100 / sectors_total, 100ULL) : 0;
    int64_t elapsed_us = esp_timer_get_time() - t_start;
    uint32_t speed_x10 = 0;
    if (elapsed_us > 200000 && sectors_done > 0) {
        /* 75 sectors = 1.0 s of 1x audio -> speed_x10 = (sectors_done / 75) / (elapsed_us / 1e6) * 10 */
        speed_x10 = (uint32_t)((uint64_t)sectors_done * 10000000ULL / ((uint64_t)elapsed_us * ATAPI_CD_FRAMES_PER_SECOND));
    }
    portENTER_CRITICAL(&s_spin);
    s_st.track = track_num;
    s_st.track_idx = track_idx;
    s_st.track_total = track_total;
    s_st.pct = pct;
    s_st.speed_x10 = speed_x10;
    s_st.read_errors = read_errors;
    portEXIT_CRITICAL(&s_spin);
}

/** Stream one track's WAV header + raw PCM sectors; optionally accumulates CRC32 */
static esp_err_t stream_track_wav(httpd_req_t *req, uint8_t *buf, uint32_t lba, uint32_t sectors,
                                  int track_num, int track_idx, int track_total,
                                  uint32_t *sectors_done, uint32_t sectors_total,
                                  int64_t t_start, uint32_t *read_errors, uint32_t *crc_out)
{
    uint8_t wav_hdr[WAV_HEADER_SIZE];
    build_wav_header(wav_hdr, sectors * ATAPI_CD_AUDIO_SECTOR_SIZE);
    uint32_t crc = 0;
    if (crc_out) {
        crc = esp_rom_crc32_le(crc, wav_hdr, WAV_HEADER_SIZE);
    }
    esp_err_t err = send_all(req, wav_hdr, WAV_HEADER_SIZE);
    if (err != ESP_OK) {
        return err;
    }

    uint32_t left = sectors;
    uint32_t cur_lba = lba;
    while (left > 0) {
        if (s_cancel) {
            return ESP_ERR_INVALID_STATE;
        }
        uint32_t n = MIN(left, (uint32_t)RIP_CHUNK_SECTORS);
        size_t bytes = n * ATAPI_CD_AUDIO_SECTOR_SIZE;
        err = player_rip_read_sectors(cur_lba, n, buf);
        if (err == ESP_ERR_INVALID_STATE) {
            return err; /* disc ejected or drive disconnected */
        }
        if (err != ESP_OK) {
            (*read_errors)++;
            ESP_LOGW(TAG, "Rip read error at LBA %"PRIu32"+%"PRIu32", filling silence", cur_lba, n);
            memset(buf, 0, bytes);
        }
        if (crc_out) {
            crc = esp_rom_crc32_le(crc, buf, bytes);
        }
        err = send_all(req, buf, bytes);
        if (err != ESP_OK) {
            return err;
        }
        cur_lba += n;
        left -= n;
        *sectors_done += n;
        update_progress(track_num, track_idx, track_total, *sectors_done, sectors_total, t_start, *read_errors);
    }

    if (crc_out) {
        *crc_out = crc;
    }
    return ESP_OK;
}

/* ------------------------------------------------------------------------ */
/* Async worker                                                             */
/* ------------------------------------------------------------------------ */

static esp_err_t run_track_rip(httpd_req_t *req, int track_num, uint8_t *buf)
{
    player_rip_track_t *tracks = heap_caps_malloc(ATAPI_MAX_TRACKS * sizeof(*tracks), MALLOC_CAP_SPIRAM);
    if (!tracks) {
        return ESP_ERR_NO_MEM;
    }
    int n = player_rip_get_disc(NULL, 0, NULL, 0, tracks, ATAPI_MAX_TRACKS);
    int found = -1;
    for (int i = 0; i < n; i++) {
        if (tracks[i].number == track_num) {
            found = i;
            break;
        }
    }
    if (found < 0 || tracks[found].length == 0) {
        free(tracks);
        httpd_resp_send_err(req, HTTPD_404_NOT_FOUND, "Audio track not found");
        return ESP_OK;
    }

    player_rip_track_t t = tracks[found];
    free(tracks);

    char filename[RIP_NAME_MAX];
    build_track_filename(filename, sizeof(filename), &t);
    uint64_t total_bytes = (uint64_t)WAV_HEADER_SIZE + (uint64_t)t.length * ATAPI_CD_AUDIO_SECTOR_SIZE;

    ESP_LOGI(TAG, "Ripping track %d (%"PRIu32" sectors, %.1f MiB) -> \"%s\"",
             t.number, t.length, (double)total_bytes / 1048576.0, filename);

    int64_t t0 = esp_timer_get_time();
    uint32_t sectors_done = 0, read_errors = 0;
    update_progress(t.number, 1, 1, 0, t.length, t0, 0);

    esp_err_t err = send_http_headers(req, "audio/wav", total_bytes, filename);
    if (err == ESP_OK) {
        err = stream_track_wav(req, buf, t.lba, t.length, t.number, 1, 1,
                               &sectors_done, t.length, t0, &read_errors, NULL);
    }
    int64_t ms = (esp_timer_get_time() - t0) / 1000;
    ESP_LOGI(TAG, "Track %d rip %s in %lld ms (errors=%"PRIu32")",
             t.number, err == ESP_OK ? "complete" : s_cancel ? "cancelled" : "failed", ms, read_errors);
    return err;
}

static esp_err_t run_disc_rip(httpd_req_t *req, uint8_t *buf)
{
    char album[PLAYER_TEXT_LEN] = "", artist[PLAYER_TEXT_LEN] = "";
    player_rip_track_t *tracks = heap_caps_malloc(ATAPI_MAX_TRACKS * sizeof(*tracks), MALLOC_CAP_SPIRAM);
    zip_entry_t *entries = heap_caps_calloc(ATAPI_MAX_TRACKS + 1, sizeof(*entries), MALLOC_CAP_SPIRAM);
    if (!tracks || !entries) {
        free(tracks);
        free(entries);
        return ESP_ERR_NO_MEM;
    }

    int n_tracks = player_rip_get_disc(album, sizeof(album), artist, sizeof(artist), tracks, ATAPI_MAX_TRACKS);
    if (n_tracks <= 0) {
        free(tracks);
        free(entries);
        httpd_resp_send_err(req, HTTPD_404_NOT_FOUND, "No audio tracks on disc");
        return ESP_OK;
    }

    /* Optional cached cover.jpg in LittleFS */
    char cover_path[80] = "";
    uint32_t cover_size = 0;
    if (meta_cover_path(cover_path, sizeof(cover_path))) {
        struct stat st;
        if (stat(cover_path, &st) == 0 && st.st_size > 0 && st.st_size <= 512 * 1024) {
            cover_size = (uint32_t)st.st_size;
        }
    }

    int n_entries = 0;
    uint32_t total_sectors = 0;
    for (int i = 0; i < n_tracks; i++) {
        zip_entry_t *e = &entries[n_entries++];
        build_track_filename(e->name, sizeof(e->name), &tracks[i]);
        e->is_cover = false;
        e->track_num = tracks[i].number;
        e->lba = tracks[i].lba;
        e->sectors = tracks[i].length;
        e->size = WAV_HEADER_SIZE + tracks[i].length * ATAPI_CD_AUDIO_SECTOR_SIZE;
        total_sectors += tracks[i].length;
    }
    if (cover_size > 0) {
        zip_entry_t *e = &entries[n_entries++];
        strlcpy(e->name, "cover.jpg", sizeof(e->name));
        e->is_cover = true;
        e->size = cover_size;
    }
    free(tracks);

    /* Compute exact offsets and total Store-mode ZIP size up front */
    uint64_t offset = 0;
    uint64_t cd_size = 0;
    for (int i = 0; i < n_entries; i++) {
        size_t nlen = strlen(entries[i].name);
        entries[i].local_offset = (uint32_t)offset;
        offset += ZIP_LOCAL_HDR_LEN + nlen + entries[i].size + ZIP_DATA_DESC_LEN;
        cd_size += ZIP_CD_HDR_LEN + nlen;
    }
    uint32_t cd_offset = (uint32_t)offset;
    uint64_t total_zip_bytes = offset + cd_size + ZIP_EOCD_LEN;

    /* Archive filename: "<Artist> - <Album>.zip" */
    char clean_artist[64], clean_album[64], zip_name[RIP_NAME_MAX];
    sanitize_name(clean_artist, sizeof(clean_artist), artist, 56);
    sanitize_name(clean_album, sizeof(clean_album), album, 56);
    if (clean_artist[0] && clean_album[0]) {
        snprintf(zip_name, sizeof(zip_name), "%s - %s.zip", clean_artist, clean_album);
    } else if (clean_album[0]) {
        snprintf(zip_name, sizeof(zip_name), "%s.zip", clean_album);
    } else {
        strlcpy(zip_name, "Audio CD.zip", sizeof(zip_name));
    }

    ESP_LOGI(TAG, "Ripping disc (%d tracks, %"PRIu32" sectors, %.1f MiB) -> \"%s\"",
             n_tracks, total_sectors, (double)total_zip_bytes / 1048576.0, zip_name);

    int64_t t0 = esp_timer_get_time();
    uint32_t sectors_done = 0, read_errors = 0;
    update_progress(entries[0].track_num, 1, n_tracks, 0, total_sectors, t0, 0);

    esp_err_t err = send_http_headers(req, "application/zip", total_zip_bytes, zip_name);
    for (int i = 0; err == ESP_OK && i < n_entries; i++) {
        zip_entry_t *e = &entries[i];
        size_t nlen = strlen(e->name);

        uint8_t lfh[ZIP_LOCAL_HDR_LEN];
        memset(lfh, 0, sizeof(lfh));
        put_le32(lfh + 0, 0x04034B50);
        put_le16(lfh + 4, 20);
        put_le16(lfh + 6, ZIP_FLAGS_UTF8_DD);
        put_le16(lfh + 8, 0); /* STORE */
        put_le16(lfh + 12, ZIP_DOS_DATE);
        put_le16(lfh + 26, (uint16_t)nlen);

        err = send_all(req, lfh, sizeof(lfh));
        if (err == ESP_OK) {
            err = send_all(req, e->name, nlen);
        }
        if (err != ESP_OK) {
            break;
        }

        if (e->is_cover) {
            FILE *f = fopen(cover_path, "rb");
            uint32_t left = e->size;
            uint32_t crc = 0;
            while (err == ESP_OK && left > 0) {
                size_t chunk = MIN(left, (uint32_t)4096);
                size_t got = f ? fread(buf, 1, chunk, f) : 0;
                if (got < chunk) {
                    memset(buf + got, 0, chunk - got);
                }
                crc = esp_rom_crc32_le(crc, buf, chunk);
                err = send_all(req, buf, chunk);
                left -= (uint32_t)chunk;
            }
            if (f) {
                fclose(f);
            }
            e->crc32 = crc;
        } else {
            err = stream_track_wav(req, buf, e->lba, e->sectors, e->track_num, i + 1, n_tracks,
                                   &sectors_done, total_sectors, t0, &read_errors, &e->crc32);
        }
        if (err != ESP_OK) {
            break;
        }

        uint8_t dd[ZIP_DATA_DESC_LEN];
        put_le32(dd + 0, 0x08074B50);
        put_le32(dd + 4, e->crc32);
        put_le32(dd + 8, e->size);
        put_le32(dd + 12, e->size);
        err = send_all(req, dd, sizeof(dd));
    }

    /* Central Directory */
    for (int i = 0; err == ESP_OK && i < n_entries; i++) {
        zip_entry_t *e = &entries[i];
        size_t nlen = strlen(e->name);
        uint8_t cd[ZIP_CD_HDR_LEN];
        memset(cd, 0, sizeof(cd));
        put_le32(cd + 0, 0x02014B50);
        put_le16(cd + 4, 20);
        put_le16(cd + 6, 20);
        put_le16(cd + 8, ZIP_FLAGS_UTF8_DD);
        put_le16(cd + 10, 0); /* STORE */
        put_le16(cd + 14, ZIP_DOS_DATE);
        put_le32(cd + 16, e->crc32);
        put_le32(cd + 20, e->size);
        put_le32(cd + 24, e->size);
        put_le16(cd + 28, (uint16_t)nlen);
        put_le32(cd + 42, e->local_offset);
        err = send_all(req, cd, sizeof(cd));
        if (err == ESP_OK) {
            err = send_all(req, e->name, nlen);
        }
    }

    /* End of Central Directory */
    if (err == ESP_OK) {
        uint8_t eocd[ZIP_EOCD_LEN];
        memset(eocd, 0, sizeof(eocd));
        put_le32(eocd + 0, 0x06054B50);
        put_le16(eocd + 8, (uint16_t)n_entries);
        put_le16(eocd + 10, (uint16_t)n_entries);
        put_le32(eocd + 12, (uint32_t)cd_size);
        put_le32(eocd + 16, cd_offset);
        err = send_all(req, eocd, sizeof(eocd));
    }

    free(entries);
    int64_t ms = (esp_timer_get_time() - t0) / 1000;
    ESP_LOGI(TAG, "Disc rip %s in %lld ms (errors=%"PRIu32")",
             err == ESP_OK ? "complete" : s_cancel ? "cancelled" : "failed", ms, read_errors);
    return err;
}

static void rip_worker_task(void *arg)
{
    rip_job_t *job = (rip_job_t *)arg;
    uint8_t *buf = heap_caps_malloc(RIP_CHUNK_BYTES, MALLOC_CAP_SPIRAM);
    esp_err_t err = ESP_ERR_NO_MEM;
    if (buf) {
        err = job->whole_disc ? run_disc_rip(job->req, buf) : run_track_rip(job->req, job->track_num, buf);
        free(buf);
    } else {
        httpd_resp_send_err(job->req, HTTPD_500_INTERNAL_SERVER_ERROR, "Out of memory");
    }

    /* Always close the download socket cleanly (headers set Connection: close, or abort on error/cancel) */
    int fd = httpd_req_to_sockfd(job->req);
    if (fd >= 0) {
        httpd_sess_trigger_close(job->req->handle, fd);
    }
    httpd_req_async_handler_complete(job->req);

    player_rip_end();
    portENTER_CRITICAL(&s_spin);
    memset(&s_st, 0, sizeof(s_st));
    s_busy = false;
    s_cancel = false;
    portEXIT_CRITICAL(&s_spin);

    (void)err;
    free(job);
    vTaskDelete(NULL);
}

static esp_err_t start_rip_async(httpd_req_t *req, bool whole_disc, int track_num)
{
    portENTER_CRITICAL(&s_spin);
    bool already = s_busy;
    if (!already) {
        s_busy = true;
        s_cancel = false;
        memset(&s_st, 0, sizeof(s_st));
        s_st.active = true;
        s_st.whole_disc = whole_disc;
        s_st.track = track_num;
    }
    portEXIT_CRITICAL(&s_spin);

    if (already) {
        httpd_resp_set_status(req, "409 Conflict");
        httpd_resp_set_type(req, "text/plain");
        return httpd_resp_sendstr(req, "Another rip is already in progress\n");
    }

    if (!player_rip_begin()) {
        portENTER_CRITICAL(&s_spin);
        memset(&s_st, 0, sizeof(s_st));
        s_busy = false;
        portEXIT_CRITICAL(&s_spin);
        httpd_resp_set_status(req, "409 Conflict");
        httpd_resp_set_type(req, "text/plain");
        return httpd_resp_sendstr(req, "No disc loaded\n");
    }

    rip_job_t *job = malloc(sizeof(*job));
    httpd_req_t *async_req = NULL;
    if (!job || httpd_req_async_handler_begin(req, &async_req) != ESP_OK) {
        free(job);
        player_rip_end();
        portENTER_CRITICAL(&s_spin);
        memset(&s_st, 0, sizeof(s_st));
        s_busy = false;
        portEXIT_CRITICAL(&s_spin);
        return httpd_resp_send_err(req, HTTPD_500_INTERNAL_SERVER_ERROR, "Failed to start rip");
    }

    job->req = async_req;
    job->whole_disc = whole_disc;
    job->track_num = track_num;

    /* Internal stack (4 KB) so LittleFS cover.jpg reads are always cache-safe */
    if (xTaskCreate(rip_worker_task, "cd_rip", 4096, job, 5, NULL) != pdPASS) {
        httpd_req_async_handler_complete(async_req);
        free(job);
        player_rip_end();
        portENTER_CRITICAL(&s_spin);
        memset(&s_st, 0, sizeof(s_st));
        s_busy = false;
        portEXIT_CRITICAL(&s_spin);
        return ESP_FAIL;
    }
    return ESP_OK;
}

/* ------------------------------------------------------------------------ */
/* Public HTTP handlers & status                                            */
/* ------------------------------------------------------------------------ */

esp_err_t rip_track_handler(httpd_req_t *req)
{
    char query[64] = "", t[16] = "";
    httpd_req_get_url_query_str(req, query, sizeof(query));
    if (httpd_query_key_value(query, "t", t, sizeof(t)) != ESP_OK || atoi(t) <= 0) {
        return httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "Missing or invalid ?t=<track>");
    }
    return start_rip_async(req, false, atoi(t));
}

esp_err_t rip_disc_handler(httpd_req_t *req)
{
    return start_rip_async(req, true, 0);
}

void rip_cancel(void)
{
    s_cancel = true;
}

void rip_get_status(rip_status_t *out)
{
    portENTER_CRITICAL(&s_spin);
    *out = s_st;
    portEXIT_CRITICAL(&s_spin);
}
