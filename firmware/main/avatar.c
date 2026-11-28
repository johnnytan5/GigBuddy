#include "avatar.h"

#include <stdlib.h>

#define TEAL 0x2EC4B6
#define TEAL_DARK 0x1A9E92
#define CORAL 0xFF6B6B
#define HAT 0xFFC93C
#define HAT_DARK 0xE0A800
#define CHEEK 0xFF8FA3
#define INK 0x1B1B2F

#define EYE_W 70
#define EYE_H 84

static lv_obj_t *root, *rig, *body, *hat, *eyes[2], *pupils[2], *cheeks[2], *smile, *mouth, *dots[3], *zzz;
static avatar_mood_t mood = (avatar_mood_t)-1;
static lv_timer_t *blink_timer, *drift_timer;

static lv_obj_t *blob(lv_obj_t *parent, int w, int h, uint32_t color, int radius)
{
    lv_obj_t *o = lv_obj_create(parent);
    lv_obj_remove_style_all(o);
    lv_obj_set_size(o, w, h);
    lv_obj_set_style_radius(o, radius, 0);
    lv_obj_set_style_bg_color(o, lv_color_hex(color), 0);
    lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
    lv_obj_remove_flag(o, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    return o;
}

/* --- animation exec callbacks --- */
static void set_scale(void *o, int32_t v) { lv_obj_set_style_transform_scale_y(o, v, 0); lv_obj_set_style_transform_scale_x(o, 512 - v, 0); }
static void set_squash(void *o, int32_t v) { set_scale(o, v); } /* separate cb: lv_anim keys on var+cb */
static void set_ty(void *o, int32_t v) { lv_obj_set_style_translate_y(o, v, 0); }
static void set_tx(void *o, int32_t v) { lv_obj_set_style_translate_x(o, v, 0); }
static void set_h(void *o, int32_t v) { lv_obj_set_height(o, v); }
static void set_opa(void *o, int32_t v) { lv_obj_set_style_opa(o, (lv_opa_t)v, 0); }

static void anim(void *var, lv_anim_exec_xcb_t cb, int32_t from, int32_t to, uint32_t ms, uint32_t delay, bool loop)
{
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, var);
    lv_anim_set_exec_cb(&a, cb);
    lv_anim_set_values(&a, from, to);
    lv_anim_set_duration(&a, ms);
    lv_anim_set_reverse_duration(&a, ms);
    lv_anim_set_delay(&a, delay);
    lv_anim_set_path_cb(&a, lv_anim_path_ease_in_out);
    if (loop) {
        lv_anim_set_repeat_count(&a, LV_ANIM_REPEAT_INFINITE);
    }
    lv_anim_start(&a);
}

static void stop_all(void)
{
    lv_anim_delete(rig, NULL);
    lv_anim_delete(body, NULL);
    lv_anim_delete(hat, NULL);
    lv_anim_delete(mouth, NULL);
    lv_anim_delete(zzz, NULL);
    for (int i = 0; i < 3; ++i) {
        lv_anim_delete(dots[i], NULL);
    }
    lv_obj_set_style_translate_x(rig, 0, 0);
    lv_obj_set_style_translate_y(rig, 0, 0);
    lv_obj_set_style_translate_y(hat, 0, 0);
    lv_obj_set_style_transform_rotation(hat, 0, 0);
}

static void set_eyes(int h, int pupil_dx, int pupil_dy, int pupil_size)
{
    for (int i = 0; i < 2; ++i) {
        lv_anim_delete(eyes[i], NULL);
        lv_obj_set_height(eyes[i], h);
        lv_obj_set_size(pupils[i], pupil_size, pupil_size);
        lv_obj_align(pupils[i], LV_ALIGN_CENTER, pupil_dx, pupil_dy);
        lv_obj_set_flag(pupils[i], LV_OBJ_FLAG_HIDDEN, h < 20);
    }
}

static void blink(lv_timer_t *t)
{
    if (mood != AVATAR_SLEEPY) {
        for (int i = 0; i < 2; ++i) {
            lv_anim_t a;
            lv_anim_init(&a);
            lv_anim_set_var(&a, eyes[i]);
            lv_anim_set_exec_cb(&a, set_h);
            lv_anim_set_values(&a, lv_obj_get_height(eyes[i]), 8);
            lv_anim_set_duration(&a, 60);
            lv_anim_set_reverse_duration(&a, 60);
            lv_anim_start(&a);
        }
    }
    lv_timer_set_period(t, 3000 + (uint32_t)(rand() % 3000));
}

static void drift(lv_timer_t *t)
{
    (void)t;
    /* ponytail: drift timer is the only burn-in guard */
    lv_obj_align(rig, LV_ALIGN_CENTER, (rand() % 17) - 8, (rand() % 17) - 8);
}

static void squash(void)
{
    anim(rig, set_squash, 256, 220, 75, 0, false); /* reverse brings it back to 256 */
}

lv_obj_t *avatar_create(lv_obj_t *parent)
{
    root = lv_obj_create(parent);
    lv_obj_remove_style_all(root);
    lv_obj_set_size(root, 480, 480);
    lv_obj_set_style_bg_color(root, lv_color_black(), 0);
    lv_obj_set_style_bg_opa(root, LV_OPA_COVER, 0);
    lv_obj_remove_flag(root, LV_OBJ_FLAG_SCROLLABLE);

    rig = lv_obj_create(root); /* everything that moves together */
    lv_obj_remove_style_all(rig);
    lv_obj_set_size(rig, 300, 360);
    lv_obj_align(rig, LV_ALIGN_CENTER, 0, 0);
    lv_obj_remove_flag(rig, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_transform_pivot_x(rig, 150, 0);
    lv_obj_set_style_transform_pivot_y(rig, 340, 0);

    body = blob(rig, 260, 240, TEAL, 120);
    lv_obj_set_style_border_width(body, 6, 0);
    lv_obj_set_style_border_color(body, lv_color_hex(TEAL_DARK), 0);
    lv_obj_align(body, LV_ALIGN_BOTTOM_MID, 0, -20);
    lv_obj_set_style_transform_pivot_x(body, 130, 0);
    lv_obj_set_style_transform_pivot_y(body, 240, 0); /* squash from the feet */

    hat = lv_obj_create(rig);
    lv_obj_remove_style_all(hat);
    lv_obj_set_size(hat, 220, 100);
    lv_obj_align_to(hat, body, LV_ALIGN_OUT_TOP_MID, 0, 34);
    lv_obj_set_style_transform_pivot_x(hat, 110, 0);
    lv_obj_set_style_transform_pivot_y(hat, 100, 0);
    lv_obj_remove_flag(hat, LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE);
    lv_obj_t *dome = blob(hat, 160, 90, HAT, 80);
    lv_obj_align(dome, LV_ALIGN_TOP_MID, 0, 0);
    lv_obj_t *ridge = blob(dome, 18, 90, HAT_DARK, 9);
    lv_obj_align(ridge, LV_ALIGN_TOP_MID, 0, 0);
    lv_obj_t *brim = blob(hat, 220, 22, HAT_DARK, 11);
    lv_obj_align(brim, LV_ALIGN_BOTTOM_MID, 0, 0);

    for (int i = 0; i < 2; ++i) {
        int x = i ? 50 : -50;
        eyes[i] = blob(body, EYE_W, EYE_H, 0xFFFFFF, LV_RADIUS_CIRCLE);
        lv_obj_align(eyes[i], LV_ALIGN_CENTER, x, -20);
        pupils[i] = blob(eyes[i], 34, 34, INK, LV_RADIUS_CIRCLE);
        lv_obj_align(pupils[i], LV_ALIGN_CENTER, 0, 6);
        lv_obj_t *shine = blob(pupils[i], 10, 10, 0xFFFFFF, LV_RADIUS_CIRCLE);
        lv_obj_align(shine, LV_ALIGN_TOP_RIGHT, -5, 5);
        cheeks[i] = blob(body, 36, 20, CHEEK, LV_RADIUS_CIRCLE);
        lv_obj_set_style_bg_opa(cheeks[i], LV_OPA_40, 0);
        lv_obj_align(cheeks[i], LV_ALIGN_CENTER, i ? 88 : -88, 30);
    }

    smile = lv_arc_create(body);
    lv_obj_set_size(smile, 70, 70);
    lv_arc_set_bg_angles(smile, 30, 150);
    lv_arc_set_angles(smile, 30, 150);
    lv_obj_set_style_arc_opa(smile, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_arc_color(smile, lv_color_hex(INK), LV_PART_INDICATOR);
    lv_obj_set_style_arc_width(smile, 7, LV_PART_INDICATOR);
    lv_obj_set_style_arc_rounded(smile, true, LV_PART_INDICATOR);
    lv_obj_remove_style(smile, NULL, LV_PART_KNOB);
    lv_obj_remove_flag(smile, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_align(smile, LV_ALIGN_CENTER, 0, 22);

    mouth = blob(body, 44, 10, INK, 14);
    lv_obj_align(mouth, LV_ALIGN_CENTER, 0, 62);
    lv_obj_add_flag(mouth, LV_OBJ_FLAG_HIDDEN);

    for (int i = 0; i < 3; ++i) {
        dots[i] = blob(rig, 16, 16, 0xFFFFFF, LV_RADIUS_CIRCLE);
        lv_obj_align(dots[i], LV_ALIGN_TOP_RIGHT, -10 - i * 26, 4 + i * 6);
        lv_obj_add_flag(dots[i], LV_OBJ_FLAG_HIDDEN);
    }
    zzz = lv_label_create(rig);
    lv_label_set_text(zzz, "z z");
    lv_obj_set_style_text_font(zzz, &lv_font_montserrat_28, 0);
    lv_obj_set_style_text_color(zzz, lv_color_hex(0x9FB3C8), 0);
    lv_obj_align(zzz, LV_ALIGN_TOP_RIGHT, -10, 10);
    lv_obj_add_flag(zzz, LV_OBJ_FLAG_HIDDEN);

    blink_timer = lv_timer_create(blink, 4000, NULL);
    drift_timer = lv_timer_create(drift, 60000, NULL);
    avatar_set_mood(AVATAR_SLEEPY);
    return root;
}

void avatar_set_mood(avatar_mood_t next)
{
    if (next == mood || !root) {
        return;
    }
    mood = next;
    stop_all();
    lv_obj_set_style_bg_color(body, lv_color_hex(next == AVATAR_ALERT ? CORAL : TEAL), 0);
    lv_obj_add_flag(mouth, LV_OBJ_FLAG_HIDDEN);
    lv_obj_remove_flag(smile, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(zzz, LV_OBJ_FLAG_HIDDEN);
    for (int i = 0; i < 3; ++i) {
        lv_obj_add_flag(dots[i], LV_OBJ_FLAG_HIDDEN);
    }
    switch (next) {
    case AVATAR_SLEEPY:
        set_eyes(10, 0, 0, 34);
        lv_obj_set_style_translate_y(hat, 10, 0);
        lv_obj_remove_flag(zzz, LV_OBJ_FLAG_HIDDEN);
        anim(zzz, set_ty, 0, -24, 1400, 0, true);
        anim(body, set_scale, 256, 248, 2200, 0, true); /* slow sleepy breathing */
        return; /* no squash when dozing off */
    case AVATAR_IDLE:
        set_eyes(EYE_H, 0, 6, 34);
        anim(body, set_scale, 256, 250, 1000, 0, true);
        break;
    case AVATAR_LISTENING:
        set_eyes(EYE_H + 8, 0, 0, 36);
        anim(rig, set_ty, 0, -18, 180, 0, true);
        break;
    case AVATAR_THINKING:
        set_eyes(EYE_H, 12, -18, 30);
        lv_obj_set_style_transform_rotation(hat, 80, 0); /* 8.0 degrees */
        for (int i = 0; i < 3; ++i) {
            lv_obj_remove_flag(dots[i], LV_OBJ_FLAG_HIDDEN);
            anim(dots[i], set_opa, LV_OPA_20, LV_OPA_COVER, 400, (uint32_t)i * 200, true);
        }
        break;
    case AVATAR_SPEAKING:
        set_eyes(EYE_H, 0, 4, 34);
        lv_obj_add_flag(smile, LV_OBJ_FLAG_HIDDEN);
        lv_obj_remove_flag(mouth, LV_OBJ_FLAG_HIDDEN);
        anim(mouth, set_h, 10, 34, 150, 0, true);
        anim(rig, set_ty, 0, -5, 300, 0, true);
        break;
    case AVATAR_ALERT:
        set_eyes(EYE_H + 10, 0, 0, 20);
        lv_obj_set_style_translate_y(hat, -20, 0);
        anim(rig, set_tx, -6, 6, 60, 0, true);
        break;
    }
    squash();
}
