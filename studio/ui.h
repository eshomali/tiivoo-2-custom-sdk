/* Portable 128-pixel launcher, C11. No platform I/O, allocation, or OS calls.
 * The host owns settings, time, telemetry, audio and a 128x128 byte buffer.
 * Render into that buffer, then map each index through the 16-color palette.
 * Call only on the UI thread. Remap cursor by app ID after editing the order. */
#ifndef TIIVOO_UI_H
#define TIIVOO_UI_H
#include <stdint.h>
#ifdef _WIN32
#define UI_API __declspec(dllexport)
#else
#define UI_API
#endif
#ifdef __cplusplus
extern "C" {
#endif

enum { RESOURCES, MUSIC, RADIO, SETTINGS, APP_COUNT };
enum { PREV = 1, NEXT, SELECT, BACK, HOME, UP, DOWN };
enum { REDRAW = 0, SAVE_CONFIG = 1, GIVE_DISPLAY_TO_SPEAKER = 2 };
enum { NO_DATA, IDLE, WORKING, WAITING, FINISHED, STOPPED, FAILED };
enum { BG, CARD, EDGE, WHITE, SECONDARY, ACCENT, SKY, GOLD, CORAL, LILAC,
       TRACK, SHADOW, LIME, DEEP, FAINT, BLACK };
enum { UI_THEME_COUNT = 5, UI_SIZE = 128, UI_UNKNOWN = 255 };
enum { CONTROL_STANDARD=0, CONTROL_ADAPTER=2 };

/* Symbolic switch terminals, component side up, sockets above the controls.
 * These bits are not GPIOs, connector numbers, voltages or HID usage IDs. */
enum {
    UI_INNER_TOP=1u, UI_INNER_MIDDLE=2u, UI_INNER_BOTTOM=4u,
    UI_OUTER_TOP=8u, UI_OUTER_MIDDLE=16u, UI_OUTER_BOTTOM=32u,
    UI_B_LEFT=64u, UI_B_RIGHT=128u, UI_CONTACTS_UNKNOWN=255u
};
enum { UI_NO_EVENT=-1 };
typedef struct {
    uint32_t since_ms;
    unsigned terminals;
    uint8_t seen, ready;
} UiContactFilter;

typedef struct {
    uint8_t order[4], count, theme, list, view;
    char labels[4][10]; /* Uppercase ASCII, up to nine characters each */
} UiConfig;
typedef struct {
    uint8_t cursor, opened, option;
} UiState;
typedef struct {
    uint8_t usage[3], activity[2], source, volume, hour, minute, connected;
    char limits[4][6]; /* Codex 5h and 7d remaining, then Claude 5h and 7d */
    uint8_t controls; /* CONTROL_* changes instructions, never the transport. */
} UiData;

UI_API int ui_event(UiState *s, UiConfig *c, int event);
/* Optional candidate contact model. Zero-initialize one filter per input.
 * Sample the complete snapshot repeatedly, including stable releases (0).
 * Returns UI_NO_EVENT, REDRAW or SAVE_CONFIG. Does no I/O. */
UI_API int ui_sample_contacts(UiState *s, UiConfig *c, UiContactFilter *filter,
                              unsigned terminals, uint32_t now_ms);
UI_API void ui_draw(uint8_t *pixels, const UiState *s, const UiConfig *c, const UiData *d);
UI_API unsigned ui_abi(void);
#ifdef __cplusplus
}
#endif
#endif
