#pragma once

#include <stdbool.h>

typedef enum { VIEW_IDLE, VIEW_STEP, VIEW_APPROVAL, VIEW_AGREEMENT, VIEW_QR, VIEW_ALERT, VIEW_PHOTO } view_kind_t;

typedef struct {
    int version;
    view_kind_t kind;
    int n, total, seconds;
    char id[24], title[65], detail[257], item[97], url[193], caption[65], text[129];
    char lines[8][65];
    int line_count;
    double price_rm, total_rm;
    char photo_kind[16], note[97];
    bool capture; /* photo view: shoot now without waiting for a tap */
} screen_view_t;

/* Parse the server's screen JSON. Display text is bounded. Action IDs, amounts and receipt URLs must be valid. */
bool screen_parse(const char *json, screen_view_t *out);
