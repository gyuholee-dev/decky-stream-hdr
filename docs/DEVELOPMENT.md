# Development

[README](../README.md) · [한국어](DEVELOPMENT.ko.md) · [日本語](DEVELOPMENT.ja.md) · [简体中文](DEVELOPMENT.zh-CN.md) · [繁體中文](DEVELOPMENT.zh-TW.md)

## Development Environment

Developing this project requires Node.js, yarn (1.x) and Python 3. Building the injection library additionally requires `make` and `gcc` on Linux.

## Test Environment

- Client device: Lenovo Legion Go 2 OLED
- Client OS: SteamOS 3.10.1 and CachyOS (as of December 8, 2026: gamescope 3.17.0, kernel 7.3.7, mesa 26.3.1), both tested in Game Mode
- Host: AMD Ryzen 9 9950X3D, NVIDIA RTX 5090, Windows 11 Pro 26H2, GeForce Game Ready Driver 621.47
- External displays: LG 45GX950A (USB-C), Samsung G80SD (HDMI 2.1)
- Network: 2.5GbE wired, 5 GHz Wi-Fi, and 6 GHz Wi-Fi with MLO off
- On other devices and operating systems the plugin may not work or may be unstable.

## Design Principles

- **The plugin modifies only one system file, `streaming_client`.** The plugin always keeps the original `streaming_client` in the same folder under the name `streaming_client.real`. When the user uninstalls the plugin or Steam exits, the plugin restores the original file under its original name.
- **With Steam's file check in mind, the plugin chooses when to install the shell script it puts in place of `streaming_client` (the wrapper) and when to restore the original `streaming_client`.** Every time Steam starts, it checks the size of `streaming_client`. If the file's size differs from the size of the original that Steam has on record, Steam runs an update that restores `streaming_client` to the original and then restarts itself. If the plugin reinstalled the wrapper immediately at that point, Steam would repeat the same procedure in a loop (the wrapper restore loop), and Game Mode might not boot. The plugin therefore restores the original `streaming_client` first when Steam exits, and installs the wrapper only after some time has passed since Steam started.
- **The backend is event-driven instead of polling.** The backend detects file changes with `inotify` and process exits with `pidfd`, and does not poll on a timer. Only while Steam is not running does the backend recheck whether Steam is running, with exponential backoff.
- **All of the plugin's features are for streaming only.** The wrapper is involved only in running `streaming_client`. The plugin applies the color adjustment when a stream starts and removes it when the stream ends. The plugin's features therefore do not affect local games. The backend also lifts the color adjustment when another game comes to the front while the stream remains (a game started over a running stream).
- **The plugin works only in Game Mode.** In desktop mode (including Big Picture), where Steam runs without gamescope, the plugin does not install the wrapper, and restores the original `streaming_client` if a wrapper is still there. In this mode the plugin does not adjust colors, change LSFG-VK settings, watch for the safe mode key, change options or show toasts, and the panel shows only a notice. The backend decides that Steam is in desktop mode when the environment of the Steam process has no `GAMESCOPE_WAYLAND_DISPLAY`.
- **The plugin defines the options in one place.** The range, step, default and whether an option is frozen during a stream are written only in `py_modules/streamhdr/options.json`, and the frontend, the backend and the browser mock-up all read this file.

## How It Works

1. **Installing the wrapper:** The plugin keeps the original `streaming_client` as `streaming_client.real` and puts a shell script (the wrapper) named `streaming_client` in its place. Outside Game Mode (when `GAMESCOPE_WAYLAND_DISPLAY` is not set), the wrapper `exec`s the original without doing anything. In Game Mode, if the injection library (`sdl_hdr_shim.so`) exists, the wrapper always adds this library to `LD_PRELOAD`. If the HDR Streaming flag (`enabled`) does not exist, the wrapper sets `STREAMHDR_NO_HDR` so that the injection library does not apply the HDR behavior. The wrapper then writes `start <pid> <appid>` (`appid` only when there is an `--appid` argument) to the `stream_event` file and `exec`s the original. The plugin installs the wrapper regardless of the option settings, and each time the wrapper runs, it reads the flag files to decide whether to turn on HDR, resolution scaling and frame generation.
2. **Requesting HDR:** Linux Steam asks SDL on X11 whether the display is HDR, always gets `false`, and therefore requests SDR from the host. The injection library (`backend/src/sdl_hdr_shim.c`) returns `true` for the `SDL.display.HDR_enabled` query, which makes Steam request HDR from the host. When the user changes a stream setting such as the performance overlay during a stream, the streaming client queries the window's `SDL.window.HDR_enabled`. The injection library returns `true` for this query too, so the renderer does not switch to SDR.
3. **Content Brightness:** SDL's renderer on X11 takes 80 nits as SDR white, so the streamed picture looks dark. Right before the streaming client creates the renderer, the injection library sets the window property `SDL.window.SDR_white_level` to `Content Brightness ÷ 80`. The value of this property is fixed when the first renderer of the stream is created, and renderers created later use the same value. So when the user changes Content Brightness during a stream, the backend leaves the renderer alone and applies the change by multiplying a gain (`current value ÷ value when the stream started`) into the color adjustment LUT. The renderer's color scale (`SDL_SetRenderColorScale`) is not used because it does not reach the screen on external monitors and in some other cases. The backend saves the Content Brightness at the start of the stream to the `stream_white` file together with the PID of the streaming client. This way the backend calculates the gain against the same baseline even if the user restarts Decky during a stream.
4. **Resolution scaling (FSR Upscaling):** The streaming client renders the stream by upscaling or downscaling it to the display's size itself, so gamescope's scaler (FSR, and the Quick Access Menu's scaling mode and scaling filter) is not applied to the stream. When the user turns on HDR Streaming and FSR Upscaling, the plugin makes gamescope upscale or downscale the streamed picture, as it does for a local game, in the following way.
    - **Running on the games' X screen:** The streaming window normally opens on the same X screen as Steam's interface (`:0`). If the plugin changed the size of this screen, the Quick Access Menu would be affected too and get cut off. The plugin therefore creates the `upscale` flag file. When this flag exists, the wrapper runs the streaming client on the second X screen (`:1`), where games run, and writes the `stream_screen` file to tell the plugin. Inside Steam's container there is no socket file for `:1`, so the wrapper checks the list of abstract sockets (`/proc/net/unix`) to see whether `:1` exists. If `:1` does not exist, the wrapper runs the streaming client on `:0`, and the plugin does not change the resolution.
    - **Setting the resolution:** When Steam's resolution limit (`ClientConfig` in `localconfig.vdf`, fields 2 and 3) differs from the display resolution, the backend sets the resolution of `:1` to the limit with the `GAMESCOPE_XWAYLAND_MODE_CONTROL` property when a stream starts. When the stream ends, the backend restores the resolution of `:1` to the screen size at that time. So even if the user connects or disconnects a monitor during a stream, `:1` is restored to a resolution that fits the current screen. The backend sets the last value of the `GAMESCOPE_XWAYLAND_MODE_CONTROL` property to `1`, because with `0` gamescope clamps the resolution to the display's size, and a resolution larger than the display is not applied.
    - **Matching the video size:** The resolution limit is only the upper bound of the video size, so when the shape of the host's screen differs from that of the limit, the host sends a video smaller than the limit (for example, a 16:10 host sends 2560x1600 under a limit of 3840x2160). If the backend kept `:1` at the limit, the streaming client would add bars at the left and right of the video, and gamescope would add bars above and below while fitting that screen to the 16:10 display. So the backend watches the streaming client's log with `inotify` only while a stream runs, and when `Video size` in the log changes, it sets the resolution of `:1` to the size of the video. This applies only to streams whose `:1` resolution the backend set because the limit differs from the display resolution.
    - **Scaling mode:** When Steam's resolution limit is smaller than the display resolution, gamescope upscales the streamed picture according to the scaling mode selected in the Quick Access Menu. When gamescope downscales a 16:9 stream larger than the display to fit a 16:10 screen, the Auto, Center and Fit modes all produce the same picture, with black bars at the top and bottom.
5. **Input blocking while Steam's screen covers the stream:** A user opens the Steam menu or the Quick Access Menu during a stream in order to operate Steam's screen. However, when the streaming client is running on the games' X screen (`:1`), the streaming client keeps sending controller input to the host even while a Steam menu is open on `:0`. As a result, the input the user makes to operate the menu also reaches the game or program on the host, and actions the user did not intend are performed on the host. Steam blocks the input of local games at the virtual controller stage, but the streaming client reads the controller directly, so Steam's blocking does not apply to it. The plugin therefore blocks the streaming client's input while Steam's screen covers the stream.
    - **Detection:** The frontend (`overlay-input.ts`) subscribes with `observe_` to the MobX observable that holds Steam's screen state (`CompositionStateStore.m_eLatestCompositionState`), and does not read the value on a timer. Steam may create this store late or create a new one, so the frontend checks what it is subscribed to whenever a game starts or ends and whenever the focus moves. When the value is not 0 (nothing on top), 1 (notification) or 4 (on-screen keyboard), the frontend tells the backend that Steam's screen has covered the stream. If a stream is running on `:1` at that time, the backend writes its own PID to the `input_block` file. The injection library blocks input only while the process with the PID written in this file is alive. The store is not a public interface of Steam, so when the frontend cannot find it, input is not blocked. When a select in a Steam menu closes, this value is 0 for about 12 ms although the menu stays open. Unblocking at that moment would pass a button still held to the host, so the frontend reports the end of the covering only when it lasts more than 0.15 seconds. The covering itself is reported at once.
    - **Internal controller:** The streaming client reads the state reports of the internal controller (Steam Deck format) with `SDL_hid_read_timeout`. The injection library masks the values of the buttons, trackpads, angular velocity, triggers, sticks and pad pressure in these reports to 0 and passes them to the streaming client. So input the user was holding when opening the Steam menu is also released on the host. While blocking input, the injection library does not pass reports of other formats to the streaming client.
    - **The button that closes a menu:** When the user closes Steam's screen with a button such as B, the button is still down right after the block is lifted, and the host would take it for a new press. So the injection library does not hand on A, B, X or Y pressed during the block until the user releases it. A, B, X or Y held since before the block, and every other input, are handed on as soon as the block is lifted. This matches what Steam does for a local game, where it holds back only A, B, X and Y. This applies to the state reports of the internal controller.
    - **Ending Steam's button repeat:** When the user holds a direction and closes Steam's screen by touching outside it, during a stream Steam's screen never learns that the button was released, and the direction repeat and its sound go on. So when Steam's screen closes, the frontend clears the button repeat timer of each input source of `FocusNavController`.
    - **SDL events:** The streaming client receives SDL events through `SDL_PollEvent` and through `SDL_AddEventWatch` callbacks, so the injection library filters the events of both paths. Input from external controllers arrives through the watch callbacks. While blocking input, the injection library drops press and motion events, changes the values of stick and trigger events to 0, and passes button and key release events through. However, when the user opens a menu while holding a button on an external controller, the injection library does not generate a release event for that button in its place.
6. **Controller Overlay:** In Game Mode, Steam does not show the controller overlay hotkey setting and runs the streaming client with `--controller-overlay-hotkey none`. On the Legion Go 2, the default overlay hotkey was ESC because of the virtual keyboard, so the user could not open the streaming menu. The plugin reads and writes the Remote Play client config (field 16 of the protocol buffer) through `SteamClient.RemotePlay`, and stores the hotkey the user chose in Steam. The Quick Access panel has no `SteamClient.RemotePlay`, so the plugin takes this object from the main page that opened the panel (`window.opener`). The wrapper (v5) runs the original with the `--controller-overlay-hotkey none` argument replaced by the saved hotkey that Steam passes in the `--settingsdata` argument. If the saved hotkey is Auto or absent, the wrapper does not change the argument Steam gave. The streaming client reads the hotkey only once when it starts, so the user can't change the hotkey during a stream. The plugin also saves the hotkey the user chose to `settings.json`. If Steam's value differs from the saved value when the plugin starts, the plugin applies the saved value to Steam again. When Steam's value changes after that, the plugin saves the new value (`overlay-keep.ts`).
7. **Frame generation:** For frame generation the plugin supports LSFG-VK 2 (Decky LSFG-VK 0.15, DLL `lsfg-vk.dll`) and LSFG-VK 1 (0.12, `Lossless.dll`), and tells the two versions apart by the `version` in the configuration file (`~/.config/lsfg-vk/conf.toml`). Both versions require the `lsfg-vk` branch of Lossless Scaling to work. The code that decides whether frame generation is available and handles the profile is in `py_modules/streamhdr/lsfg.py`.
    - **Dedicated profile:** LSFG-VK 2 builds its profile list from the games installed on this device, so a game installed only on the host has no profile. The plugin therefore adds a `StreamHDR` profile (`multiplier = 2`, `flow_scale = 0.8`) and uses this profile for every stream. LSFG-VK lists profiles that have one numeric ID in `active_in`, so the plugin puts an ID in the non-Steam range that does not collide with any game on this device (`4058817317`) into `active_in`. If a `StreamHDR` profile already exists, the plugin does not overwrite its settings, and fills in `active_in` only when it is missing. The plugin does not modify the rest of the configuration file. So that the values the user has adjusted remain, the plugin also does not delete this profile when the plugin is updated or uninstalled. With LSFG-VK 1, the plugin does not create a profile and uses the `current_profile` selected in LSFG-VK.
    - **Availability:** LSFG-VK terminates the program when it loads a DLL that does not work, and when the streaming client is terminated this way, the whole system freezes. The plugin therefore turns frame generation on only when none of the conditions in the table below applies. When any condition applies, the plugin turns frame generation off regardless of the state of the Frame Generation switch, and shows the message for that condition in the panel.

        | Code | Condition |
        |---|---|
        | `lsfg_missing` | LSFG-VK's Vulkan layer manifest or library is missing |
        | `config_missing` | There is no configuration file or `version` (for LSFG-VK 1, also when there is no `current_profile`) |
        | `engine_mismatch` | The `version` in LSFG-VK's configuration file differs from the version of the installed LSFG-VK |
        | `ls_missing` | Lossless Scaling is not installed |
        | `ls_updating` | `StateFlags` in the `appmanifest` is not `4` (fully installed). A value with `32` (files missing) added is accepted: the `lsfg-vk` branch has no program to run, and Steam leaves this flag when someone tries to start it. |
        | `ls_branch` | `BetaKey` is not `lsfg-vk` |
        | `dll_missing` | The DLL file is missing (the configuration's `dll` path, or the Lossless Scaling folder when no path is given) |
        | `probe_failed` | LSFG-VK 1 only. A check with `vulkaninfo` fails to extract the shaders |
        | `steam_restart` | LSFG-VK's layer is not in the runtime environment of the running Steam. Steam provides only the Vulkan layers that were installed when it started, so if the user installed LSFG-VK after that, Steam has to be restarted before it applies to streams |

        The backend reevaluates whether frame generation is available when the plugin loads, when the user opens the panel or changes Frame Generation, when a watched file changes and when the streaming client runs. The backend does not evaluate it during a stream.
    - **Flag and recheck:** When frame generation can be turned on, the backend writes the `lsfg` flag file. The first line holds the LSFG-VK version (`v1` or `v2`), and the following lines hold `path|size|modification time` of the checked library and DLL. Right before starting a stream, the wrapper compares this information with the actual files again, and if anything differs, it starts the streaming client without frame generation. The wrapper runs inside Steam's runtime environment, so it also checks the layer list of that environment (`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`). The backend reads the same list through `/proc/<pid>/root` of the `steamrt64/steam` process. If the backend can't read this list, it does not turn frame generation off on account of the list condition.
    - **Applying:** For a stream with frame generation on, the wrapper sets environment variables. It sets `LSFGVK_PROFILE=StreamHDR` with LSFG-VK 2 or `LSFG_PROCESS=<current_profile>` with LSFG-VK 1, and in both cases sets `STREAMHDR_LSFG=1`. For a stream without frame generation the wrapper sets `DISABLE_LSFGVK=1`, because LSFG-VK 2 is a layer that applies to every Vulkan program.
    - **Settings changed during a stream:** LSFG-VK reads new values only after its configuration file has changed and the application recreates its swapchain, but the streaming client does not recreate its swapchain. So when `STREAMHDR_LSFG` is set, the injection library watches the LSFG-VK configuration file (`LSFGVK_CONFIG`, `LSFG_CONFIG` or the default path) for changes and briefly toggles VSync to make the streaming client recreate the swapchain.
8. **Recording the gamut:** The injection library writes the gamut and transfer function of the video (YCbCr) textures that the streaming client creates to the `host_gamut` file.
9. **When the wrapper is installed:** The plugin installs the wrapper only while Steam is running. When it is certain that `streaming_client` was in its original state (it was the original when the plugin loaded, or the plugin restored it when Steam exited), the plugin installs the wrapper 15 seconds after Steam starts. When Steam may have started with the wrapper still in place, as after a forced power-off, the plugin waits 30 seconds to allow time for Steam to restore `streaming_client` and restart. Even if the user changes an option in the panel during this wait, the plugin does not install the wrapper right away and only saves the setting. The plugin considers itself "ready" when the wrapper and the injection library are installed and there is no error and no safe mode.
10. **Restoring when Steam exits:** The backend watches the `steamrt64/steam` processes with `pidfd`, and restores the original `streaming_client` immediately when Steam's top-level client exits. A child process launched by a running Steam client, such as one that exits together with a game, has a living parent, so the backend does not treat its exit as Steam exiting. If the backend restored the original on seeing a child process exit, the wrapper would disappear although Steam is still running. In that case the plugin would not be ready for the 15 seconds until it reinstalls the wrapper, and the plugin's features would not apply to a stream started in the meantime. Each time a watched process exits, the backend logs its parent and the beginning of its command line. The backend also schedules a wrapper installation check each time Steam exits. When Steam exits while the original `streaming_client` is already in place, as in Desktop Mode, no file changes, so without the scheduled check the wrapper would not be installed for the next Game Mode Steam.
11. **Detecting streams:** The backend learns that a stream has started by reading what the wrapper wrote to the `stream_event` file, and detects the exit of the streaming client process with `pidfd`. The backend sends the start and end of a stream to the panel as `status` events, and the panel uses this information to show notice boxes and lock options. To find a stream that started before the wrapper was installed, the backend detects the opening of the `streaming_client` file with `inotify`. When the file is opened, the backend checks one second later whether the injection library is in the library list of the running streaming client. If the injection library is not there, the backend reports `stream` in `status` as "not applied" (`missed`), and detects the exit of that process with `pidfd` too. The backend excludes a streaming client run in desktop mode from detection.
12. **Color adjustment:** The backend builds a 17×17×17 3D LUT (`.cube`) from the Contrast, Gamma and Saturation values and the change in Content Brightness (the gain), and assigns this LUT to gamescope's `GAMESCOPE_COLOR_LOOK_PQ` property with `xprop`. The backend writes a `look_pq_v5_s###_c###_g###_p###_b###_m#####.cube` file for each combination of settings and deletes the files not in use. Contrast, Gamma and Saturation range from 0 to 100, and 50 changes nothing. Gamma moves the middle of the PQ signal between black and the display's peak brightness up (above 50) or down, from 25% to 75% of that range, and a power curve follows it. Contrast is an S curve in the PQ signal around a mid tone at 13% of Content Brightness, with slopes chosen so that every step changes the picture by the same amount. Both curves act on luminance only and keep black and the display's peak where they are. The backend reads the display's peak brightness from its EDID and uses 1000 nits when the display does not report it. When Contrast, Gamma and Saturation are all at their defaults and the gain is 1, the backend removes this property. The color adjustment requires `xprop` (included in SteamOS by default). Without `xprop`, the plugin can't apply the color adjustment or changes to Content Brightness during a stream, and shows an error box. HDR streaming itself and applying Content Brightness at the start of a stream do not require `xprop`. During a stream, the backend reads gamescope's `GAMESCOPE_FOCUSED_APP_GFX` and `GAMESCOPE_FOCUSABLE_WINDOWS` properties and the `CAPTUREHDR_HDR_VIEW` property with `xprop -spy`. When the game in front differs from the game of the stream window (the window whose PID is the streaming client's), or while the CaptureHDR plugin shows its HDR screenshot viewer (`CAPTUREHDR_HDR_VIEW = 1`), the backend lifts the color adjustment LUT, and applies it again once neither is the case. When Steam's interface is in front, or the stream window is not found, the backend keeps the color adjustment. While a visualization is shown, a ReShade effect (`adjust.fxh`) adjusts the colors with the same calculation instead of the LUT, so the visualization shows the adjusted picture. The backend sends the values over the `gamescope_reshade` protocol, which applies them without compiling the effect again. The LUT and the effect are never applied together.
13. **Analysis tools:** The plugin turns the HDR debug visualizations on and off by running the ReShade effects bundled in `shaders/` through gamescope's `GAMESCOPE_RESHADE_EFFECT` and `GAMESCOPE_RESHADE_TECHNIQUE_IDX` properties. The waveform and color gamut view uses `lilium__hdr_analysis.fx`, and the three heatmaps use `heatmaps.fx`. When a visualization is turned on, the backend copies the shaders to `Shaders/streamhdr` and `Textures/streamhdr` under `~/.local/share/gamescope/reshade/`, and removes them when the plugin is uninstalled. gamescope crashes on an effect without a uniform variable, so every effect needs at least one. While a visualization is shown, the backend turns off gamescope's preemptive upscaling (`upscale_preemptive`). It also lifts the visualization while another game than the one of the streaming window is in front or while CaptureHDR's viewer is shown. The backend turns preemptive upscaling on again when the plugin starts and when a stream starts. The visualization is turned off when a stream ends, so the next stream starts without one. The waveform and color gamut view draws a box of values, the gamut diagram and the waveform (`analysis_layout.fxh`); the text of the box comes from a texture drawn in advance by `scripts/make-analysis-font.py`. The backend reads stream information from the streaming client log (`/tmp/streaming_client.log`), Steam's `console-linux.txt` and the `host_gamut` file.
14. **Preventing repeated restores:** If Steam restores `streaming_client` to the original three times within 10 minutes, the plugin stops reinstalling the wrapper and shows an error box. When the user changes HDR Streaming or reloads the plugin, the plugin tries installing the wrapper again.
15. **Safe mode:** From the time the plugin loads or Steam exits until the wrapper is installed (at most 5 minutes), the backend watches the input devices that have a Volume + key (`/dev/input/event*`). When the user holds the Volume + key for 3 seconds or more, the backend creates the `safe_mode` file, restores the original `streaming_client` and then stops watching events. So that key input is seen even if another program grabs the input device, the backend polls the key state at 1-second intervals while watching the input devices. When the user ends safe mode, the backend deletes the `safe_mode` file and starts waiting to install the wrapper as usual.
16. **Toasts:** The plugin shows three toasts. The plugin shows the safe mode toast and the ready toast after Steam's screen has appeared (5 seconds after receiving Steam's signal that its services are ready, `App.WaitForServicesInitialized`, or after 20 seconds if there is no signal). The plugin starts this wait only once, when it loads.
    - **Safe mode:** When the plugin starts in safe mode, it shows the safe mode toast once.
    - **Not applied:** When the user starts a stream before the wrapper is installed, the plugin shows the "not applied" toast as soon as it detects the stream. The plugin shows this toast without waiting for Steam's screen, even when the panel is closed. The plugin does not show the "not applied" toast in safe mode.
    - **Ready:** The plugin shows the ready toast once, when it first becomes ready after Steam has started. The plugin leaves a marker on Steam's window saying that it has shown the toast, so it does not show the toast again when the user reloads the plugin. When the user restarts Steam, the plugin shows the toast again. The plugin does not show the toast during a stream, and shows it 2 seconds after the stream ends. If a stream that started before the plugin was ready ends before the plugin is ready, the plugin shows the toast as soon as it is ready. Right before showing the toast, the plugin queries the state again; if a stream is running or the plugin is not ready, it does not show the toast and evaluates again at the next status change.
17. **Per-game profiles:** The plugin saves the Content Brightness, Contrast, Gamma and Saturation values separately for each game. All games share the Global values of the other options.
    - **Identifying the game:** The backend identifies the game by the `--appid` that the wrapper writes to `stream_event`, because the command line of the streaming client process may still be empty when read right after `exec`. For a stream already running before the plugin loaded, the backend reads `--appid` from `/proc/<pid>/cmdline`. If the backend can't identify the running game, the panel does not show the profile menu. The frontend reads the game's name from the Steam library (`appStore`).
    - **Storage:** The plugin saves the Content Brightness, Contrast, Gamma and Saturation values per appid under `games` in `settings.json`. The keys of the three color values are `contrast_level`, `gamma_level` and `saturation_level`. The plugin converts the `contrast`, `gamma` and `saturation` values saved by 1.3.10 and earlier to the 0 to 100 scale when it reads them. When the user turns on the profile switch, the plugin copies the current Global values to create a profile for that game, and when the user turns the switch off, the plugin deletes the profile. The panel shows this switch only during a stream, and the switch does not work in safe mode.
    - **Applying:** If the game being streamed has a profile, the plugin reads and writes the profile's values during the stream, and uses the Global values after the stream ends. The backend always writes the Global value to the `paper_white` file. The injection library reads the value of this file when it creates the renderer, so the backend applies a game's Content Brightness as a LUT gain (`game value ÷ Global value when the stream started`).
    - **Reset:** When the user presses Reset All Settings while a per-game profile is in use, the plugin resets only that game's profile to the defaults. Otherwise the plugin resets only the Global settings to the defaults and keeps the game profiles.
    - **Sliders:** Steam's slider does not report again the value it reported last. So when a value changes by other means than operating the slider, such as the profile switch or a reset, later slider input may be ignored. In that case the panel recreates the slider (`option-fields.tsx`).

## Options

| Option | Default | Range | Notes |
|---|---|---|---|
| HDR Streaming | On | On / Off | Can't be changed while streaming; applies from the next connection |
| FSR Upscaling | On | On / Off | Can't be changed while streaming; applies from the next connection |
| Frame Generation | Off | On / Off | Requires LSFG-VK and Lossless Scaling; off when the conditions are not met; can't be changed while streaming; applies from the next connection |
| Controller Overlay | Auto | Auto / Start / Back / Guide / Y / Disabled | Stored in Steam's Remote Play client config and in the plugin's settings file; can't be changed while streaming; applies from the next connection |
| Content Brightness | 200 nits | 80 - 480 nits, steps of 10 | Can be changed while streaming |
| Contrast | 50 | 0 - 100, steps of 1 | Can be changed while streaming |
| Gamma | 50 | 0 - 100, steps of 1 | Can be changed while streaming |
| Saturation | 50 | 0 - 100, steps of 1 | Can be changed while streaming |

The user can save Content Brightness, Contrast, Gamma and Saturation separately in a per-game profile. When the user presses Reset All Settings, the plugin resets the options to their defaults (only that profile while a per-game profile is in use). However, a reset during a stream does not change the values of the options that can't be changed while streaming (HDR Streaming, FSR Upscaling, Frame Generation). Controller Overlay and the HDR debug visualization are not covered by Reset All Settings. The settings file (`settings.json`) and the `StreamHDR` profile remain even when the user uninstalls the plugin.

## Brightness Calculation

The following are results of tests with a Windows host and SteamOS 3.10.1. The brightness of the stream is decided in this order.

1. The host game decides the luminance of the HDR content (the maximum brightness in the game's settings and so on).
2. The SDR content brightness of the host's Windows (slider value s) sets the stream's reference white to `80 + 4 × s` nits. A slider value of 50 gives 280 nits.
3. The streaming client re-renders the host's reference white at the brightness of Content Brightness. As a result, the content luminance is multiplied by `Content Brightness ÷ host reference white`; this document calls this ratio the PW correction. With the host's SDR content brightness at 50 and Content Brightness at the default 200 nits, the PW correction is 200 nits ÷ 280 nits ≈ 0.71. When the user lowers the host's SDR content brightness, the PW correction rises and the streamed picture becomes brighter; when the user raises it, the streamed picture becomes darker.
4. gamescope draws the screen, multiplying by the gain of the brightness slider.

The host game's maximum brightness and paper white settings change only the host's content, not the PW correction.

### Rendering Limit

The rendering limit is the cap on the highest luminance HDR content can have. It is unrelated to how many nits the display actually shows. All content luminance above this value is drawn as the same white, which causes clipping. The rendering limit is inversely proportional to the gain of the brightness slider, `about 1850 nits ÷ gain`, and the measurement error of this formula is about ±5%.

| Brightness slider | Gain | Rendering limit |
|---|---|---|
| 100 | 3.0 | about 617 nits |
| 88 | 2.395 | about 772 nits |
| 80 | 1.945 | about 951 nits |
| 76 | 1.753 | about 1055 nits |

Clipping occurs when the host's content luminance multiplied by the PW correction exceeds the rendering limit. For example, with the host's SDR content brightness at 50 and Content Brightness at 200 nits, a host game with a maximum brightness of 800 nits gives a content value of about 571 nits, so there is no clipping at brightness slider 100. With a maximum brightness of 1000 nits the content value is about 714 nits, so clipping occurs.

## File Structure

```
plugin.json, package.json    plugin information and build settings (package.json holds the version)
main.py                      backend entry point (hands over to the modules)
py_modules/streamhdr/        backend
  options.json               the single source of the option definitions
  options.py                 reading options and checking values
  controller.py              ties settings, wrapper and gamescope together; handles status and option changes
  wrapper.py                 installing, checking and restoring the wrapper
  streaming_client.sh.tmpl   template of the wrapper script
  clientconfig.py            reading the resolution limit from Steam's Remote Play client config (localconfig.vdf)
  events.py                  inotify and pidfd events (file changes, start and end of streams and Steam)
  safemode.py                watching for the safe mode key
  look.py                    building the contrast, gamma and saturation LUT
  gamescope.py               reading the gamescope environment, setting, removing and watching xprop properties
  paperwhite.py              the Content Brightness value file
  lsfg.py                    frame generation availability and the dedicated LSFG-VK profile
  streaminfo.py              reading stream information for the analysis tools
  paths.py, settings.py, errors.py
src/                         frontend (React, Decky UI)
  index.tsx                  the panel
  header.tsx                 the menu header
  collapsible.tsx            groups that fold and unfold (Color Adjustment, Analysis Tools)
  option-fields.tsx          the option items (switches, sliders)
  game-profile.tsx           the per-game profile display and switch
  value-row.tsx              an item showing a name and value on one line
  keep-all.tsx, word-breaks.ts  line breaking between words in descriptions
  overlay-hotkey.ts          Controller Overlay: reading and writing the Remote Play config
  overlay-hotkey-field.tsx   the Controller Overlay dropdown
  overlay-keep.ts            restoring and following the saved Controller Overlay value
  overlay-input.ts           telling the backend whether Steam's screen covers the stream
  analysis-tools.tsx         analysis tools
  info-page.tsx              the Plugin Info page
  status.ts                  backend status and events
  view.ts                    decides what the panel shows for a given state
  safe-toast.ts              the safe mode toast
  missed-toast.ts            the not applied toast
  ready-toast.ts             the ready toast
  locales/                   texts (en.ts is the reference, ko.ts, ja.ts, zh-CN.ts, zh-TW.ts)
shaders/                     ReShade effects and textures of the analysis tools
backend/                     injection library source (src/sdl_hdr_shim.c) and build settings
preview/                     browser mock-up (uses mock_steam.css, which imitates the Steam UI)
scripts/                     package.sh (release zip), install.sh (terminal install), install-dev.sh (installing on a device)
tests/                       backend unit tests
docs/                        troubleshooting and development documents
```

The plugin creates or modifies the following files on the device.

| Path | Contents |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | wrapper script (the original is `streaming_client.real`) |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | injection library |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming flag (on if the file exists) |
| `~/.local/share/decky-stream-hdr/safe_mode` | safe mode flag (safe mode if the file exists) |
| `~/.local/share/decky-stream-hdr/lsfg` | frame generation flag (on if the file exists; LSFG-VK version and state of the checked files) |
| `~/.local/share/decky-stream-hdr/host_gamut` | gamut of the host video, written by the injection library |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness value |
| `~/.local/share/decky-stream-hdr/stream_event` | stream start event written by the wrapper |
| `~/.local/share/decky-stream-hdr/upscale` | resolution scaling flag (if the file exists, the wrapper runs the streaming client on `:1`) |
| `~/.local/share/decky-stream-hdr/stream_screen` | written by the wrapper to say that it ran the current stream on `:1` |
| `~/.local/share/decky-stream-hdr/stream_white` | Content Brightness at the start of the current stream |
| `~/.local/share/decky-stream-hdr/input_block` | PID of the backend while the stream's input is being blocked |
| `~/.local/share/decky-stream-hdr/luts/` | color adjustment LUT files |
| `~/.local/share/gamescope/reshade/{Shaders,Textures}/streamhdr/` | ReShade effects and textures of the analysis tools |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | option values, per-game profiles and the Controller Overlay value |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK's configuration file (the plugin only adds the `StreamHDR` profile) |

## Development Commands

Developers install the frontend dependencies and run the type check, the backend unit tests and the frontend build with the following commands.

```bash
yarn install
yarn typecheck    # type check
yarn test         # backend unit tests (unittest)
yarn build        # frontend build (dist/)
yarn serve        # browser mock-up: http://localhost:5173/ (pick the language with the Language selector or ?lang=en, ko, ja, zh-CN, zh-TW)
```

The browser mock-up imitates the Decky and Steam UI, so spacing and fonts may differ from the real thing. Developers need to check the final look of the screens on a device.

The injection library can only be built on Linux, so developers make release zips on a Linux machine.

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

For a release, developers upload the three files in `release/` to GitHub Releases. The three files are `decky-stream-hdr-<version>.zip`, its checksum file `decky-stream-hdr-<version>.zip.sha256`, and the terminal install script `install.sh`. `install.sh` downloads the zip of the latest release, checks the checksum and then asks Decky Loader's local API to install the plugin, so the user does not need to turn on Decky's developer mode. If the plugin is already installed, `install.sh` updates the plugin to the latest version.

Developers first publish a new version as a pre-release, use it for a while, and then promote it to a release.

1. Developers publish the three files with `gh release create v<version> --prerelease`. A pre-release is not marked as the latest release, so the install command in the README keeps installing the previous release.
2. On the device that tests the pre-release, name the version to install.

    ```bash
    curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/download/v<version>/install.sh | STREAMHDR_VERSION=<version> sh
    ```

3. When testing turns up a bug, developers delete the pre-release and its tag (`gh release delete v<version> --cleanup-tag`), fix the bug, and publish again under a new version number. Developers do not replace published files.
4. When there is no problem, developers promote the pre-release without building it again (`gh release edit v<version> --prerelease=false --latest`).

During development, developers can pull the repository on the device and use the commands below to build the plugin and install it into Decky. The install script asks for the `sudo` password while it runs.

```bash
git pull
sh scripts/install-dev.sh
```

## Manual Recovery

If you can't uninstall the plugin, or the Steam update screen keeps appearing and Game Mode does not boot, connect to the device over SSH or a TTY and run the following commands in order.

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

If the second command above (`mv`) fails saying the file does not exist, `streaming_client` has already been restored to the original, so skip that command.

## Multilingual Support

The plugin's UI and info page support English, Korean, Japanese, Simplified Chinese and Traditional Chinese, and the README and documents are provided in the same five languages. The texts of the UI and info page are in `en.ts` (the reference language), `ko.ts`, `ja.ts`, `zh-CN.ts` and `zh-TW.ts` under `src/locales/`. The plugin chooses the display language from Steam's language setting, and shows English for unsupported languages. When translating texts, match the terms Steam uses to the wording of Steam's interface in that language, and write technical terms commonly used in English, such as OLED and HDR, in English. `src/word-breaks.ts` breaks the Japanese and Chinese descriptions in the UI and info page between words. If a term is split in two across lines, add the term to the list in `src/word-breaks.ts`. To add a new language, create `src/locales/<language>.ts` and register it in `src/locales/index.ts`. The text of the info page must be kept the same as the introduction of the [README](../README.md) and its contents from "Usage" through "Known Issues" (the info page has no installation instructions). The info page does not include the contents of [Troubleshooting](TROUBLESHOOTING.md) and refers to the document on GitHub instead.
