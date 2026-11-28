#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "bot_station.h"
#include "esp_err.h"

/* HTTP client for the GigBuddy server device API under /device/{id} (X-Device-Key auth). */
esp_err_t gb_session_start(bot_station_conversation_t *out);
esp_err_t gb_session_stop(void);
bool gb_has_session(void);
esp_err_t gb_get_screen(int since, char *json, size_t cap, int *http_status);
esp_err_t gb_post_action(const char *action, const char *ref);
esp_err_t gb_post_sign(const char *agreement_id, const char *strokes_json, char *url, size_t cap);
esp_err_t gb_post_fall(void);
esp_err_t gb_post_photo(const char *ref, const uint8_t *jpeg, size_t len);
