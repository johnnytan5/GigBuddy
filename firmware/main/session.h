#pragma once
#include <stdbool.h>
#include "esp_err.h"

esp_err_t session_init(void);
void session_request(bool start);
bool session_requested(void);
