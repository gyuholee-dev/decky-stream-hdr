# 疑难解答

[README](../README.zh-CN.md) · [English](TROUBLESHOOTING.md) · [한국어](TROUBLESHOOTING.ko.md) · [日本語](TROUBLESHOOTING.ja.md) · [繁體中文](TROUBLESHOOTING.zh-TW.md)

## 解决插件错误

### 一般错误的解决方法

- **出现“HDR 未生效，请重新开始。”通知时**
  - 结束串流，确认插件已就绪后重新开始串流。
- **面板上显示错误提示时**
  - 结束串流，确认插件已就绪后重新开始串流。
- **重新串流后错误仍未解决时**
  - 在 Decky 中停用或删除插件，然后重启 Steam。
- **Steam 界面或游戏模式出现问题时**
  - 关闭系统，然后按下文说明以“安全模式”启动。进入安全模式后，停用或删除插件。
- **更新 Steam 后插件无法正常工作时**
  - 请在插件仓库中查看是否有更新。如果没有新版本，请停用或删除插件后重启 Steam。

### 安全模式

当插件问题导致无法进入 Steam 或难以操作界面等严重错误时，可使用此功能应对。安全模式下插件停止工作，Steam 的原始系统文件保持不变，因此可以安全地停用或删除插件。

- 请通过关机或重启来重新启动设备。
- 设备开机时，在启动徽标出现之后开始按住音量+键，直到进入 Steam 界面为止。
- 如果按住音量键开机，可能会进入设备的固件功能。请务必在启动徽标出现之后再按音量+键。
- 安全模式在重启后仍然保持。如需解除，请在插件菜单中选择“退出安全模式”。

---

## HDR 串流问题

- **无法进行 HDR 串流时**
  - 确认插件菜单中的 HDR Streaming 已开启。如果是在串流中开启的，请结束串流后重新开始。
  - 客户端：开启“设置 > 开发者”中的“HDR 兼容性测试”，并在远程畅玩的高级客户端选项中开启 HDR 和 PyroWave 视频。
  - 主机：开启 Windows 的“使用 HDR”，并将远程畅玩高级主机选项中的“串流显示器 HDR”设为“默认”或“自定义”。
  - 游戏：确认游戏支持 HDR，且游戏设置中已开启 HDR。
- **主机没有 HDR 显示器时**
  - 请使用支持 HDR 的虚拟显示器。Windows 主机推荐使用 [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver)。
- **高亮部分偏暗或输出峰值亮度显示偏低时**
  - 主机显示器上报的最大亮度可能低于实际值（例如 400 nits）。请用 Windows HDR Calibration 创建配置文件并应用到该显示器，然后重新启动游戏和串流。
- **主机处于睡眠状态时**
  - 主机电脑处于睡眠状态时无法开始串流。请设置 Wake-on-LAN，在开始串流前用魔术包唤醒主机。
- **没有声音时**
  - 如果主机的声音输出指定为显示器，当显示器处于节能状态时开始串流，客户端可能没有声音。请将声音设备改为扬声器等。
- **大约每 5 分钟出现一次严重卡顿时**
  - 原因可能是客户端设备周期性的 Wi-Fi 扫描（后台扫描）。使用 Decky 插件 [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker) 固定当前所连 Wi-Fi 的 BSSID 即可解决。移动到其他地点时请解除固定。
- **6GHz Wi-Fi 下延迟高或丢包时**
  - 如果路由器开启了 MLO（Multi-Link Operation），不支持 MLO 的设备（Wi-Fi 6E 等）在 6GHz 连接下可能延迟增大并丢包，难以流畅游戏。请关闭 MLO 或连接 5GHz Wi-Fi。
- **游戏像慢动作一样运行时**
  - 当主机的帧生成（NVIDIA Smooth Motion 等）与串流的帧率限制同时生效时，某些游戏的实际帧率可能减半。这种情况下建议关闭主机的帧生成，改在客户端使用 [LSFG-VK](https://lsfg-vk.dev/)。
- **外接显示器输出不稳定或出现严重削波时**
  - 确认外接显示器的输出已设为 HDR，并确认接口和线缆的规格支持 4K HDR。

---

## 帧生成问题

无法使用帧生成时，Frame Generation 开关显示为关闭状态，开关下方会给出原因。完成安装或设置后，请在未串流的状态下确认开关。

- **未安装 LSFG-VK 时**
  - 安装 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 或更高版本，然后在该插件面板中安装 LSFG-VK。
- **未安装 Lossless Scaling 时**
  - 在客户端安装 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/)。
- **未更改 Lossless Scaling 的分支时**
  - 在 Steam 中打开 Lossless Scaling 的属性，在测试版项目中选择 lsfg-vk 分支，并等待更新完成。
- **安装 LSFG-VK 后未重启 Steam 时**
  - 请重启 Steam。Steam 只会将启动时已安装的 LSFG-VK 应用到串流。
- **安装了 Decky 商店的 LSFG-VK 插件时**
  - 帧生成可能无法工作。请删除该插件，安装 Decky LSFG-VK 0.15.0 或更高版本后重启 Steam。
- **提示 LSFG-VK 的设置或安装状态有问题时**
  - 重新安装 Decky LSFG-VK，然后重启 Steam。
- **提示找不到 Lossless Scaling 的 DLL 文件时**
  - 在 Lossless Scaling 的属性中验证游戏文件的完整性。
