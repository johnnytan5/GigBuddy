#pragma once
#include <stdbool.h>
#include "esp_err.h"

typedef enum { GB_APPROVE, GB_REJECT, GB_SIGN, GB_FALL_OK, GB_PHOTO } gb_input_t;

esp_err_t screen_poll_start(void);
void screen_poll_after_fall(void);
/* Takes ownership of signature_json only if successfully queued. */
bool screen_submit(gb_input_t type, int version, const char *id, char *signature_json);
