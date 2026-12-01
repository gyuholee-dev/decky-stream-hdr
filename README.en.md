# StreamHDR

[한국어](README.md)

![The StreamHDR panel opened over a Steam Remote Play stream](docs/images/screenshot.png)

### About the Plugin

StreamHDR is a Decky plugin that adds native HDR streaming to Remote Play on SteamOS. It provides HDR streaming, frame generation, color adjustment and HDR analysis tools that work with Remote Play.

### Key Features

StreamHDR changes how the streaming client (`streaming_client`) behaves, which adds the following to Remote Play.

- **Native HDR streaming:** Requests BT.2020 HDR video from the host. It works regardless of Valve's HDR compatibility information.
- **Brightness correction:** Sets a reference brightness so that the HDR picture is rendered at the right level. You can adjust it to your taste in real time.
- **Color adjustment:** Applies the contrast, gamma and saturation set in the plugin to the stream. You can adjust them to your taste in real time.
- **Frame generation:** Applies the profile selected in LSFG-VK to the stream. Settings such as the multiplier can be adjusted in real time.
- **HDR analysis tools:** Shows HDR visualizations and information about the stream.
- **Safety net:** If something goes wrong, you can start in safe mode.

All features apply to Remote Play only. The screen of games installed on the device is not affected.

## Installation

[Decky Loader](https://decky.xyz/) must already be installed on the device that runs the stream.

### Quick Install

- To install quickly, open the Developer settings in Decky Loader, choose "Install Plugin from URL", and enter the address of the release file.

```text
https://github.com/gyuholee-dev/decky-stream-hdr/releases/download/v1.1.0/decky-stream-hdr-1.1.0.zip
```

### Install from a ZIP File

1. Download `decky-stream-hdr-1.1.0.zip` from [GitHub Releases](https://github.com/gyuholee-dev/decky-stream-hdr/releases).
2. In Decky's settings, turn on "Developer mode".
3. In Decky's Developer settings, choose "Install Plugin from ZIP File", select the downloaded file, and install it.

### After Installation

Once the installation is complete, open StreamHDR from the Decky menu, turn on HDR Streaming there, and then start Remote Play.

## Usage

1. Turn on HDR Streaming in the plugin menu, then start Remote Play. If a stream is already running, end it and start it again for the change to take effect.
2. Content Brightness is the reference value that decides how bright the HDR stream is shown. You can change it while streaming, and the change shows at once.
3. Contrast, Gamma and Saturation let you tune the HDR picture to your taste. You can change them freely, even while streaming.
4. Turning on Frame Generation (LSFG-VK) applies frame generation to the stream. See "Frame Generation" below.
5. All plugin settings apply to Remote Play only. The screen of games you install and run directly on the client device is not affected.

### Frame Generation

- [LSFG-VK](https://lsfg-vk.dev/) and Lossless Scaling are required. The menu item is disabled if they are not installed.
- The stream uses the profile selected in LSFG-VK. Values such as the multiplier are set in LSFG-VK, and changes made while streaming take effect.
- Switching the plugin's Frame Generation on or off applies from the next stream; it can't be changed while streaming.
- When you use it for HDR streaming, turn on HDR mode in the LSFG-VK profile.
- Set Steam's framerate limit to "display refresh rate ÷ multiplier" or lower (72 or lower for 2x on a 144 Hz display). A higher multiplier adds latency, so 2x is recommended.
- Turning off frame generation on the host (such as NVIDIA Smooth Motion) is recommended.

### Analysis Tools

Expand Analysis Tools in the menu to see the items below. Apart from HDR Debug Visualization, they are shown only while streaming, and their values are updated when you open the menu and when a stream starts.

- HDR Debug Visualization: Shows the waveform and color gamut view, or heatmaps. It applies only while streaming and goes back to "None" when the plugin is reloaded.
- Output Peak Luminance: The peak luminance reported by the stream, with the streaming content brightness applied. It is not the luminance your display actually shows.
- Host Color Gamut: The color gamut of the video the host sends, and whether it is HDR.
- Client Color Gamut: The color gamut of the picture the client outputs, and whether it is HDR.
- Stream Resolution, Codec: The codec is shown as PyroWave or VAAPI (hardware decoding).

## HDR Streaming Requirements

- Host (the PC that runs the game): A PC powerful enough to run HDR games smoothly is required.
- Client (the device that runs the stream): SteamOS must be running in Game Mode on a device with a built-in or externally connected HDR display.
- Network: A high-bandwidth, low-latency connection is recommended. For a stationary device, a wired connection of 1GbE or faster is recommended; for a handheld device, turning off Wi-Fi power saving is recommended.
- Frame generation (optional): LSFG-VK and Lossless Scaling must be installed on the client.
- When streaming HDR to a device with a built-in OLED display, such as the Lenovo Legion Go 2, SteamOS 3.10.1 or later, where a relaxed content luminance limit has been confirmed, is recommended.
- The PyroWave Video option, added to Steam in October 2026, is required. PyroWave is not subject to Steam's regular bandwidth limit and sends a very large amount of data (over 1 Gbps; up to 1.1 Gbps at 1080p with YUV 4:4:4 on and Quality Modifier 2, tested over 6 GHz Wi-Fi). If the frame rate drops or stuttering appears while streaming, turn off YUV 4:4:4 and set Quality Modifier to 1 or lower (about 620-730 Mbps at 1080p).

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
- In-game HDR setting: maximum brightness 1000 nits
- If you use frame generation on the client, frame generation on the host (such as NVIDIA Smooth Motion): Off

## Recommended Client Settings

- Client > Steam Settings > Remote Play > Advanced Client Options
- Enable Advanced Client Options: On
- Video: Beautiful
- Resolution Limit: Display resolution
- Framerate Limit: the client device's refresh rate (refresh rate ÷ multiplier or lower when you use frame generation)
- HDR: On
- Hardware Decoding: On
- HEVC Video: On
- AV1 Video: Off
- PyroWave Video: On (YUV 4:4:4: Off, Automatic Bitrate: On, Quality Modifier: 1)
- Low Latency Networking: On

## Known Issues

- For solving plugin errors and streaming problems, see [Troubleshooting](docs/TROUBLESHOOTING.en.md#resolving-plugin-errors).
- The plugin is not applied for about 15 seconds right after Steam starts (about 30 seconds after an abnormal shutdown). A stream started in that time is not shown in HDR; start the stream again once the plugin is ready.
- On the built-in display of a handheld device, clipping may occur in the HDR peak luminance range. SteamOS is presumed to limit the maximum luminance of HDR content on the built-in display to about 600 nits (with the brightness slider at its maximum), and pixels brighter than this are shown as white. If a very bright area, such as the sun in the sky of a game, looks burnt out to white, you can reduce the problem by lowering the host game's maximum brightness to 800 nits or less, or by lowering the streaming content brightness.
- If the host's "Streaming display HDR" option is set to "Match Client", the encoding falls back to SDR right after the stream starts. Always set the option to "Default" or "Custom".
- If the host's "Use NVFBC capture on NVIDIA GPU" option is on, the captured data is not encoded in the HDR color gamut. Always turn this option off.
- If a Steam update changes streaming_client, the plugin may stop working. If you can't update the plugin, disable or uninstall it and restart Steam to restore the original state.

## Documents

- [Troubleshooting](docs/TROUBLESHOOTING.en.md): solving plugin errors and HDR streaming problems
- [Development](docs/DEVELOPMENT.en.md): environment, how it works, options, file structure, building, manual recovery

## License

Licensed under [GPL-3.0](LICENSE). Notices for the third-party software this project uses are in [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).
