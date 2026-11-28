#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "cJSON.h"
#include "signature.h"

int main(void)
{
    signature_t s = {0};
    assert(!signature_add(&s, -1, 100, true) && !signature_body(&s));
    assert(signature_add(&s, 1, 2, true));
    assert(!signature_add(&s, 2, 2, false) && !signature_body(&s));
    assert(signature_add(&s, 5, 2, false));
    for (int i = 0; i < 1000; ++i)
        signature_add(&s, i % 480, (i / 480) * 10, i % 480 == 0);
    assert(s.count < 260);
    while (s.count < 400) assert(signature_add(&s, 479, 479, true));
    assert(!signature_add(&s, 100, 100, true));
    char *body = signature_body(&s);
    cJSON *json = cJSON_ParseWithOpts(body, NULL, true);
    cJSON *strokes = cJSON_GetObjectItem(json, "strokes");
    assert(cJSON_GetArraySize(strokes) > 3);
    cJSON *stroke;
    size_t points = 0;
    cJSON_ArrayForEach(stroke, strokes) points += cJSON_GetArraySize(stroke);
    assert(points == s.count);
    cJSON_Delete(json);
    free(body);
    puts("PASS: signature bounds, thinning, separate strokes and serialized point limit");
}
