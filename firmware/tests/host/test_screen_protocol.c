#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "screen_protocol.h"

int main(void)
{
    screen_view_t v;
    assert(screen_parse("{\"version\":7,\"view\":\"step\",\"data\":{\"n\":3,\"total\":8,\"title\":\"Open the unit\",\"detail\":\"Remove cover\"}}", &v));
    assert(v.kind == VIEW_STEP && v.version == 7 && v.n == 3 && v.total == 8);
    assert(strcmp(v.title, "Open the unit") == 0 && strcmp(v.detail, "Remove cover") == 0);

    assert(screen_parse("{\"version\":8,\"view\":\"approval\",\"data\":{\"id\":\"ap_1\",\"item\":\"Gas\",\"price_rm\":120}}", &v));
    assert(v.kind == VIEW_APPROVAL && strcmp(v.id, "ap_1") == 0 && v.price_rm == 120.0 && strcmp(v.item, "Gas") == 0);

    char json[2048] = "{\"version\":9,\"view\":\"agreement\",\"data\":{\"id\":\"ag_2\",\"total_rm\":270.5,\"lines\":[";
    for (int i = 0; i < 10; ++i) {
        strcat(json, i ? ",\"line\"" : "\"line\"");
    }
    strcat(json, "]}}");
    assert(screen_parse(json, &v));
    assert(v.kind == VIEW_AGREEMENT && v.line_count == 8 && v.total_rm == 270.5 && strcmp(v.lines[7], "line") == 0);

    char longtitle[512];
    snprintf(longtitle, sizeof(longtitle), "{\"version\":1,\"view\":\"step\",\"data\":{\"n\":1,\"total\":8,\"title\":\"%0300d\",\"detail\":\"\"}}", 0);
    assert(screen_parse(longtitle, &v));
    assert(strlen(v.title) == 64);

    assert(screen_parse("{\"version\":2,\"view\":\"qr\",\"data\":{\"url\":\"https://x/a/t.pdf\",\"caption\":\"Scan\"}}", &v));
    assert(v.kind == VIEW_QR && strcmp(v.url, "https://x/a/t.pdf") == 0 && strcmp(v.caption, "Scan") == 0);

    assert(screen_parse("{\"version\":3,\"view\":\"alert\",\"data\":{\"text\":\"Are you OK?\",\"seconds\":15}}", &v));
    assert(v.kind == VIEW_ALERT && v.seconds == 15 && strcmp(v.text, "Are you OK?") == 0);

    assert(screen_parse("{\"version\":10,\"view\":\"photo\",\"data\":{\"id\":\"ph_7\",\"kind\":\"old_part\",\"note\":\"capacitor 35uF\",\"capture\":true}}", &v));
    assert(v.kind == VIEW_PHOTO && strcmp(v.id, "ph_7") == 0 && strcmp(v.photo_kind, "old_part") == 0);
    assert(strcmp(v.note, "capacitor 35uF") == 0 && v.capture);
    assert(screen_parse("{\"version\":11,\"view\":\"photo\",\"data\":{\"id\":\"ph_8\",\"kind\":\"before\",\"note\":\"\",\"capture\":false}}", &v));
    assert(!v.capture);

    assert(screen_parse("{\"version\":4,\"view\":\"idle\",\"data\":{}}", &v) && v.kind == VIEW_IDLE);
    assert(screen_parse("{\"version\":5,\"view\":\"step\"}", &v) && v.kind == VIEW_STEP && v.title[0] == '\0');

    assert(!screen_parse("{\"version\":6,\"view\":\"dance\",\"data\":{}}", &v));
    assert(!screen_parse("{\"version\":-1,\"view\":\"idle\"}", &v));
    assert(!screen_parse("{\"version\":5,\"view\":\"approval\",\"data\":{\"id\":\"ap_1\",\"item\":\"Gas\"}}", &v));
    assert(!screen_parse("{\"version\":5,\"view\":\"agreement\",\"data\":{\"id\":\"ag_1/other\",\"lines\":[\"a\"],\"total_rm\":2}}", &v));
    assert(!screen_parse("{\"version\":5,\"view\":\"qr\",\"data\":{\"url\":\"bad\"}}", &v));
    assert(!screen_parse("not json", &v));
    assert(!screen_parse(NULL, &v));

    puts("PASS: screen protocol");
    return 0;
}
