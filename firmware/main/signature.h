#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    int16_t x, y;
    bool start;
} signature_point_t;

typedef struct {
    signature_point_t points[400];
    size_t count;
    bool has_ink;
} signature_t;

bool signature_add(signature_t *s, int x, int y, bool new_stroke);
/* The caller owns the returned POST body. */
char *signature_body(const signature_t *s);
