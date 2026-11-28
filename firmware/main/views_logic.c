#include "views_logic.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

avatar_mood_t avatar_mood_from_state(const char *agent_state, bool session_active)
{
    if (!session_active) {
        return AVATAR_SLEEPY;
    }
    if (!agent_state) {
        return AVATAR_IDLE;
    }
    if (strcmp(agent_state, "listening") == 0) {
        return AVATAR_LISTENING;
    }
    if (strcmp(agent_state, "thinking") == 0) {
        return AVATAR_THINKING;
    }
    if (strcmp(agent_state, "speaking") == 0) {
        return AVATAR_SPEAKING;
    }
    return AVATAR_IDLE;
}

void strokes_clear(strokes_t *s)
{
    s->count = 0;
}

bool strokes_add(strokes_t *s, int x, int y, bool new_stroke)
{
    if (s->count >= STROKES_MAX) {
        return false;
    }
    bool start = new_stroke || s->count == 0;
    if (!start) {
        int dx = x - s->x[s->count - 1], dy = y - s->y[s->count - 1];
        if (dx * dx + dy * dy < STROKES_MIN_GAP * STROKES_MIN_GAP) {
            return false;
        }
    }
    s->x[s->count] = (int16_t)x;
    s->y[s->count] = (int16_t)y;
    s->start[s->count] = start;
    s->count++;
    return true;
}

size_t strokes_json(const strokes_t *s, char *out, size_t cap)
{
    if (s->count == 0 || cap < 3) {
        return 0;
    }
    size_t used = 0;
    out[used++] = '[';
    for (int i = 0; i < s->count; ++i) {
        bool end_prev = s->start[i] && i > 0;
        int n = snprintf(out + used, cap - used, "%s%s[%d,%d]", end_prev ? "]," : "", s->start[i] ? "[" : ",",
                         s->x[i], s->y[i]);
        if (n < 0 || (size_t)n >= cap - used) {
            return 0;
        }
        used += (size_t)n;
    }
    if (used + 3 > cap) {
        return 0;
    }
    out[used++] = ']';
    out[used++] = ']';
    out[used] = '\0';
    return used;
}
