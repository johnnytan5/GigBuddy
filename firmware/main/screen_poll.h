#pragma once

#include <stdbool.h>

#include "screen_protocol.h"

/* Background task polling GET /screen: every 1 s while a session runs, else every 5 s. */
void screen_poll_start(void);
/* Called from the LVGL timer: copies the newest view if one arrived since the last call. */
bool screen_poll_take(screen_view_t *out);
/* Show a view immediately without the server (e.g. local fall alert). */
void screen_poll_inject(const screen_view_t *view);
