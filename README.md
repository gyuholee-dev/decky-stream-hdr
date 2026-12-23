# StreamHDR

[한국어](README.ko.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

![The StreamHDR panel opened over a Steam Remote Play stream](docs/images/screenshot.png)

### About the Plugin

StreamHDR is a Decky plugin that adds native HDR streaming to Remote Play on SteamOS. It provides HDR streaming, FSR upscaling, frame generation, color adjustment and HDR analysis tools that work with Remote Play.

### Key Features

StreamHDR changes how the streaming client (`streaming_client`) behaves, which adds the following to Remote Play.

- **Native HDR streaming:** Requests BT.2020 HDR video from the host. It works regardless of Valve's HDR compatibility information.
- **FSR upscaling:** Applies SteamOS's built-in FSR to the stream. When you output to an external monitor or TV, you get a 4K HDR picture even with low bandwidth.
- **Brightness correction:** Sets a reference brightness so that the HDR picture is rendered at the right level. You can adjust it to your taste in real time.
- **Color adjustment:** Applies the contrast, gamma and saturation set in the plugin to the stream. You can adjust them to your taste in real time.
- **Frame generation:** Applies LSFG-VK's dedicated StreamHDR profile to the stream. Settings such as the multiplier can be adjusted in real time.
- **HDR analysis tools:** Shows HDR visualizations and information about the stream.

## Installation

[Decky Loader](https://decky.xyz/) must already be installed on the device that runs the stream.

### Automatic Install from the Terminal

In Desktop Mode, open a terminal (Konsole) and run the following command to install the latest version. If StreamHDR is already installed, it is updated to the latest version.

```bash
curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/latest/download/install.sh | sh
```

### Install a ZIP File through Decky Loader

1. Download the latest StreamHDR zip file from [GitHub Releases](https://github.com/gyuholee-dev/decky-stream-hdr/releases).
2. In Decky's settings, turn on "Developer mode".
3. In Decky's Developer settings, choose "Install Plugin from ZIP File", select the downloaded file, and install it.

## Usage

1. Turn on HDR Streaming in the plugin menu, then start Remote Play. If a stream is already running, end it and start it again for the change to take effect.
2. Turning on FSR Upscaling applies SteamOS's built-in FSR to the stream. To output 4K HDR to an external monitor or TV, see [4K HDR Output](#4k-hdr-output) below.
3. Turning on Frame Generation applies frame generation through LSFG-VK to the stream. See [Frame Generation](#frame-generation) below.
4. Content Brightness, Contrast, Gamma and Saturation let you tune the HDR picture to your taste. See [Color Adjustment](#color-adjustment) below.
5. Analysis Tools let you check whether the current HDR stream is working correctly. See [Analysis Tools](#analysis-tools) below.
6. With Controller Overlay in the plugin menu, you can choose the controller button that opens the streaming menu.
7. To change Remote Play settings, use the Remote Play Settings button in the header to open the Remote Play settings menu.

### 4K HDR Output

- Connect the device to an external display that supports 4K HDR output, such as a monitor or TV, and in the display settings set both the display resolution and Maximum Game Resolution to 3840×2160.
- In Remote Play > Advanced Client Options, set Resolution Limit to 2560×1440 (2K).
- In Quick Access Menu > Performance, set Scaling Mode to Fit, Scaling Filter to Sharp, and Sharpness to 1-2.
- In the game's menu, set a frame limit. 120 is recommended for a high refresh rate display, and 60 when you use frame generation.

### Frame Generation

- [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 or later and [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) 3.3.0 or later must be installed.
- For LSFG-VK, install the unofficial community plugin [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk). After installing [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/), be sure to select its lsfg-vk branch. With the LSFG-VK plugin from the Decky Store or another branch of Lossless Scaling, frame generation may not work.
- Frame generation uses the settings of the "StreamHDR" profile in LSFG-VK. The plugin adds this profile; to change settings such as the multiplier, select "StreamHDR" in LSFG-VK's profile list.
- In Quick Access Menu > Performance, set Frame Limit to the maximum, or turn the frame limit off. If your display supports VRR, turn on Enable VRR.
- In the game's menu, set the frame limit to 60, and turning off the game's own frame generation (such as DLSS FG or Smooth Motion) is recommended.

### Color Adjustment

- Content Brightness: Adjusts the brightness of the HDR output. 200-230 is recommended for a 1000-nit display.
- Contrast: Adjusts the contrast of the HDR output. The default is recommended for OLED displays.
- Gamma: Adjusts the gamma of the HDR output. For OLED displays, 0.85-1.00 is recommended.
- Saturation: Adjusts the color saturation of the HDR output. For OLED displays, 125-135% is recommended.
- All values can be changed while streaming and take effect immediately.
- If you turn on "Use per-game profile" while streaming, the four values above are saved separately as that game's settings. Turning it off deletes that game's profile and uses the Global settings.

### Analysis Tools

- HDR Debug Visualization: Shows the waveform and color gamut view, or heatmaps.
- Output Peak Luminance: The output peak luminance calculated by applying Content Brightness to the stream's peak luminance.
- Host Color Gamut: The color gamut of the video the host sends, and whether it is HDR.
- Client Color Gamut: The color gamut of the picture the client outputs, and whether it is HDR.
- Stream Resolution: The resolution of the video the host sends.
- Codec: The codec the host uses for encoding.

## HDR Streaming Requirements

- Game: A game that supports HDR is required. For a game without HDR support, Windows Auto HDR and RTX HDR can't be used for HDR streaming, so installing and configuring [RenoDX](https://github.com/clshortfuse/renodx) is recommended.
- Host (the PC that runs the game): Run Steam on a PC powerful enough to run HDR games smoothly, and set up Remote Play pairing.
- Client (the device that runs the stream): SteamOS must be running in Game Mode on a device with a built-in or externally connected HDR display.
- Network: A high-bandwidth, low-latency connection is recommended. For a stationary device, a wired connection of 1GbE or faster is recommended; for a handheld device, turning off Wi-Fi power saving and locking the Wi-Fi BSSID is recommended.
- Frame generation (optional): Decky LSFG-VK and Lossless Scaling must be installed on the client.
- When streaming HDR to a device with a built-in OLED display, such as the Lenovo Legion Go 2, SteamOS 3.10.1 or later, where a relaxed content luminance limit has been confirmed, is recommended.
- The PyroWave Video option, added to Steam in October 2026, is required. PyroWave is not subject to Steam's regular bandwidth limit and sends a very large amount of data (over 1 Gbps; up to 1.2 Gbps at 1080p with YUV 4:4:4 on and Quality Modifier 2, tested over 6 GHz Wi-Fi). If the frame rate drops or stuttering appears while streaming, turn off YUV 4:4:4 and set Quality Modifier to 1 or lower (about 620-730 Mbps at 1080p).

## Recommended Host Settings

- Host > Steam Settings > Remote Play > Advanced Host Options
- Enable Advanced Host Options: On
- Primary display while streaming: an HDR-capable display
- Streaming display HDR: Default, or Custom (Custom HDR Enabled: On)
- Use NVFBC capture on NVIDIA GPU: Off
- Enable hardware encoding: On
- Prioritize network traffic: On
- Windows Settings > System > Display > HDR: Use HDR On, SDR content brightness 50
- Windows HDR color profile: Create a profile with a maximum brightness of 1000 nits in Windows HDR Calibration and apply it
- Game settings: HDR On, maximum brightness 1000 nits, framerate limit 60-120
- If you use frame generation on the client, frame generation on the host (such as DLSS FG or Smooth Motion): Off

## Recommended Client Settings

- Client > Steam Settings > Remote Play > Advanced Client Options
- Enable Advanced Client Options: On
- Video: Beautiful
- Resolution Limit: the display resolution of the device that runs the stream (2560×1440 recommended for 4K output)
- Framerate Limit: the refresh rate of the device that runs the stream
- HDR: On
- Hardware Decoding: On
- HEVC Video: On
- AV1 Video: Off
- PyroWave Video: On (YUV 4:4:4: Off, Automatic Bitrate: On, Quality Modifier: 1)
- Low Latency Networking: On
- Quick Access Menu > Performance: Frame Limit Max, Enable VRR On, Scaling Mode Fit, Scaling Filter Sharp, Sharpness 2
- Settings > Internet: Enable Wi-Fi Power Management Off
- Settings > Developer: HDR Compatibility Testing On
- For wireless streaming, lock the Wi-Fi BSSID with [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker)

## Known Issues

- For solving plugin errors, streaming problems and frame generation problems, see [Troubleshooting](docs/TROUBLESHOOTING.md#resolving-plugin-errors).
- The plugin is not applied for about 15 seconds right after Steam starts (about 30 seconds after an abnormal shutdown). A stream started in that time is not shown in HDR; start the stream again once the plugin is ready.
- If you start Remote Play right after installing LSFG-VK, frame generation does not work. In that case, restart Steam or reboot the device, then start Remote Play.
- On the built-in display of a handheld device, clipping may occur in the HDR peak luminance range. On the built-in display, SteamOS limits the maximum luminance of HDR content to about 617 nits with the brightness slider at 100, and pixels brighter than this are shown as white. If a very bright area, such as the sun in the sky of a game, looks burnt out to white, you can reduce the problem by lowering the host game's maximum brightness to 800 nits or less, or by lowering Content Brightness.
- If the host's "Streaming display HDR" option is set to "Match Client", the encoding falls back to SDR right after the stream starts. Always set the option to "Default" or "Custom".
- If the host's "Use NVFBC capture on NVIDIA GPU" option is on, the captured data is not encoded in the HDR color gamut. Always turn this option off.
- If a Steam update changes streaming_client, the plugin may stop working. If you can't update the plugin, disable or uninstall it and restart Steam to restore the original state.

## Documents

- [Troubleshooting](docs/TROUBLESHOOTING.md): solving plugin errors, HDR streaming problems and frame generation problems
- [Development](docs/DEVELOPMENT.md): environment, how it works, options, file structure, building, manual recovery

## License

Licensed under [GPL-3.0](LICENSE). Notices for the third-party software this project uses are in [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).
