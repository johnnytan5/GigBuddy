#pragma once

#include <stdbool.h>

#include "app_state.h"
#include "lvgl.h"

/* Full-screen GigBuddy layer above the stock UI: the avatar when idle, else the server's current view. */
void views_init(lv_obj_t *screen, void (*on_avatar_tap)(void));
/* Call from the LVGL refresh timer (display already locked). visible=false shows the stock UI underneath. */
void views_tick(const app_snapshot_t *state, bool visible);
