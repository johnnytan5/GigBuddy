#include "screen_protocol.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"

static void copy_str(const cJSON *obj, const char *key, char *out, size_t cap)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(obj, key);
    snprintf(out, cap, "%s", cJSON_IsString(item) && item->valuestring ? item->valuestring : "");
}

static double get_num(const cJSON *obj, const char *key)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(obj, key);
    return cJSON_IsNumber(item) ? item->valuedouble : 0.0;
}

static const char *const VIEW_NAMES[] = {"idle", "step", "approval", "agreement", "qr", "alert", "photo"};

bool screen_parse(const char *json, screen_view_t *out)
{
    if (!json || !out) {
        return false;
    }
    cJSON *root = cJSON_Parse(json);
    const cJSON *view = root ? cJSON_GetObjectItemCaseSensitive(root, "view") : NULL;
    if (!cJSON_IsString(view)) {
        cJSON_Delete(root);
        return false;
    }
    int kind = -1;
    for (size_t i = 0; i < sizeof(VIEW_NAMES) / sizeof(VIEW_NAMES[0]); ++i) {
        if (strcmp(view->valuestring, VIEW_NAMES[i]) == 0) {
            kind = (int)i;
        }
    }
    if (kind < 0) {
        cJSON_Delete(root);
        return false;
    }
    memset(out, 0, sizeof(*out));
    out->kind = (view_kind_t)kind;
    out->version = (int)get_num(root, "version");
    const cJSON *data = cJSON_GetObjectItemCaseSensitive(root, "data");
    if (cJSON_IsObject(data)) {
        out->n = (int)get_num(data, "n");
        out->total = (int)get_num(data, "total");
        out->seconds = (int)get_num(data, "seconds");
        out->price_rm = get_num(data, "price_rm");
        out->total_rm = get_num(data, "total_rm");
        copy_str(data, "id", out->id, sizeof(out->id));
        copy_str(data, "title", out->title, sizeof(out->title));
        copy_str(data, "detail", out->detail, sizeof(out->detail));
        copy_str(data, "item", out->item, sizeof(out->item));
        copy_str(data, "url", out->url, sizeof(out->url));
        copy_str(data, "caption", out->caption, sizeof(out->caption));
        copy_str(data, "text", out->text, sizeof(out->text));
        copy_str(data, "kind", out->photo_kind, sizeof(out->photo_kind));
        copy_str(data, "note", out->note, sizeof(out->note));
        out->capture = cJSON_IsTrue(cJSON_GetObjectItemCaseSensitive(data, "capture"));
        const cJSON *lines = cJSON_GetObjectItemCaseSensitive(data, "lines");
        const cJSON *line;
        cJSON_ArrayForEach(line, lines) {
            if (out->line_count >= 8) {
                break;
            }
            if (cJSON_IsString(line)) {
                snprintf(out->lines[out->line_count++], sizeof(out->lines[0]), "%s", line->valuestring);
            }
        }
    }
    cJSON_Delete(root);
    return true;
}
