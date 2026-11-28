#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "views_logic.h"

static strokes_t s;

int main(void)
{
    assert(avatar_mood_from_state("", false) == AVATAR_SLEEPY);
    assert(avatar_mood_from_state("listening", false) == AVATAR_SLEEPY);
    assert(avatar_mood_from_state("", true) == AVATAR_IDLE);
    assert(avatar_mood_from_state("silent", true) == AVATAR_IDLE);
    assert(avatar_mood_from_state("listening", true) == AVATAR_LISTENING);
    assert(avatar_mood_from_state("thinking", true) == AVATAR_THINKING);
    assert(avatar_mood_from_state("speaking", true) == AVATAR_SPEAKING);

    char json[8192];
    strokes_clear(&s);
    assert(strokes_json(&s, json, sizeof(json)) == 0 && "empty signature serializes to nothing");

    for (int i = 0; i < 1000; ++i) {
        strokes_add(&s, i % 300, 50, i == 0);
    }
    assert(s.count <= STROKES_MAX && s.count >= 50);
    size_t n = strokes_json(&s, json, sizeof(json));
    assert(n > 0);
    cJSON *root = cJSON_Parse(json);
    assert(cJSON_IsArray(root) && cJSON_GetArraySize(root) == 1);
    cJSON *stroke = cJSON_GetArrayItem(root, 0);
    assert(cJSON_GetArraySize(stroke) == s.count);
    cJSON *p = cJSON_GetArrayItem(stroke, 1);
    assert(cJSON_GetArraySize(p) == 2 && cJSON_GetArrayItem(p, 0)->valueint - 0 >= 4);
    cJSON_Delete(root);

    strokes_clear(&s);
    strokes_add(&s, 10, 10, true);
    strokes_add(&s, 11, 11, false); /* too close: thinned */
    strokes_add(&s, 30, 10, false);
    strokes_add(&s, 100, 100, true); /* a second stroke */
    strokes_add(&s, 120, 100, false);
    assert(s.count == 4);
    strokes_json(&s, json, sizeof(json));
    assert(strcmp(json, "[[[10,10],[30,10]],[[100,100],[120,100]]]") == 0);
    assert(strokes_json(&s, json, 10) == 0 && "too small buffer fails cleanly");

    puts("PASS: views logic");
    return 0;
}
