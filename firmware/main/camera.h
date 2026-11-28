#pragma once

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

/* One JPEG snapshot from the left-slot camera board. *jpeg points into a buffer owned by this module,
 * valid until the next call. Only call from one task (the views worker). */
esp_err_t camera_snap_jpeg(const uint8_t **jpeg, size_t *len);
