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
 * SDL reads that property only when the renderer is created. So that the value can
 * still be changed during a stream, the file is looked at again every few frames and
 * the difference is applied as a color scale: wanted nits / nits at creation.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Pin dlsym to an old glibc version so the library also loads inside the Steam
 * runtime container, which ships an older glibc. Required. */
__asm__(".symver dlsym, dlsym@GLIBC_2.2.5");

typedef uint32_t SDL_PropertiesID;
typedef bool (*GetBooleanPropertyFunction)(SDL_PropertiesID, const char *, bool);

bool SDL_GetBooleanProperty(SDL_PropertiesID properties, const char *name, bool default_value) {
    if (name && (strcmp(name, "SDL.display.HDR_enabled") == 0 || strcmp(name, "SDL.window.HDR_enabled") == 0)) return true;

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

/* The paper white the latest renderer was created with, and the color scale it has now. */
static float created_nits = 0.0f;
static float applied_scale = 1.0f;

static void apply_paper_white(SDL_Window *window) {
    if (!window) return;
    GetWindowPropertiesFunction get_window_properties = (GetWindowPropertiesFunction)dlsym(RTLD_NEXT, "SDL_GetWindowProperties");
    SetFloatPropertyFunction set_float_property = (SetFloatPropertyFunction)dlsym(RTLD_NEXT, "SDL_SetFloatProperty");
    if (!get_window_properties || !set_float_property) return;
    float nits = saved_paper_white_nits();
    if (nits <= 0.0f) nits = PAPER_WHITE_DEFAULT_NITS;
    set_float_property(get_window_properties(window), "SDL.window.SDR_white_level", nits / SDL_REFERENCE_WHITE_NITS);
    created_nits = nits;
    applied_scale = 1.0f; /* a new renderer starts unscaled */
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

#define SDL_COLORSPACE_HDR10_VALUE 0x12002600LL
#define FRAMES_BETWEEN_CHECKS 15 /* about a tenth of a second at 144 Hz */

typedef SDL_PropertiesID (*GetRendererPropertiesFunction)(SDL_Renderer *);
typedef long long (*GetNumberPropertyFunction)(SDL_PropertiesID, const char *, long long);
typedef bool (*SetRenderColorScaleFunction)(SDL_Renderer *, float);
typedef bool (*RenderPresentFunction)(SDL_Renderer *);

/* Brings an HDR renderer's color scale in line with a paper white changed since it was created.
 * An SDR renderer is left alone: the paper white does not apply to it. */
static void follow_paper_white(SDL_Renderer *renderer) {
    static GetRendererPropertiesFunction get_renderer_properties = NULL;
    static GetNumberPropertyFunction get_number_property = NULL;
    static SetRenderColorScaleFunction set_color_scale = NULL;
    if (!get_renderer_properties) get_renderer_properties = (GetRendererPropertiesFunction)dlsym(RTLD_NEXT, "SDL_GetRendererProperties");
    if (!get_number_property) get_number_property = (GetNumberPropertyFunction)dlsym(RTLD_NEXT, "SDL_GetNumberProperty");
    if (!set_color_scale) set_color_scale = (SetRenderColorScaleFunction)dlsym(RTLD_NEXT, "SDL_SetRenderColorScale");
    if (!get_renderer_properties || !get_number_property || !set_color_scale || created_nits <= 0.0f) return;

    float nits = saved_paper_white_nits();
    if (nits <= 0.0f) return; /* keep what is on screen */
    float scale = nits / created_nits;
    if (scale == applied_scale) return;
    if (get_number_property(get_renderer_properties(renderer), "SDL.renderer.output_colorspace", 0) != SDL_COLORSPACE_HDR10_VALUE) return;
    if (set_color_scale(renderer, scale)) applied_scale = scale;
}

bool SDL_RenderPresent(SDL_Renderer *renderer) {
    static RenderPresentFunction real = NULL;
    if (!real) real = (RenderPresentFunction)dlsym(RTLD_NEXT, "SDL_RenderPresent");
    bool presented = real ? real(renderer) : false;
    static unsigned int frames = 0;
    if (frames++ % FRAMES_BETWEEN_CHECKS == 0) follow_paper_white(renderer); /* takes effect from the next frame */
    return presented;
}
