#include <assert.h>
#include <stdio.h>

#include "fall_detect.h"

#define DT 20

static fall_detector_t d;
static int64_t t;
static int falls;

static void feed(float g, int ms)
{
    for (int i = 0; i < ms / DT; ++i, t += DT) {
        /* put the magnitude on one axis; the detector only uses |a| */
        falls += fall_detect_feed(&d, 0.0f, 0.0f, g, t) ? 1 : 0;
    }
}

static void reset(void)
{
    fall_detect_init(&d, fall_config_default());
    t = 0;
    falls = 0;
}

static void fall_trace(void)
{
    feed(1.0f, 1000);
    feed(0.2f, 200);
    feed(3.5f, DT);
    feed(1.0f, 3000);
}

int main(void)
{
    reset();
    feed(1.0f, 5000);
    assert(falls == 0 && "steady 1 g is not a fall");

    reset();
    fall_trace();
    assert(falls == 1 && "free-fall, impact, stillness is one fall");

    reset();
    feed(1.0f, 1000);
    feed(0.2f, 200);
    feed(3.5f, DT);
    feed(1.0f, 800);
    feed(1.6f, 100);
    feed(1.0f, 3000);
    assert(falls == 0 && "moving after impact means they got up");

    reset();
    feed(1.0f, 1000);
    feed(3.5f, DT);
    feed(1.0f, 3000);
    assert(falls == 0 && "a bump without free-fall is not a fall");

    reset();
    feed(1.0f, 1000);
    feed(0.2f, 40);
    feed(3.5f, DT);
    feed(1.0f, 3000);
    assert(falls == 0 && "a 40 ms dip is too short for free-fall");

    reset();
    feed(1.0f, 1000);
    feed(0.2f, 200);
    feed(1.0f, 3000);
    assert(falls == 0 && "free-fall with no impact is not reported");

    reset();
    feed(0.2f, 200);
    feed(1.0f, d.cfg.impact_window_ms + DT);
    feed(3.5f, DT);
    feed(1.0f, 3000);
    assert(falls == 0 && "an impact after the window is too late");

    reset();
    fall_trace();
    fall_trace();
    assert(falls == 2 && "detector re-arms after a fall");

    puts("PASS: fall detector");
    return 0;
}
