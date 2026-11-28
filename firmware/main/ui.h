#pragma once
#include "esp_err.h"
#include "screen_protocol.h"

esp_err_t ui_init(void);
void ui_show_wifi_settings(void);

/* The screen worker holds the BSP display lock for these calls. */
void ui_job_show(const screen_view_t *view);
void ui_job_result(int version, bool ok, const char *url);
void ui_fall_detected(bool online);
void ui_fall_delivery_unknown(void);
