# Troubleshooting

[README](../README.md) · [한국어](TROUBLESHOOTING.ko.md) · [日本語](TROUBLESHOOTING.ja.md) · [简体中文](TROUBLESHOOTING.zh-CN.md) · [繁體中文](TROUBLESHOOTING.zh-TW.md)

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

- **HDR streaming does not work**
  - Check that HDR Streaming is turned on in the plugin menu. If you turned it on while streaming, end the stream and start it again.
  - Client: turn on "HDR Compatibility Testing" in "Settings > Developer", and in Remote Play's Advanced Client Options set HDR to On and PyroWave Video to On.
  - Host: turn on Use HDR in Windows, and set "Streaming display HDR" in Remote Play's Advanced Host Options to "Default" or "Custom".
  - Game: check that the game supports HDR and that HDR is turned on in the game's settings.
- **The host has no HDR monitor**
  - Use a virtual monitor that supports HDR. On a Windows host, [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) is recommended.
- **Bright areas look weak, or Output Peak Luminance is low**
  - The host monitor may be reporting a lower peak luminance than it really has (400 nits, for example). Create a profile with Windows HDR Calibration, apply it to that monitor, then restart the game and the stream.
- **The host is asleep**
  - A stream can't start while the host PC is asleep. Set up Wake-on-LAN and wake the host with a magic packet before you start streaming.
- **There is no sound**
  - If the host's sound output is set to the monitor, the client may get no sound when a stream starts while the monitor is asleep. Change the sound device to speakers or another output.
- **Severe stuttering repeats about every 5 minutes**
  - The client device's periodic Wi-Fi search (background scan) may be the cause. Locking the BSSID of the Wi-Fi you are connected to with the Decky plugin [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker) solves it. Unlock it when you move somewhere else.
- **High latency or packet loss on 6 GHz Wi-Fi**
  - If MLO (Multi-Link Operation) is turned on at the router, devices that do not support MLO (such as Wi-Fi 6E devices) can see higher latency and packet loss on 6 GHz, and gameplay may not run smoothly. Turn MLO off or connect to 5 GHz Wi-Fi.
- **The game runs in slow motion**
  - When frame generation on the host (such as NVIDIA Smooth Motion) is combined with the stream's framerate limit, some games can end up at half their real frame rate. In that case, turn off frame generation on the host; using [LSFG-VK](https://lsfg-vk.dev/) on the client is recommended instead.
- **The external display output is unstable, or severe clipping occurs**
  - Check that the external display's output is set to HDR, and that the port and cable meet the specifications for 4K HDR.

---

## Frame Generation Problems

When frame generation can't be used, the Frame Generation switch is shown off, and the reason is given below the switch. After installing or changing settings, check the switch while no stream is running.

- **LSFG-VK is not installed**
  - Install [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 or later, and install LSFG-VK from the plugin's panel.
- **Lossless Scaling is not installed**
  - Install [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) on the client.
- **The Lossless Scaling branch was not changed**
  - In Steam, open the properties of Lossless Scaling and select the lsfg-vk branch under Betas. Wait until the update is done.
- **Steam was not restarted after installing LSFG-VK**
  - Restart Steam. Steam applies to the stream only the LSFG-VK that was installed when it started.
- **The LSFG-VK plugin from the Decky Store is installed**
  - Frame generation may not work. Remove that plugin, install Decky LSFG-VK 0.15.0 or later, then restart Steam.
- **A problem with the LSFG-VK settings or installation is reported**
  - Reinstall Decky LSFG-VK, then restart Steam.
- **The Lossless Scaling DLL is reported as not found**
  - In the properties of Lossless Scaling, verify the integrity of the game files.
