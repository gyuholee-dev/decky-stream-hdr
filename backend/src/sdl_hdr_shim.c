/*
 * StreamHDR injection library.
 *
 * Steam's Linux streaming client asks SDL3 whether the display has HDR enabled
 * (SDL.display.HDR_enabled). Under X11 SDL always answers "no", so the client
 * requests an SDR stream. Preloading this library makes that query answer "yes".
 *
 * The client asks the same of its window (SDL.window.HDR_enabled) when the
 * stream settings change during a stream, such as the performance overlay. A "no"
 * there makes it rebuild the renderer in SDR, so that query answers "yes" too.
 * Every other property lookup is forwarded to the real SDL.
 *
 * It also sets the paper white of the renderer. Under X11 SDL leaves the window property
 * SDL.window.SDR_white_level at 1.0 (80 nits), which draws the whole stream about three times
 * darker than the host sends it. The wanted paper white, in nits, is read from the file
 * paper_white in the plugin data folder just before the renderer is created.
 *
 * SDL reads that property only when the renderer is created. The value of the first renderer of
 * the stream is kept for every later one, and a change during the stream is not applied here:
 * the plugin applies it as a brightness factor of the color table (see look.py), because the
 * renderer's color scale does not reach the screen with some displays and video paths.
 *
 * With STREAMHDR_NO_HDR set, none of the above is done.
 *
 * While the file render_pause exists and names a living process, the stream is held still behind a Steam
 * menu: nothing is drawn, silence is played and no input is handed to the client. The client itself keeps
 * running, because a stopped one loses its connection.
 *
 * The gamut and range of the video textures the client creates, such as "BT.2020 HDR", are
 * written to the file host_gamut in the plugin data folder, for the plugin's panel.
 *
 * Frame generation (LSFG-VK): when its configuration file changes, the layer asks the
 * program to rebuild its swapchain and reads the file again only then. The streaming
 * client does not, which leaves frame generation off until the next stream. So when
 * the file changes, vsync is switched over for a moment to make SDL rebuild it.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

/* Pin dlsym to an old glibc version so the library also loads inside the Steam
 * runtime container, which ships an older glibc. Required. */
__asm__(".symver dlsym, dlsym@GLIBC_2.2.5");

typedef uint32_t SDL_PropertiesID;
typedef bool (*GetBooleanPropertyFunction)(SDL_PropertiesID, const char *, bool);

/* False when the library is only loaded for frame generation. */
static bool hdr_wanted(void) {
    return getenv("STREAMHDR_NO_HDR") == NULL;
}

bool SDL_GetBooleanProperty(SDL_PropertiesID properties, const char *name, bool default_value) {
    if (name && hdr_wanted() && (strcmp(name, "SDL.display.HDR_enabled") == 0 || strcmp(name, "SDL.window.HDR_enabled") == 0)) return true;

    static GetBooleanPropertyFunction real_get_boolean_property = NULL;
    if (!real_get_boolean_property)
        real_get_boolean_property = (GetBooleanPropertyFunction)dlsym(RTLD_NEXT, "SDL_GetBooleanProperty");

    return real_get_boolean_property ? real_get_boolean_property(properties, name, default_value) : default_value;
}


#define SDL_REFERENCE_WHITE_NITS 80.0f /* SDL counts white levels in units of 80 nits */
#define PAPER_WHITE_DEFAULT_NITS 200.0f
#define PAPER_WHITE_MIN_NITS 80.0f
#define PAPER_WHITE_MAX_NITS 480.0f

typedef struct SDL_Window SDL_Window;
typedef struct SDL_Renderer SDL_Renderer;
typedef bool (*SetFloatPropertyFunction)(SDL_PropertiesID, const char *, float);
typedef SDL_PropertiesID (*GetWindowPropertiesFunction)(SDL_Window *);
typedef void *(*GetPointerPropertyFunction)(SDL_PropertiesID, const char *, void *);
typedef SDL_Renderer *(*CreateRendererFunction)(SDL_Window *, const char *);
typedef SDL_Renderer *(*CreateRendererWithPropertiesFunction)(SDL_PropertiesID);

/* The paper white saved by the plugin in nits, or 0 when the file is missing or invalid. */
static float saved_paper_white_nits(void) {
    const char *home = getenv("HOME");
    if (!home) return 0.0f;
    char path[512];
    snprintf(path, sizeof path, "%s/.local/share/decky-stream-hdr/paper_white", home);
    FILE *file = fopen(path, "r");
    if (!file) return 0.0f;
    float nits = 0.0f;
    int read = fscanf(file, "%f", &nits);
    fclose(file);
    if (read != 1 || nits < PAPER_WHITE_MIN_NITS || nits > PAPER_WHITE_MAX_NITS) return 0.0f;
    return nits;
}

/* The paper white every renderer of this stream is created with. */
static float created_nits = 0.0f;

static void apply_paper_white(SDL_Window *window) {
    if (!window || !hdr_wanted()) return;
    GetWindowPropertiesFunction get_window_properties = (GetWindowPropertiesFunction)dlsym(RTLD_NEXT, "SDL_GetWindowProperties");
    SetFloatPropertyFunction set_float_property = (SetFloatPropertyFunction)dlsym(RTLD_NEXT, "SDL_SetFloatProperty");
    if (!get_window_properties || !set_float_property) return;
    if (created_nits <= 0.0f) { /* the first renderer of this stream decides; later ones keep it */
        created_nits = saved_paper_white_nits();
        if (created_nits <= 0.0f) created_nits = PAPER_WHITE_DEFAULT_NITS;
    }
    set_float_property(get_window_properties(window), "SDL.window.SDR_white_level", created_nits / SDL_REFERENCE_WHITE_NITS);
}

SDL_Renderer *SDL_CreateRenderer(SDL_Window *window, const char *name) {
    apply_paper_white(window);
    CreateRendererFunction real = (CreateRendererFunction)dlsym(RTLD_NEXT, "SDL_CreateRenderer");
    return real ? real(window, name) : NULL;
}

SDL_Renderer *SDL_CreateRendererWithProperties(SDL_PropertiesID props) {
    GetPointerPropertyFunction get_pointer_property = (GetPointerPropertyFunction)dlsym(RTLD_NEXT, "SDL_GetPointerProperty");
    if (get_pointer_property) apply_paper_white((SDL_Window *)get_pointer_property(props, "SDL.renderer.create.window", NULL));
    CreateRendererWithPropertiesFunction real = (CreateRendererWithPropertiesFunction)dlsym(RTLD_NEXT, "SDL_CreateRendererWithProperties");
    return real ? real(props) : NULL;
}

#define FRAMES_BETWEEN_CHECKS 15 /* about a tenth of a second at 144 Hz */

typedef long long (*GetNumberPropertyFunction)(SDL_PropertiesID, const char *, long long);
typedef bool (*RenderPresentFunction)(SDL_Renderer *);

#define FRAMES_VSYNC_SWITCHED 30

typedef bool (*SetRenderVSyncFunction)(SDL_Renderer *, int);
typedef bool (*GetRenderVSyncFunction)(SDL_Renderer *, int *);

/* Where LSFG-VK reads its configuration from. */
static bool lsfg_config_time(struct timespec *modified) {
    char path[512];
    const char *given = getenv("LSFGVK_CONFIG");  /* LSFG-VK 2 */
    if (!given) given = getenv("LSFG_CONFIG");  /* LSFG-VK 1 */
    if (!given) {
        const char *home = getenv("HOME");
        if (!home) return false;
        snprintf(path, sizeof path, "%s/.config/lsfg-vk/conf.toml", home);
        given = path;
    }
    struct stat info;
    if (stat(given, &info) != 0) return false;
    *modified = info.st_mtim;
    return true;
}

/* Called for every frame. After the configuration changed, vsync is set the other way and back, which
 * makes SDL rebuild the swapchain; LSFG-VK then reads the file again. */
static void follow_lsfg_config(SDL_Renderer *renderer, unsigned int frame) {
    static SetRenderVSyncFunction set_vsync = NULL;
    static GetRenderVSyncFunction get_vsync = NULL;
    static struct timespec seen;
    static int frames_to_restore = 0, vsync = 0;
    if (!getenv("STREAMHDR_LSFG")) return;  /* set by the wrapper when frame generation is on */
    if (!set_vsync) set_vsync = (SetRenderVSyncFunction)dlsym(RTLD_NEXT, "SDL_SetRenderVSync");
    if (!get_vsync) get_vsync = (GetRenderVSyncFunction)dlsym(RTLD_NEXT, "SDL_GetRenderVSync");
    if (!set_vsync || !get_vsync) return;
    if (frames_to_restore > 0) {
        if (--frames_to_restore == 0) set_vsync(renderer, vsync);
        return;
    }
    if (frame % FRAMES_BETWEEN_CHECKS != 0) return;

    struct timespec modified;
    if (!lsfg_config_time(&modified)) return;
    bool changed = seen.tv_sec != 0 && (modified.tv_sec != seen.tv_sec || modified.tv_nsec != seen.tv_nsec);
    seen = modified;
    if (changed && get_vsync(renderer, &vsync) && set_vsync(renderer, vsync == 0 ? 1 : 0))
        frames_to_restore = FRAMES_VSYNC_SWITCHED;
}

/* True while the plugin holds the stream still. A file left by a plugin that was killed does not count. */
static bool paused(void) {
    const char *home = getenv("HOME");
    if (!home) return false;
    char path[512];
    snprintf(path, sizeof path, "%s/.local/share/decky-stream-hdr/render_pause", home);
    FILE *file = fopen(path, "r");
    if (!file) return false;
    int pid = 0;
    int read = fscanf(file, "%d", &pid);
    fclose(file);
    return read == 1 && pid > 0 && (kill(pid, 0) == 0 || errno == EPERM);
}

typedef bool (*RenderTextureFunction)(SDL_Renderer *, void *, const void *, const void *);

bool SDL_RenderTexture(SDL_Renderer *renderer, void *texture, const void *source, const void *destination) {
    static RenderTextureFunction real = NULL;
    if (!real) real = (RenderTextureFunction)dlsym(RTLD_NEXT, "SDL_RenderTexture");
    if (paused()) return true;
    return real ? real(renderer, texture, source, destination) : false;
}

typedef bool (*PutAudioStreamDataFunction)(void *, const void *, int);

/* Silence goes out in place of the stream's sound, so that the audio keeps its timing. */
bool SDL_PutAudioStreamData(void *stream, const void *data, int length) {
    static PutAudioStreamDataFunction real = NULL;
    static const unsigned char silence[4096];
    if (!real) real = (PutAudioStreamDataFunction)dlsym(RTLD_NEXT, "SDL_PutAudioStreamData");
    if (!real) return false;
    if (!paused()) return real(stream, data, length);
    for (int left = length; left > 0; left -= (int)sizeof silence)
        if (!real(stream, silence, left < (int)sizeof silence ? left : (int)sizeof silence)) return false;
    return true;
}

typedef int (*HidReadTimeoutFunction)(void *, unsigned char *, size_t, int);

/* The client reads the controller itself. Reports are still read, so none pile up, but not handed on. */
int SDL_hid_read_timeout(void *device, unsigned char *data, size_t length, int milliseconds) {
    static HidReadTimeoutFunction real = NULL;
    if (!real) real = (HidReadTimeoutFunction)dlsym(RTLD_NEXT, "SDL_hid_read_timeout");
    if (!real) return -1;
    int bytes = real(device, data, length, milliseconds);
    return bytes > 0 && paused() ? 0 : bytes;
}

#define AXIS_AT_REST 8000  /* about the usual dead zone of a stick */

/* Key, mouse, joystick, gamepad and touch input is swallowed. Letting go (key up, button up, finger lifted, a
 * stick or hat back in the middle) is handed on, so that nothing held while the freeze began stays held.
 * Devices coming and going are not input. */
static bool swallowed(void *event) {
    unsigned char *bytes = event;
    uint32_t type = *(uint32_t *)event;
    if (type == 0x600 || type == 0x650) {  /* joystick and gamepad axis: the value is at byte 24 */
        int16_t value;
        memcpy(&value, bytes + 24, sizeof value);
        if (value <= -AXIS_AT_REST || value >= AXIS_AT_REST) return true;
        value = 0;
        memcpy(bytes + 24, &value, sizeof value);
        return false;
    }
    if (type == 0x602) return bytes[21] != 0;  /* joystick hat: 0 is centered */
    return type == 0x300 || type == 0x302 || type == 0x303        /* key down, text */
        || type == 0x400 || type == 0x401 || type == 0x403        /* mouse motion, button down, wheel */
        || type == 0x601 || type == 0x603 || type == 0x651        /* joystick ball and button down, gamepad button down */
        || type == 0x656 || type == 0x657 || type == 0x659        /* gamepad touchpad, sensor */
        || type == 0x700 || type == 0x702;                        /* finger down, motion */
}

typedef bool (*PollEventFunction)(void *);

bool SDL_PollEvent(void *event) {
    static PollEventFunction real = NULL;
    if (!real) real = (PollEventFunction)dlsym(RTLD_NEXT, "SDL_PollEvent");
    if (!real) return false;
    while (real(event)) {
        if (!event || !paused() || !swallowed(event)) return true;
    }
    return false;
}

bool SDL_RenderPresent(SDL_Renderer *renderer) {
    static RenderPresentFunction real = NULL;
    if (!real) real = (RenderPresentFunction)dlsym(RTLD_NEXT, "SDL_RenderPresent");
    if (paused()) {
        static RenderPresentFunction flush = NULL;
        if (!flush) flush = (RenderPresentFunction)dlsym(RTLD_NEXT, "SDL_FlushRenderer");
        if (flush) flush(renderer);
        struct timespec frame_time = {0, 16000000};  /* in place of the wait for vsync */
        nanosleep(&frame_time, NULL);
        return true;
    }
    bool presented = real ? real(renderer) : false;
    static unsigned int frames = 0;
    follow_lsfg_config(renderer, frames++);
    return presented;
}

typedef SDL_PropertiesID (*GetTexturePropertiesFunction)(void *);
typedef void *(*CreateTextureWithPropertiesFunction)(SDL_Renderer *, SDL_PropertiesID);

/* Fields of an SDL_Colorspace value. */
#define COLORSPACE_TYPE(value) (((value) >> 28) & 0x0F)
#define COLORSPACE_PRIMARIES(value) (((value) >> 10) & 0x1F)
#define COLORSPACE_TRANSFER(value) (((value) >> 5) & 0x1F)
#define COLOR_TYPE_YCBCR 2
#define PRIMARIES_BT709 1
#define PRIMARIES_BT2020 9
#define TRANSFER_PQ 16
#define TRANSFER_HLG 18

/* Writes the gamut and range of a video (YCbCr) texture, such as "BT.2020 HDR"; other textures are not video. */
static void report_video_gamut(void *texture) {
    static GetTexturePropertiesFunction get_texture_properties = NULL;
    static GetNumberPropertyFunction get_number_property = NULL;
    if (!get_texture_properties) get_texture_properties = (GetTexturePropertiesFunction)dlsym(RTLD_NEXT, "SDL_GetTextureProperties");
    if (!get_number_property) get_number_property = (GetNumberPropertyFunction)dlsym(RTLD_NEXT, "SDL_GetNumberProperty");
    const char *home = getenv("HOME");
    if (!texture || !home || !get_texture_properties || !get_number_property) return;
    long long colorspace = get_number_property(get_texture_properties(texture), "SDL.texture.colorspace", 0);
    if (COLORSPACE_TYPE(colorspace) != COLOR_TYPE_YCBCR) return;

    int primaries = (int)COLORSPACE_PRIMARIES(colorspace), transfer = (int)COLORSPACE_TRANSFER(colorspace);
    const char *gamut = primaries == PRIMARIES_BT2020 ? "BT.2020" : primaries == PRIMARIES_BT709 ? "BT.709" : NULL;
    if (!gamut) return;
    char name[32];
    snprintf(name, sizeof name, "%s %s", gamut, transfer == TRANSFER_PQ || transfer == TRANSFER_HLG ? "HDR" : "SDR");
    static char reported[32];
    if (strcmp(reported, name) == 0) return;
    char path[512];
    snprintf(path, sizeof path, "%s/.local/share/decky-stream-hdr/host_gamut", home);
    FILE *file = fopen(path, "w");
    if (!file) return;
    fprintf(file, "%s\n", name);
    fclose(file);
    strcpy(reported, name);
}

void *SDL_CreateTextureWithProperties(SDL_Renderer *renderer, SDL_PropertiesID props) {
    static CreateTextureWithPropertiesFunction real = NULL;
    if (!real) real = (CreateTextureWithPropertiesFunction)dlsym(RTLD_NEXT, "SDL_CreateTextureWithProperties");
    void *texture = real ? real(renderer, props) : NULL;
    report_video_gamut(texture);
    return texture;
}
