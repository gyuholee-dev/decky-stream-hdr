# Development

[README](../README.en.md) · [한국어](DEVELOPMENT.md)

## Development Environment

Node.js, yarn (1.x) and Python 3 are required. Building the injection library needs `make` and `gcc` on Linux.

## Test Environment

- Client device: Lenovo Legion Go 2 OLED
- Client OS: SteamOS 3.10.1 and CachyOS (as of December 8, 2026: gamescope 3.17.0, kernel 7.3.7, mesa 26.3.1), both running in Game Mode
- Host: AMD Ryzen 9 9950X3D, NVIDIA RTX 5090, Windows 11 Pro 26H2, GeForce Game Ready Driver 621.47
- External displays: LG 45GX950A (USB-C), Samsung G80SD (HDMI 2.1)
- Network: 2.5GbE wired, 5 GHz Wi-Fi, and 6 GHz Wi-Fi with MLO off
- On other devices and operating systems the plugin may not work or may be unstable.

## Design Principles

- **Only one system file is modified: `streaming_client`.** The original is always kept next to it as `streaming_client.real`, and is put back when the plugin is uninstalled or Steam ends.
- **Installation and restoration are timed around Steam's file check.** Every time Steam starts, it checks the size of `streaming_client`; if it differs, Steam repairs it as an update and restarts itself. If the plugin put the wrapper straight back, Steam would repeat this in a loop (the wrapper restore loop) and Game Mode might not boot. So the original is restored as soon as Steam ends, and the wrapper is installed only some time after Steam has started.
- **Events instead of polling.** File changes are detected with `inotify` and process exits with `pidfd`; there is no periodic timer check. Only while Steam is not running does the plugin look again, at growing intervals.
- **Everything is for streaming only.** The wrapper affects only `streaming_client`, and the color adjustment is applied when a stream starts and removed when it ends. Local games are not affected.
- **Options are defined in one place.** Range, step, default and whether an option is frozen during a stream live in `py_modules/streamhdr/options.json`, read by the frontend, the backend and the browser mock-up alike.

## How It Works

1. **Installing the wrapper:** `streaming_client` is kept as `streaming_client.real`, and a shell script (the wrapper) takes its name. The wrapper always sets `LD_PRELOAD` if `sdl_hdr_shim.so` exists. Without the HDR Streaming flag (`enabled`) it sets `STREAMHDR_NO_HDR`, which turns the HDR behavior off. It writes `start <pid>` to the `stream_event` file and then `exec`s the original. The wrapper is installed whatever the settings are; flag files decide what is switched on.
2. **Requesting HDR:** When Linux Steam asks SDL on X11 whether the display is HDR, the answer is always "no", so it requests SDR from the host. The injection library (`backend/src/sdl_hdr_shim.c`) answers `true` to the `SDL.display.HDR_enabled` query, which makes Steam request HDR. When settings change during a stream the client asks for the window's `SDL.window.HDR_enabled`; that is answered `true` as well, so the renderer does not fall back to SDR.
3. **Content Brightness:** SDL's renderer on X11 takes 80 nits as SDR white, so the stream looks dark. Right before the renderer is created, the injection library sets the window property `SDL.window.SDR_white_level` to `Content Brightness ÷ 80`. The value is fixed when the first renderer of the stream is created and is used for every later renderer. A change during the stream is not applied to the renderer but to the color adjustment LUT, as a gain (`current value ÷ value when the stream started`). The renderer's color scale (`SDL_SetRenderColorScale`) does not reach the screen on external monitors and some other paths.
4. **FSR upscaling:** The client draws the stream at the display's size by itself, so gamescope's scaler (FSR, and the Quick Access Menu's scaling mode and scaling filter) is not used. When FSR Upscaling is on and Steam's resolution limit (`ClientConfig` in `localconfig.vdf`, fields 2 and 3) is smaller than the display resolution, the game resolution is set to that value with the `GAMESCOPE_XWAYLAND_MODE_CONTROL` property when a stream starts. It is the property Steam's game resolution setting uses; the stream is drawn at the size of the resolution limit and gamescope scales it up to the display size. gamescope undoes the property when the game ends.
5. **Controller Overlay:** In Game Mode, Steam hides this setting and starts the streaming client with `--controller-overlay-hotkey none`. On the Legion Go 2 the default was ESC because of the virtual keyboard, so the streaming menu could not be opened. The plugin reads and writes the Remote Play client config (field 16 of the protocol buffer) through `SteamClient.RemotePlay` and stores the value in Steam. The Quick Access panel has no `SteamClient.RemotePlay`, so it is taken from the main page that opened the panel (`window.opener`). The wrapper (v5) replaces `--controller-overlay-hotkey none` with the saved value in `--settingsdata`; with Auto or no value, the argument Steam gave is left as it is. The client reads the value only once when it starts, so it can't be changed while streaming.
6. **Frame generation:** If the flag (`lsfg`) exists, the plugin keeps one profile named `StreamHDR` in the LSFG-VK 2 configuration (`~/.config/lsfg-vk/conf.toml`) and the wrapper selects it with `LSFGVK_PROFILE`; other profiles are left alone. LSFG-VK may read new values only when the application recreates its swapchain, which the streaming client does not do, so the injection library watches the configuration file and briefly toggles vsync to force it.
7. **Recording the gamut:** The injection library writes the gamut and transfer function of the video (YCbCr) textures the client creates to the `host_gamut` file.
8. **When it installs:** The wrapper is installed only while Steam is running. If the original was in place cleanly (it was the original when the plugin loaded, or the plugin restored it when Steam ended), it goes in 15 seconds after Steam starts. If Steam may have started with the wrapper still there (after a forced power-off, for example), the plugin waits 30 seconds, allowing for Steam repairing the file and restarting. A setting changed in the panel during this time is only saved, not installed at once. The plugin counts as ready when the wrapper and the injection library are installed and neither an error nor safe mode is set.
9. **Restoring when Steam ends:** The `steamrt64/steam` processes are watched with `pidfd`, and the original is restored as soon as Steam's top-level client ends. A process started by a Steam client that is still running (the one that ends when you quit a game, for example) has a living parent, so it is not taken for the end of Steam. Restoring then would take the wrapper out of a Steam that is still running; the plugin would not be ready for the 15 seconds it takes to install it again, and a stream started in between would not get the plugin. Each time a process ends, its parent and the start of its command line are written to the log.
10. **Detecting streams:** The start of a stream is read from the `stream_event` file the wrapper writes, and the end of that process comes from `pidfd`. Both are sent to the panel as `status` events and drive the notice boxes and option locking. A stream that started before the wrapper was installed is found by watching with `inotify` for the opening of the `streaming_client` file; one second later, the library list of the running client is checked for the injection library. If it is missing, `stream` in `status` becomes "not applied" (`missed`), and the end of that process also comes from `pidfd`.
11. **Color adjustment:** A 17×17×17 3D LUT (`.cube`) is built from Contrast, Gamma and Saturation and the change in Content Brightness (the gain), and set on gamescope's `GAMESCOPE_COLOR_LOOK_PQ` property with `xprop`. Each combination gets a `look_pq_s###_c###_g###_p###.cube` file and the others are cleaned up; with all three values at their defaults and the gain at 1, the property is removed. `xprop` is required (SteamOS includes it); without it the color adjustment and changes to Content Brightness during a stream can't be applied and an error box is shown. HDR streaming itself and Content Brightness at the start of a stream do not use `xprop`.
12. **Analysis tools:** The HDR debug visualization is switched with gamescope's `GAMESCOPE_DEBUG_HDR_HEATMAP` and `GAMESCOPE_RESHADE_EFFECT` (`lilium__hdr_analysis.fx`) properties; it is applied when a stream starts and removed when it ends. Stream information is read from the client log (`/tmp/streaming_client.log`), Steam's `console-linux.txt` and the `host_gamut` file.
13. **Preventing repeated restores:** If Steam restores the original three times within 10 minutes, reinstallation stops and an error box is shown. Switching HDR Streaming or reloading the plugin tries again.
14. **Safe mode:** From the plugin loading or Steam ending until the wrapper is installed (at most 5 minutes), the input devices that have a Volume + key (`/dev/input/event*`) are watched. If the key is held for 3 seconds or more, the `safe_mode` file is created, the original is restored and event watching stops. The key state is also checked every second while watching, so that a device grabbed by another program is still seen. Ending safe mode removes the file and starts the usual wait for installation.
15. **Toasts:** The plugin shows three toasts. The safe mode and ready toasts are shown once Steam's screen is up (5 seconds after Steam's signal that its services are ready, `App.WaitForServicesInitialized`, or after 20 seconds without the signal). This wait starts once, when the plugin loads.
    - **Safe mode:** Shown once when the plugin starts in safe mode.
    - **Not applied:** Shown as soon as a stream that started before the wrapper was installed is detected. It is shown without waiting for the screen, even when the panel is closed, and not in safe mode.
    - **Ready:** Shown once when the plugin first becomes ready after Steam has started. A mark is kept on Steam's window, so reloading the plugin does not repeat it, while restarting Steam shows it again. It is not shown while a stream is running; it is shown 2 seconds after a stream has ended. If a stream that started before the plugin was ready ended before it became ready, it is shown as soon as the plugin is ready. Right before showing it, the state is queried again; if a stream is running or the plugin is not ready, it is not shown and the check is made again at the next status change.

## Options

| Option | Default | Range | Notes |
|---|---|---|---|
| HDR Streaming | On | On / Off | Can't be changed while streaming; applies from the next connection |
| FSR Upscaling | On | On / Off | Can't be changed while streaming; applies from the next connection |
| Frame Generation | Off | On / Off | Requires LSFG-VK 2.0 or later; can't be changed while streaming; applies from the next connection |
| Controller Overlay | Auto | Auto / Start / Back / Guide / Y / Disabled | Stored in Steam's Remote Play client config, not in the plugin's settings file; can't be changed while streaming; applies from the next connection |
| Content Brightness | 200 nits | 80 - 480 nits, steps of 10 | Can be changed while streaming |
| Contrast | 100% | 0 - 200%, steps of 5 | Can be changed while streaming |
| Gamma | 1.00 | 0.50 - 2.00, steps of 0.05 | Can be changed while streaming |
| Saturation | 100% | 0 - 200%, steps of 5 | Can be changed while streaming |

Reset All Settings puts the plugin's options back to their defaults, leaving the options that can't be changed while streaming (HDR Streaming, FSR Upscaling, Frame Generation) as they are. Controller Overlay and the HDR debug visualization are not part of the reset.

## Brightness Calculation

Tested with a Windows host and SteamOS 3.10.1. The brightness of the stream is decided in this order.

1. The host game decides the luminance of the HDR content (its maximum brightness setting and so on).
2. The host's Windows SDR content brightness (slider value s) sets the stream's reference white to `80 + 4 × s` nits. A slider value of 50 gives 280 nits.
3. The client draws this reference white again as the Content Brightness. The content luminance is multiplied by `Content Brightness ÷ host reference white`; this ratio is called the PW correction. With the host's SDR content brightness at 50 and Content Brightness at the default 200 nits, the PW correction is 200 nits ÷ 280 nits ≈ 0.71. Lowering the host's SDR content brightness raises the correction and makes the picture brighter; raising it makes it darker.
4. gamescope multiplies by the gain of the brightness slider and draws it.

The game's maximum brightness and paper white change only the host's content, not the PW correction.

### Rendering Limit

The rendering limit is the limit on the highest luminance HDR content can have, regardless of how many nits the display actually shows. Content above it is all drawn as the same white, which causes clipping. The limit is inversely proportional to the gain of the brightness slider, `about 1850 nits ÷ gain`, with a measurement error of about ±5%.

| Brightness slider | Gain | Rendering limit |
|---|---|---|
| 100 | 3.0 | about 617 nits |
| 88 | 2.395 | about 772 nits |
| 80 | 1.945 | about 951 nits |
| 76 | 1.753 | about 1055 nits |

Clipping occurs when the host's content luminance multiplied by the PW correction exceeds the rendering limit. With the host's SDR content brightness at 50 and Content Brightness at 200 nits, a host game with a maximum brightness of 800 nits gives a content value of about 571 nits, so there is no clipping at slider 100; at 1000 nits it is about 714 nits and clipping occurs.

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
  gamescope.py               reading the gamescope environment, setting and removing xprop properties
  paperwhite.py              the Content Brightness value file
  streaminfo.py              reading stream information for the analysis tools
  paths.py, settings.py, errors.py
src/                         frontend (React, Decky UI)
  index.tsx                  the panel
  header.tsx                 the menu header
  collapsible.tsx            groups that fold and unfold (Color Adjustment, Analysis Tools)
  option-fields.tsx          the option items (switches, sliders)
  overlay-hotkey.ts          Controller Overlay: reading and writing the Remote Play config
  overlay-hotkey-field.tsx   the Controller Overlay dropdown
  analysis-tools.tsx         analysis tools
  info-page.tsx              the Plugin Info page
  status.ts                  backend status and events
  view.ts                    decides how the panel looks for a given state
  safe-toast.ts              the safe mode toast
  missed-toast.ts            the not applied toast
  ready-toast.ts             the ready toast
  locales/                   texts (en.ts is the reference, ko.ts)
backend/                     injection library source (src/sdl_hdr_shim.c) and build settings
preview/                     browser mock-up (uses mock_steam.css, which imitates the Steam UI)
scripts/                     package.sh (release zip), install.sh (terminal install), install-dev.sh (installing on a device)
tests/                       backend unit tests
docs/                        troubleshooting and development documents
```

The plugin creates these files on the device.

| Path | Contents |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | wrapper script (the original is `streaming_client.real`) |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | injection library |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming flag (on if present) |
| `~/.local/share/decky-stream-hdr/safe_mode` | safe mode flag (safe mode if present) |
| `~/.local/share/decky-stream-hdr/lsfg` | frame generation flag (on if present) |
| `~/.local/share/decky-stream-hdr/host_gamut` | gamut of the host video, written by the injection library |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness value |
| `~/.local/share/decky-stream-hdr/stream_event` | stream start event written by the wrapper |
| `~/.local/share/decky-stream-hdr/luts/` | color adjustment LUT files |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | option values |

## Development Commands

Install, check, test and build the frontend with these commands.

```bash
yarn install
yarn typecheck    # type check
yarn test         # backend unit tests (unittest)
yarn build        # frontend build (dist/)
yarn serve        # browser mock-up: http://localhost:5173/ (?lang=en or ?lang=ko to pick the language)
```

The mock-up is an imitation of the Decky and Steam UI, so spacing and fonts are approximate. Check the final look on a device.

The injection library can only be built on Linux, so release zips are made on a Linux machine.

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

For a release, upload three files from `release/` to GitHub Releases: `decky-stream-hdr-<version>.zip`, its checksum file `decky-stream-hdr-<version>.zip.sha256`, and the terminal install script `install.sh`. `install.sh` downloads the zip of the latest release, checks the checksum, and then asks Decky Loader's local API to install it, so Decky's developer mode is not needed. If the plugin is already installed, it is updated to the latest version.

During development you can pull the repository on the device and build and install into Decky in one step. It asks for the `sudo` password.

```bash
git pull
sh scripts/install-dev.sh
```

## Manual Recovery

If you can't uninstall the plugin, or the Steam update screen keeps appearing and Game Mode does not boot, connect over SSH or a TTY and run these in order.

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

If the second command says the file does not exist, the original has already been restored; skip it.

## Translation

The texts are in `src/locales/en.ts` (the reference language) and `ko.ts`. The language follows Steam's setting, and anything a language does not provide is shown in English. Names of Steam options in the English texts are written as in Steam's English interface. To add a language, create `src/locales/<language>.ts` and register it in `src/locales/index.ts`. The info page keeps the same content as the introduction of the [README](../README.en.md) and its sections from "Usage" through "Known Issues" (installation is not on the info page). [Troubleshooting](TROUBLESHOOTING.en.md) is not copied to the info page, which points to the document on GitHub instead.
