#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "screen_protocol.h"

typedef struct {
    char app_id[33], channel[128], uid[65], agent_uid[65], agent_id[128];
} gb_session_t;

bool gb_api_configured(void);
const char *gb_voice_config_error(void);
esp_err_t gb_session_start(gb_session_t *session, bool *may_have_started);
esp_err_t gb_session_stop(void);
esp_err_t gb_get_screen(int since, screen_view_t *view, bool *changed);
esp_err_t gb_post_action(const char *action, const char *ref);
esp_err_t gb_post_signature(const char *id, const char *body, char *url, size_t capacity);
esp_err_t gb_post_photo(const char *ref, const uint8_t *jpeg, size_t len);
esp_err_t gb_post_fall(void);
