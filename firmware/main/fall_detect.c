#include "fall_detect.h"

#include <math.h>

#ifdef ESP_PLATFORM
#include "sdkconfig.h"
#endif
/* Kconfig values are milli-g / ms; the host build uses these defaults. */
#ifndef CONFIG_GIGBUDDY_FALL_FREEFALL_MG
#define CONFIG_GIGBUDDY_FALL_FREEFALL_MG 400
#define CONFIG_GIGBUDDY_FALL_FREEFALL_MS 80
#define CONFIG_GIGBUDDY_FALL_IMPACT_MG 2500
#define CONFIG_GIGBUDDY_FALL_IMPACT_WINDOW_MS 1000
#define CONFIG_GIGBUDDY_FALL_STILL_TOL_MG 150
#define CONFIG_GIGBUDDY_FALL_STILL_MS 2000
#endif

enum { ARMED, FREEFALL, WAIT_IMPACT, SETTLE, STILL };

fall_config_t fall_config_default(void)
{
    return (fall_config_t){
        .freefall_g = CONFIG_GIGBUDDY_FALL_FREEFALL_MG / 1000.0f,
        .freefall_ms = CONFIG_GIGBUDDY_FALL_FREEFALL_MS,
        .impact_g = CONFIG_GIGBUDDY_FALL_IMPACT_MG / 1000.0f,
        .impact_window_ms = CONFIG_GIGBUDDY_FALL_IMPACT_WINDOW_MS,
        .settle_ms = 500, /* ponytail: fixed bounce window, move to Kconfig if tuning needs it */
        .still_tol_g = CONFIG_GIGBUDDY_FALL_STILL_TOL_MG / 1000.0f,
        .still_ms = CONFIG_GIGBUDDY_FALL_STILL_MS,
    };
}

void fall_detect_init(fall_detector_t *d, fall_config_t cfg)
{
    d->cfg = cfg;
    d->state = ARMED;
    d->t_mark = 0;
}

static void go(fall_detector_t *d, int state, int64_t t)
{
    d->state = state;
    d->t_mark = t;
}

bool fall_detect_feed(fall_detector_t *d, float ax, float ay, float az, int64_t t)
{
    const fall_config_t *c = &d->cfg;
    float g = sqrtf(ax * ax + ay * ay + az * az);
    int64_t elapsed = t - d->t_mark;
    switch (d->state) {
    case ARMED:
        if (g < c->freefall_g) {
            go(d, FREEFALL, t);
        }
        break;
    case FREEFALL:
        if (g >= c->freefall_g) {
            if (elapsed < c->freefall_ms) {
                go(d, ARMED, t);
            } else if (g > c->impact_g) {
                go(d, SETTLE, t); /* the impact sample itself ends the free-fall */
            } else {
                go(d, WAIT_IMPACT, t);
            }
        }
        break;
    case WAIT_IMPACT:
        if (elapsed > c->impact_window_ms) {
            go(d, ARMED, t);
        } else if (g > c->impact_g) {
            go(d, SETTLE, t);
        }
        break;
    case SETTLE:
        if (elapsed >= c->settle_ms) {
            go(d, STILL, t);
        }
        break;
    case STILL:
        if (fabsf(g - 1.0f) > c->still_tol_g) {
            go(d, ARMED, t); /* moving again: they got up */
        } else if (elapsed >= c->still_ms) {
            go(d, ARMED, t);
            return true;
        }
        break;
    }
    return false;
}
