# Development

[README](../README.en.md) · [한국어](DEVELOPMENT.md)

## Development Environment

Node.js, yarn (1.x) and Python 3 are required. Building the injection library needs `make` and `gcc` on Linux.

## Test Environment

- Client device: Lenovo Legion Go 2 OLED
- Client OS: SteamOS 3.10.1 and CachyOS (as of November 26-27, 2026: gamescope 3.17.0, kernel 7.3.5, mesa 26.3.1), both running in Game Mode
- Host: Windows 11, NVIDIA RTX 5090, LG 45GX950A, Samsung G80SD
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
3. **Content Brightness:** SDL's renderer on X11 takes 80 nits as SDR white, so the stream looks dark. Right before the renderer is created, the injection library sets the window property `SDL.window.SDR_white_level` to `streaming content brightness ÷ 80`. SDL reads the property only when the renderer is created, so when the value in the `paper_white` file changes during a stream, `new value ÷ value at renderer creation` is applied with `SDL_SetRenderColorScale`.
4. **Frame generation:** If the flag (`lsfg`) exists, the wrapper sets `LSFG_PROCESS` to the `current_profile` of the LSFG-VK configuration (`~/.config/lsfg-vk/conf.toml`). LSFG-VK reads new values only when the application recreates its swapchain, which the streaming client does not do, so the injection library watches the configuration file and briefly toggles vsync to force it.
5. **Recording the gamut:** The injection library writes the gamut and transfer function of the video (YCbCr) textures the client creates to the `host_gamut` file.
6. **When it installs:** The wrapper is installed only while Steam is running. If the original was in place cleanly (it was the original when the plugin loaded, or the plugin restored it when Steam ended), it goes in 15 seconds after Steam starts. If Steam may have started with the wrapper still there (after a forced power-off, for example), the plugin waits 30 seconds, allowing for Steam repairing the file and restarting. A setting changed in the panel during this time is only saved, not installed at once.
7. **Restoring when Steam ends:** The original is restored as soon as the `steamrt64/steam` process exits.
8. **Detecting streams:** The start of a stream is read from the `stream_event` file the wrapper writes, and the end of that process comes from `pidfd`. Both are sent to the panel as `status` events and drive the notice boxes and option locking.
9. **Color adjustment:** A 17×17×17 3D LUT (`.cube`) is built from Contrast, Gamma and Saturation and set on gamescope's `GAMESCOPE_COLOR_LOOK_PQ` property with `xprop`. Each combination gets a `look_pq_s###_c###_g###_p###.cube` file and the others are cleaned up; with all three at their defaults the property is removed. `xprop` is required (SteamOS includes it); without it Contrast, Gamma and Saturation can't be applied and an error box is shown. HDR streaming itself and the content brightness do not use `xprop`.
10. **Analysis tools:** The HDR debug visualization is switched with gamescope's `GAMESCOPE_DEBUG_HDR_HEATMAP` and `GAMESCOPE_RESHADE_EFFECT` (`lilium__hdr_analysis.fx`) properties; it is applied when a stream starts and removed when it ends. Stream information is read from the client log (`/tmp/streaming_client.log`), Steam's `console-linux.txt` and the `host_gamut` file.
11. **Preventing repeated restores:** If Steam restores the original three times within 10 minutes, reinstallation stops and an error box is shown. Switching HDR Streaming or reloading the plugin tries again.
12. **Safe mode:** From the plugin loading or Steam ending until the wrapper is installed (at most 5 minutes), the input devices that have a Volume + key (`/dev/input/event*`) are watched. If the key is held for 3 seconds or more, the `safe_mode` file is created, the original is restored and event watching stops. The key state is also checked every second while watching, so that a device grabbed by another program is still seen. Ending safe mode removes the file and starts the usual wait for installation. The toast is shown 5 seconds after Steam's signal that its services are ready (`App.WaitForServicesInitialized`), or after 20 seconds without the signal.

## Options

| Option | Default | Range | Notes |
|---|---|---|---|
| HDR Streaming | On | On / Off | Can't be changed while streaming; applies from the next connection |
| Frame Generation (LSFG-VK) | Off | On / Off | Requires LSFG-VK; can't be changed while streaming; applies from the next connection |
| Content Brightness | 200 nits | 80 - 480 nits, steps of 10 | Can be changed while streaming |
| Contrast | 100% | 0 - 200%, steps of 5 | Can be changed while streaming |
| Gamma | 1.00 | 0.50 - 2.00, steps of 0.05 | Can be changed while streaming |
| Saturation | 100% | 0 - 200%, steps of 5 | Can be changed while streaming |

Reset All Settings puts every option back to its default, leaving the options that can't be changed while streaming (HDR Streaming, Frame Generation) as they are. The HDR debug visualization is not part of the reset.

## Brightness Calculation

Tested with a Windows host and SteamOS 3.10.1. The brightness of the stream is decided in this order.

1. The host game decides the luminance of the HDR content (its maximum brightness setting and so on).
2. The host's Windows SDR content brightness (slider value s) sets the stream's reference white to `80 + 4 × s` nits. A slider value of 50 gives 280 nits.
3. The client draws this reference white again as the streaming content brightness. The content luminance is multiplied by `streaming content brightness ÷ host reference white`; this ratio is called the PW correction. With the host's SDR content brightness at 50 and the content brightness at the default 200 nits, the PW correction is 200 nits ÷ 280 nits ≈ 0.71. Lowering the host's SDR content brightness raises the correction and makes the picture brighter; raising it makes it darker.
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

Clipping occurs when the host's content luminance multiplied by the PW correction exceeds the rendering limit. With the host's SDR content brightness at 50 and the content brightness at 200 nits, a host game with a maximum brightness of 800 nits gives a content value of about 571 nits, so there is no clipping at slider 100; at 1000 nits it is about 714 nits and clipping occurs.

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
  events.py                  inotify and pidfd events (file changes, start and end of streams and Steam)
  safemode.py                watching for the safe mode key
  look.py                    building the contrast, gamma and saturation LUT
  gamescope.py               reading the gamescope environment, setting and removing xprop properties
  paperwhite.py              the content brightness value file
  streaminfo.py              reading stream information for the analysis tools
  paths.py, settings.py, errors.py
src/                         frontend (React, Decky UI)
  index.tsx                  the panel
  analysis-tools.tsx         analysis tools
  info-page.tsx              the Plugin Info page
  status.ts                  backend status and events
  view.ts                    decides how the panel looks for a given state
  safe-toast.ts              the safe mode toast
  locales/                   texts (en.ts is the reference, ko.ts)
backend/                     injection library source (src/sdl_hdr_shim.c) and build settings
preview/                     browser mock-up (uses mock_steam.css, which imitates the Steam UI)
scripts/                     package.sh (release zip), install-dev.sh (installing on a device)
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
| `~/.local/share/decky-stream-hdr/paper_white` | content brightness value |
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
yarn serve        # browser mock-up: http://localhost:5173/ (?lang=english for English)
```

The mock-up is an imitation of the Decky and Steam UI, so spacing and fonts are approximate. Check the final look on a device.

The injection library can only be built on Linux, so release zips are made on a Linux machine.

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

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
