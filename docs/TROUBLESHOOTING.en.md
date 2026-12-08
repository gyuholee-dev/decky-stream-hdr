# Troubleshooting

[README](../README.en.md) · [한국어](TROUBLESHOOTING.md)

## Resolving Plugin Errors

### General Errors

- **The "HDR was not applied. Please restart." toast appears**
  - End the stream, check that the plugin is ready, and start the stream again.
- **The panel shows an error message**
  - End the stream, check that the plugin is ready, and start the stream again.
- **Restarting the stream does not solve the error**
  - Disable or uninstall the plugin in Decky, then restart Steam.
- **Something is wrong with the Steam screen or Game Mode**
  - Shut the system down and start it in "Safe Mode", described below. Once in safe mode, disable or uninstall the plugin.
- **The plugin stops working properly after a Steam update**
  - Check the plugin repository for an update. If there is no new update, disable or uninstall the plugin, then restart Steam.

### Safe Mode

Safe mode is for serious errors caused by the plugin, where you can't get into Steam or can hardly operate the screen. In safe mode the plugin does nothing, so Steam's original system file stays in place and you can safely disable or uninstall the plugin.

- Restart the device by shutting it down or rebooting it.
- While the device boots, start pressing the Volume + button after the boot logo appears, and hold it until you reach the Steam screen.
- Turning the device on with a volume button held down may run a firmware function of the device. Be sure to press the Volume + button only after the boot logo appears.
- Safe mode stays on even after a reboot. To end it, choose "Exit Safe Mode" in the plugin menu.

---

## HDR Streaming Problems

- **The host has no HDR monitor**
  - Use a virtual monitor that supports HDR. On a Windows host, [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) is recommended.
- **Bright areas look weak, or Output Peak Luminance is low**
  - The host monitor may be reporting a lower peak luminance than it really has (400 nits, for example). Create a profile with Windows HDR Calibration, apply it to that monitor, then restart the game and the stream.
- **The host is asleep**
  - A stream can't start while the host PC is asleep. Set up Wake-on-LAN and wake the host with a magic packet before you start streaming.
- **There is no sound**
  - If the host's sound output is set to the monitor, the client may get no sound when a stream starts while the monitor is asleep. Change the sound device to speakers or another output.
- **Severe stuttering repeats about every 5 minutes**
  - The client device's periodic Wi-Fi search (background scan) may be the cause. Locking the connection to the router you are on (BSSID) with the Decky plugin [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker) solves it. Unlock it when you move somewhere else.
- **High latency or packet loss on 6 GHz Wi-Fi**
  - If MLO (Multi-Link Operation) is turned on at the router, devices that do not support MLO (such as Wi-Fi 6E devices) can see higher latency and packet loss on 6 GHz, and gameplay may not run smoothly. Turn MLO off or connect to 5 GHz Wi-Fi.
- **The game runs in slow motion**
  - When frame generation on the host (such as NVIDIA Smooth Motion) is combined with the stream's framerate limit, some games can end up at half their real frame rate. In that case, turn off frame generation on the host; using [LSFG-VK](https://lsfg-vk.dev/) on the client is recommended instead.
- **The external display output is unstable, or severe clipping occurs**
  - Check that the external display's output is set to HDR, and that the port and cable meet the specifications for 4K HDR.
