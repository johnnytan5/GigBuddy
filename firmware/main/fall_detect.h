#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    float freefall_g;     /* |a| below this counts as free-fall */
    float impact_g;       /* |a| above this after free-fall counts as impact */
    float still_tol_g;    /* stillness = |a| within 1 g +/- this */
    int freefall_ms;      /* minimum free-fall duration */
    int impact_window_ms; /* impact must follow free-fall within this */
    int settle_ms;        /* ignore bounces right after impact */
    int still_ms;         /* stillness needed before reporting */
} fall_config_t;

typedef struct {
    fall_config_t cfg;
    int state;
    int64_t t_mark;
} fall_detector_t;

fall_config_t fall_config_default(void);
void fall_detect_init(fall_detector_t *d, fall_config_t cfg);
/* Feed one accelerometer sample in g. Returns true exactly once per detected fall, then re-arms. */
bool fall_detect_feed(fall_detector_t *d, float ax, float ay, float az, int64_t t_ms);
