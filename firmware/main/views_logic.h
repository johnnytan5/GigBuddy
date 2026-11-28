#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef enum { AVATAR_SLEEPY, AVATAR_IDLE, AVATAR_LISTENING, AVATAR_THINKING, AVATAR_SPEAKING, AVATAR_ALERT } avatar_mood_t;

/* "" or no session -> sleepy; silent/"" in session -> idle; listening/thinking/speaking map 1:1. */
avatar_mood_t avatar_mood_from_state(const char *agent_state, bool session_active);

#define STROKES_MAX 400
#define STROKES_MIN_GAP 4

typedef struct {
    int16_t x[STROKES_MAX], y[STROKES_MAX];
    bool start[STROKES_MAX];
    int count;
} strokes_t;

void strokes_clear(strokes_t *s);
/* Adds a point unless it is closer than STROKES_MIN_GAP px to the previous one or the buffer is full. */
bool strokes_add(strokes_t *s, int x, int y, bool new_stroke);
/* [[[x,y],...],...]; returns length, or 0 when empty or cap too small. */
size_t strokes_json(const strokes_t *s, char *out, size_t cap);
