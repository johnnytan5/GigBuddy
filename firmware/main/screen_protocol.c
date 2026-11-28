#include "screen_protocol.h"

#include <ctype.h>
#include <limits.h>
#include <math.h>
#include <string.h>

#include "cJSON.h"

static void copy_text(const char *src, char *out, size_t cap)
{
    size_t n = strlen(src);
    if (n >= cap) {
        n = cap - 1;
        while (n && ((unsigned char)src[n] & 0xC0) == 0x80) --n;
    }
    memcpy(out, src, n);
    out[n] = 0;
}

static void copy_str(const cJSON *obj, const char *key, char *out, size_t cap)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(obj, key);
    copy_text(cJSON_IsString(item) ? item->valuestring : "", out, cap);
}

static int get_int(const cJSON *obj, const char *key)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(obj, key);
    return cJSON_IsNumber(item) ? item->valueint : 0;
}

static bool price(const cJSON *data, const char *key, double *out)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(data, key);
    if (!cJSON_IsNumber(item) || !isfinite(item->valuedouble) || item->valuedouble < 0) return false;
    *out = item->valuedouble;
    return true;
}

static bool ref_id(const cJSON *data, const char *prefix, char *out, size_t cap)
{
    const cJSON *item = cJSON_GetObjectItemCaseSensitive(data, "id");
    if (!cJSON_IsString(item)) return false;
    const char *s = item->valuestring;
    size_t n = strlen(prefix);
    if (strncmp(s, prefix, n) != 0 || !s[n] || strlen(s) >= cap) return false;
    for (const char *p = s + n; *p; ++p)
        if (!isdigit((unsigned char)*p)) return false;
    strcpy(out, s);
    return true;
}

static const char *const VIEW_NAMES[] = {"idle", "step", "approval", "agreement", "qr", "alert", "photo"};

bool screen_parse(const char *json, screen_view_t *out)
{
    if (!json || !out) {
        return false;
    }
    cJSON *root = cJSON_ParseWithOpts(json, NULL, true);
    const cJSON *view = root ? cJSON_GetObjectItemCaseSensitive(root, "view") : NULL;
    const cJSON *version = cJSON_GetObjectItemCaseSensitive(root, "version");
    if (!cJSON_IsString(view) || !cJSON_IsNumber(version) || version->valuedouble < 0 ||
        version->valuedouble > INT_MAX || version->valuedouble != version->valueint) {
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
    out->version = version->valueint;
    const cJSON *data = cJSON_GetObjectItemCaseSensitive(root, "data");
    bool valid = true;
    if (kind == VIEW_PHOTO) valid = ref_id(data, "ph_", out->id, sizeof(out->id));
    if (kind == VIEW_APPROVAL)
        valid = ref_id(data, "ap_", out->id, sizeof(out->id)) && price(data, "price_rm", &out->price_rm);
    if (kind == VIEW_AGREEMENT)
        valid = ref_id(data, "ag_", out->id, sizeof(out->id)) && price(data, "total_rm", &out->total_rm);
    if (cJSON_IsObject(data)) {
        out->n = get_int(data, "n");
        out->total = get_int(data, "total");
        out->seconds = get_int(data, "seconds");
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
                copy_text(line->valuestring, out->lines[out->line_count++], sizeof(out->lines[0]));
            }
        }
    }
    if (kind == VIEW_APPROVAL) valid = valid && out->item[0];
    if (kind == VIEW_AGREEMENT) valid = valid && out->line_count > 0;
    if (kind == VIEW_QR) {
        const cJSON *url = cJSON_GetObjectItemCaseSensitive(data, "url");
        valid = cJSON_IsString(url) && strlen(url->valuestring) < sizeof(out->url) &&
                strncmp(out->url, "https://", 8) == 0 && out->url[8];
    }
    cJSON_Delete(root);
    return valid;
}
