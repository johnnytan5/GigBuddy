#include "views.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "avatar.h"
#include "camera.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "gigbuddy_client.h"
#include "screen_poll.h"
#include "views_logic.h"

#define TAG "VIEWS"
#define W 480
#define CONTENT_W 440 /* 480x480 rounded-square panel (BSP_LCD_H_RES), 20 px side margins */
#define SIG_W 300
#define SIG_H 120
#define PEEK_MS 30000

#define C_TEXT 0xFFFFFF
#define C_MUTED 0x9FB3C8
#define C_ACCENT 0xFFC93C
#define C_GREEN 0x2BB673
#define C_RED 0xE5484D
#define C_BTN 0x2A2F3A

typedef enum { JOB_ACTION, JOB_SIGN, JOB_PHOTO } job_kind_t;
typedef struct {
    job_kind_t kind;
    char action[12];
    char ref[24];
    char *json; /* JOB_SIGN: heap strokes JSON, freed by the worker */
} job_t;

static lv_obj_t *overlay, *avatar, *panel, *hint, *sign_btn, *canvas, *countdown;
static lv_draw_buf_t *sig_buf;
static lv_timer_t *countdown_timer;
static void (*avatar_tap_cb)(void);
static screen_view_t cur = {.kind = VIEW_IDLE};
static strokes_t strokes;
static QueueHandle_t jobs;
static uint32_t peek_until;
static int seconds_left;
static char last_shot[24]; /* photo ref already captured, so a repeated view does not shoot twice */

/* ---------- worker: HTTP off the LVGL thread ---------- */

static void worker(void *arg)
{
    (void)arg;
    job_t job;
    for (;;) {
        if (xQueueReceive(jobs, &job, portMAX_DELAY) != pdTRUE) {
            continue;
        }
        if (job.kind == JOB_ACTION) {
            esp_err_t r = gb_post_action(job.action, job.ref);
            ESP_LOGI(TAG, "action %s %s: %s", job.action, job.ref, esp_err_to_name(r));
        } else if (job.kind == JOB_PHOTO) {
            const uint8_t *jpeg = NULL;
            size_t len = 0;
            esp_err_t r = camera_snap_jpeg(&jpeg, &len);
            if (r == ESP_OK) {
                r = gb_post_photo(job.ref, jpeg, len);
            }
            ESP_LOGI(TAG, "photo %s: %s", job.ref, esp_err_to_name(r));
        } else {
            char url[200];
            esp_err_t r = gb_post_sign(job.ref, job.json, url, sizeof(url));
            ESP_LOGI(TAG, "sign %s: %s", job.ref, esp_err_to_name(r));
            free(job.json);
        }
    }
}

static void enqueue(job_kind_t kind, const char *action, const char *ref, char *json)
{
    job_t job = {.kind = kind, .json = json};
    snprintf(job.action, sizeof(job.action), "%s", action ? action : "");
    snprintf(job.ref, sizeof(job.ref), "%s", ref ? ref : "");
    if (xQueueSend(jobs, &job, 0) != pdTRUE) {
        ESP_LOGW(TAG, "job queue full, dropped %s", job.action);
        free(json);
    }
}

/* ---------- widgets ---------- */

static lv_obj_t *text(lv_obj_t *parent, const char *s, const lv_font_t *font, uint32_t color, int y)
{
    lv_obj_t *l = lv_label_create(parent);
    lv_label_set_text(l, s);
    lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_WRAP);
    lv_obj_set_width(l, CONTENT_W);
    lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_set_style_text_font(l, font, 0);
    lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
    lv_obj_align(l, LV_ALIGN_TOP_MID, 0, y);
    return l;
}

static lv_obj_t *button(lv_obj_t *parent, const char *label, uint32_t color, int w, int h,
                        lv_align_t align, int x, int y, lv_event_cb_t cb)
{
    lv_obj_t *b = lv_button_create(parent);
    lv_obj_set_size(b, w, h);
    lv_obj_set_style_radius(b, h / 2, 0);
    lv_obj_set_style_bg_color(b, lv_color_hex(color), 0);
    lv_obj_set_style_shadow_width(b, 0, 0);
    lv_obj_align(b, align, x, y);
    lv_obj_add_event_cb(b, cb, LV_EVENT_CLICKED, NULL);
    lv_obj_t *l = lv_label_create(b);
    lv_label_set_text(l, label);
    lv_obj_set_style_text_font(l, &lv_font_montserrat_20, 0);
    lv_obj_center(l);
    return b;
}

static void disable_children(lv_obj_t *parent)
{
    for (uint32_t i = 0; i < lv_obj_get_child_count(parent); ++i) {
        lv_obj_t *c = lv_obj_get_child(parent, (int32_t)i);
        if (lv_obj_check_type(c, &lv_button_class)) {
            lv_obj_add_state(c, LV_STATE_DISABLED);
        }
    }
}

/* ---------- event handlers ---------- */

static void on_approve(lv_event_t *e)
{
    disable_children(panel);
    enqueue(JOB_ACTION, "approve", cur.id, NULL);
    (void)e;
}

static void on_reject(lv_event_t *e)
{
    disable_children(panel);
    enqueue(JOB_ACTION, "reject", cur.id, NULL);
    (void)e;
}

static void on_fall_ok(lv_event_t *e)
{
    (void)e;
    enqueue(JOB_ACTION, "fall_ok", "", NULL);
    cur.kind = VIEW_IDLE; /* go back to the avatar right away; the server confirms on the next poll */
    lv_obj_add_flag(panel, LV_OBJ_FLAG_HIDDEN);
}

static const char *photo_label(const char *kind)
{
    static const char *const map[][2] = {{"before", "BEFORE"}, {"after", "AFTER"}, {"old_part", "OLD PART"},
                                         {"new_part", "NEW PART"}, {"damage", "DAMAGE"}, {"reading", "READING"}};
    for (size_t i = 0; i < sizeof(map) / sizeof(map[0]); ++i) {
        if (strcmp(kind, map[i][0]) == 0) {
            return map[i][1];
        }
    }
    return "PHOTO";
}

static void shoot(void)
{
    if (strcmp(last_shot, cur.id) == 0) {
        return;
    }
    snprintf(last_shot, sizeof(last_shot), "%s", cur.id);
    disable_children(panel);
    enqueue(JOB_PHOTO, "photo", cur.id, NULL);
}

static void on_snap(lv_event_t *e)
{
    (void)e;
    shoot();
}

static void clear_signature(void)
{
    strokes_clear(&strokes);
    if (canvas) {
        lv_canvas_fill_bg(canvas, lv_color_hex(0x15181F), LV_OPA_COVER);
    }
    if (sign_btn) {
        lv_obj_add_state(sign_btn, LV_STATE_DISABLED);
    }
}

static void on_clear(lv_event_t *e)
{
    (void)e;
    clear_signature();
}

static void on_sign(lv_event_t *e)
{
    (void)e;
    char *json = malloc(STROKES_MAX * 12 + 16);
    if (!json || !strokes_json(&strokes, json, STROKES_MAX * 12 + 16)) {
        free(json);
        return;
    }
    disable_children(panel);
    enqueue(JOB_SIGN, "sign", cur.id, json);
}

static void on_draw(lv_event_t *e)
{
    lv_event_code_t code = lv_event_get_code(e);
    lv_point_t p;
    lv_indev_get_point(lv_indev_active(), &p);
    lv_area_t a;
    lv_obj_get_coords(canvas, &a);
    int x = LV_CLAMP(0, p.x - a.x1, SIG_W - 1), y = LV_CLAMP(0, p.y - a.y1, SIG_H - 1);
    bool start = code == LV_EVENT_PRESSED;
    int prev = strokes.count - 1;
    if (!strokes_add(&strokes, x, y, start) || start || prev < 0) {
        return;
    }
    lv_layer_t layer;
    lv_canvas_init_layer(canvas, &layer);
    lv_draw_line_dsc_t d;
    lv_draw_line_dsc_init(&d);
    d.color = lv_color_white();
    d.width = 4;
    d.round_start = d.round_end = 1;
    d.p1.x = strokes.x[prev];
    d.p1.y = strokes.y[prev];
    d.p2.x = x;
    d.p2.y = y;
    lv_draw_line(&layer, &d);
    lv_canvas_finish_layer(canvas, &layer);
    if (strokes.count >= 2) {
        lv_obj_remove_state(sign_btn, LV_STATE_DISABLED);
    }
}

static void on_countdown(lv_timer_t *t)
{
    (void)t;
    if (seconds_left > 0 && countdown) {
        lv_label_set_text_fmt(countdown, "%d", --seconds_left);
    }
}

static void on_overlay(lv_event_t *e)
{
    lv_event_code_t code = lv_event_get_code(e);
    if (code == LV_EVENT_LONG_PRESSED) {
        peek_until = lv_tick_get() + PEEK_MS; /* show the stock UI (Wi-Fi, brightness) for a while */
    } else if (code == LV_EVENT_SHORT_CLICKED && cur.kind == VIEW_IDLE && avatar_tap_cb) {
        avatar_tap_cb();
    }
}

/* ---------- rendering ---------- */

static void render(void)
{
    if (countdown_timer) {
        lv_timer_delete(countdown_timer);
        countdown_timer = NULL;
    }
    lv_obj_clean(panel);
    sign_btn = canvas = countdown = NULL;
    lv_obj_set_style_bg_opa(panel, LV_OPA_COVER, 0);
    lv_obj_set_style_bg_color(panel, lv_color_black(), 0);
    lv_obj_set_flag(panel, LV_OBJ_FLAG_HIDDEN, cur.kind == VIEW_IDLE);
    char buf[64];
    switch (cur.kind) {
    case VIEW_IDLE:
        break;
    case VIEW_STEP:
        snprintf(buf, sizeof(buf), "STEP %d / %d", cur.n, cur.total);
        text(panel, buf, &lv_font_montserrat_28, C_ACCENT, 80);
        text(panel, cur.title, &lv_font_montserrat_28, C_TEXT, 130);
        text(panel, cur.detail, &lv_font_montserrat_20, C_MUTED, 200);
        break;
    case VIEW_APPROVAL:
        text(panel, "EXTRA WORK", &lv_font_montserrat_20, C_ACCENT, 80);
        text(panel, cur.item, &lv_font_montserrat_28, C_TEXT, 120);
        snprintf(buf, sizeof(buf), "RM %.2f", cur.price_rm);
        text(panel, buf, &lv_font_montserrat_40, C_TEXT, 200);
        button(panel, "Approve", C_GREEN, 150, 80, LV_ALIGN_BOTTOM_MID, -82, -90, on_approve);
        button(panel, "Reject", C_RED, 150, 80, LV_ALIGN_BOTTOM_MID, 82, -90, on_reject);
        break;
    case VIEW_AGREEMENT: {
        int y = 52;
        for (int i = 0; i < cur.line_count; ++i, y += 20) {
            text(panel, cur.lines[i], LV_FONT_DEFAULT, C_TEXT, y);
        }
        snprintf(buf, sizeof(buf), "Total RM %.2f", cur.total_rm);
        text(panel, buf, &lv_font_montserrat_20, C_ACCENT, y + 4);
        canvas = lv_canvas_create(panel);
        lv_canvas_set_draw_buf(canvas, sig_buf);
        lv_obj_align(canvas, LV_ALIGN_TOP_MID, 0, LV_MAX(y + 36, 236));
        lv_obj_add_flag(canvas, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_add_event_cb(canvas, on_draw, LV_EVENT_PRESSED, NULL);
        lv_obj_add_event_cb(canvas, on_draw, LV_EVENT_PRESSING, NULL);
        lv_obj_t *sig_hint = lv_label_create(panel);
        lv_label_set_text(sig_hint, "Customer: sign above");
        lv_obj_set_style_text_color(sig_hint, lv_color_hex(C_MUTED), 0);
        lv_obj_align_to(sig_hint, canvas, LV_ALIGN_OUT_BOTTOM_MID, 0, 4);
        button(panel, "Clear", C_BTN, 120, 60, LV_ALIGN_BOTTOM_MID, -70, -30, on_clear);
        sign_btn = button(panel, "Sign", C_GREEN, 120, 60, LV_ALIGN_BOTTOM_MID, 70, -30, on_sign);
        clear_signature();
        break;
    }
    case VIEW_QR: {
        lv_obj_t *card = lv_obj_create(panel);
        lv_obj_set_size(card, 300, 300);
        lv_obj_set_style_radius(card, 24, 0);
        lv_obj_set_style_bg_color(card, lv_color_white(), 0);
        lv_obj_set_style_border_width(card, 0, 0);
        lv_obj_remove_flag(card, LV_OBJ_FLAG_SCROLLABLE);
        lv_obj_align(card, LV_ALIGN_CENTER, 0, -20);
        lv_obj_t *qr = lv_qrcode_create(card);
        lv_qrcode_set_size(qr, 260);
        lv_qrcode_set_dark_color(qr, lv_color_black());
        lv_qrcode_set_light_color(qr, lv_color_white());
        lv_qrcode_update(qr, cur.url, strlen(cur.url));
        lv_obj_center(qr);
        text(panel, cur.caption, &lv_font_montserrat_20, C_TEXT, 400);
        break;
    }
    case VIEW_PHOTO:
        text(panel, "PHOTO", &lv_font_montserrat_20, C_MUTED, 70);
        text(panel, photo_label(cur.photo_kind), &lv_font_montserrat_40, C_ACCENT, 110);
        text(panel, cur.note, &lv_font_montserrat_28, C_TEXT, 175);
        text(panel, "Point the camera, then tap Snap", LV_FONT_DEFAULT, C_MUTED, 260);
        button(panel, LV_SYMBOL_IMAGE " Snap", C_GREEN, 200, 90, LV_ALIGN_BOTTOM_MID, 0, -80, on_snap);
        if (cur.capture) {
            shoot();
        }
        break;
    case VIEW_ALERT:
        lv_obj_set_style_bg_opa(panel, LV_OPA_TRANSP, 0); /* alarmed Buddy stays visible behind */
        text(panel, cur.text, &lv_font_montserrat_28, C_TEXT, 50);
        if (cur.seconds > 0) {
            seconds_left = cur.seconds;
            countdown = text(panel, "", &lv_font_montserrat_40, C_ACCENT, 380);
            lv_label_set_text_fmt(countdown, "%d", seconds_left);
            countdown_timer = lv_timer_create(on_countdown, 1000, NULL);
        }
        lv_obj_add_flag(panel, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_add_event_cb(panel, on_fall_ok, LV_EVENT_CLICKED, NULL);
        break;
    }
    if (cur.kind != VIEW_ALERT) {
        lv_obj_remove_flag(panel, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_remove_event_cb(panel, on_fall_ok);
    }
}

void views_init(lv_obj_t *screen, void (*on_avatar_tap)(void))
{
    avatar_tap_cb = on_avatar_tap;
    jobs = xQueueCreate(8, sizeof(job_t));
    xTaskCreate(worker, "gb_worker", 6144, NULL, 3, NULL);
    sig_buf = lv_draw_buf_create(SIG_W, SIG_H, LV_COLOR_FORMAT_RGB565, 0);

    overlay = lv_obj_create(screen);
    lv_obj_remove_style_all(overlay);
    lv_obj_set_size(overlay, W, W);
    lv_obj_set_style_bg_color(overlay, lv_color_black(), 0);
    lv_obj_set_style_bg_opa(overlay, LV_OPA_COVER, 0);
    lv_obj_remove_flag(overlay, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(overlay, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_event_cb(overlay, on_overlay, LV_EVENT_SHORT_CLICKED, NULL);
    lv_obj_add_event_cb(overlay, on_overlay, LV_EVENT_LONG_PRESSED, NULL);
    avatar = avatar_create(overlay);
    lv_obj_remove_flag(avatar, LV_OBJ_FLAG_CLICKABLE); /* taps fall through to the overlay */

    hint = lv_label_create(overlay);
    lv_obj_set_style_text_color(hint, lv_color_hex(C_MUTED), 0);
    lv_obj_set_style_text_font(hint, &lv_font_montserrat_20, 0);
    lv_obj_align(hint, LV_ALIGN_BOTTOM_MID, 0, -46);

    panel = lv_obj_create(overlay);
    lv_obj_remove_style_all(panel);
    lv_obj_set_size(panel, W, W);
    lv_obj_remove_flag(panel, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(panel, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(overlay, LV_OBJ_FLAG_HIDDEN);
}

void views_tick(const app_snapshot_t *state, bool visible)
{
    if (!overlay) {
        return;
    }
    screen_view_t next;
    if (screen_poll_take(&next)) {
        bool same = next.kind == cur.kind && strcmp(next.id, cur.id) == 0 && next.n == cur.n &&
                    strcmp(next.url, cur.url) == 0 && strcmp(next.text, cur.text) == 0 && next.kind != VIEW_IDLE;
        cur = next;
        if (same && cur.kind == VIEW_PHOTO && cur.capture) {
            shoot();
        }
        if (!same) {
            render(); /* re-rendering an identical view would wipe a half-drawn signature */
        }
    }
    bool show = visible && (int32_t)(peek_until - lv_tick_get()) <= 0;
    lv_obj_set_flag(overlay, LV_OBJ_FLAG_HIDDEN, !show);
    if (!show) {
        return;
    }
    bool running = state->phase == APP_RUNNING;
    avatar_set_mood(cur.kind == VIEW_ALERT ? AVATAR_ALERT : avatar_mood_from_state(state->agent_state, running));
    const char *h = running ? "" :
                    (state->phase == APP_STARTING || state->phase == APP_CONNECTING) ? "Waking up..." :
                    state->phase == APP_ERROR ? "Tap to retry" : "Tap me to start";
    if (strcmp(lv_label_get_text(hint), h) != 0) {
        lv_label_set_text(hint, h);
    }
    lv_obj_set_flag(hint, LV_OBJ_FLAG_HIDDEN, cur.kind != VIEW_IDLE);
}
