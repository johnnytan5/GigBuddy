#pragma once

#include "lvgl.h"
#include "views_logic.h"

/* "Buddy": an original teal blob mascot with a yellow hard hat, drawn from plain LVGL shapes. */
lv_obj_t *avatar_create(lv_obj_t *parent); /* 480x480, black (AMOLED) */
void avatar_set_mood(avatar_mood_t mood);  /* no-op when unchanged */
