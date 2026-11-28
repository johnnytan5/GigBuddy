#include "signature.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

bool signature_add(signature_t *s, int x, int y, bool new_stroke)
{
    if (x < 0 || x >= 480 || y < 0 || y >= 480 ||
        s->count == sizeof(s->points) / sizeof(s->points[0])) return false;
    new_stroke = new_stroke || !s->count;
    if (!new_stroke) {
        const signature_point_t *last = &s->points[s->count - 1];
        int dx = x - last->x, dy = y - last->y;
        if (dx * dx + dy * dy < 16) return false;
        s->has_ink = true;
    }
    s->points[s->count++] = (signature_point_t){ .x = x, .y = y, .start = new_stroke };
    return true;
}

char *signature_body(const signature_t *s)
{
    if (!s->has_ink) return NULL;
    /* A point needs at most 12 bytes including a stroke break: ],[[479,479] */
    size_t cap = 20 + 12 * s->count;
    char *json = malloc(cap);
    if (!json) return NULL;
    size_t used = (size_t)snprintf(json, cap, "{\"strokes\":[[");
    for (size_t i = 0; i < s->count; ++i) {
        const signature_point_t *p = &s->points[i];
        const char *separator = i == 0 ? "" : p->start ? "],[" : ",";
        int n = snprintf(json + used, cap - used, "%s[%d,%d]", separator, p->x, p->y);
        if (n < 0 || (size_t)n >= cap - used) {
            free(json);
            return NULL;
        }
        used += (size_t)n;
    }
    strcpy(json + used, "]]}");
    return json;
}
