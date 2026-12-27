/* C11 contact replay on the native launcher, without Python, GPIO or a speaker.
 * Compile with studio/ui.c. These are abstract switch terminals only. */
#include "../studio/ui.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static UiConfig config = {
    {RESOURCES, MUSIC, RADIO, SETTINGS}, 4, 0, 0, 1,
    {"RESOURCES", "MUSIC", "RADIO", "SETTINGS"}
};
static UiState state;
static UiContactFilter panel;
static UiData data;
static uint8_t pixels[UI_SIZE * UI_SIZE], before[UI_SIZE * UI_SIZE];

/* A platform with a supported reader would supply repeated complete samples
 * and a monotonic millisecond clock. Drawing can continue between presses. */
static int tick(unsigned terminals, uint32_t now_ms) {
    int result = ui_sample_contacts(&state, &config, &panel, terminals, now_ms);
    ui_draw(pixels, &state, &config, &data);
    return result;
}

static void press(unsigned terminals) {
    static uint32_t ms;
    int changes = 0;
    for (int i = 0; i < 16; ++i) {
        unsigned snapshot = (i < 6) ? 0 : terminals;
        int result = tick(snapshot, ms);
        assert(result != GIVE_DISPLAY_TO_SPEAKER);
        if (result != UI_NO_EVENT) ++changes;
        ms += 5;
    }
    assert(changes == 1);
}

int main(void) {
    data.controls = CONTROL_ADAPTER;
    data.usage[0] = 15;
    data.usage[1] = 62;
    data.usage[2] = 38;
    press(UI_OUTER_BOTTOM | UI_OUTER_MIDDLE); /* right */
    assert(state.cursor == MUSIC);
    press(UI_OUTER_BOTTOM | UI_INNER_BOTTOM); /* down */
    assert(state.cursor == SETTINGS);
    press(UI_OUTER_BOTTOM | UI_INNER_TOP);    /* up */
    assert(state.cursor == MUSIC);
    press(UI_OUTER_BOTTOM | UI_INNER_MIDDLE); /* left */
    assert(state.cursor == RESOURCES);
    press(UI_OUTER_BOTTOM | UI_OUTER_TOP);    /* click */
    assert(state.opened);
    memcpy(before, pixels, sizeof pixels);
    data.usage[0] = 93;
    ui_draw(pixels, &state, &config, &data);
    assert(memcmp(before, pixels, sizeof pixels) != 0);
    press(UI_B_LEFT | UI_B_RIGHT);
    assert(!state.opened);
    puts("Six simulated closures and a live data change reached the C launcher.");
    return 0;
}
