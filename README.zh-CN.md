# StreamHDR

[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [繁體中文](README.zh-TW.md)

![在 Steam 远程畅玩串流画面上打开的 StreamHDR 面板](docs/images/screenshot.png)

### 插件介绍

StreamHDR 是一款为 SteamOS 的远程畅玩添加原生 HDR 串流的 Decky 插件。它提供可在远程畅玩中使用的 HDR 串流、FSR 超采样、帧生成、色彩调整和 HDR 分析工具。

### 主要功能

StreamHDR 通过修改串流客户端（`streaming_client`）的行为，为远程畅玩添加以下功能。

- **原生 HDR 串流：** 向主机请求 BT.2020 HDR 视频。无论 Valve 的 HDR 兼容性信息如何都能工作。
- **FSR 超采样：** 将 SteamOS 内置的 FSR 应用到串流。输出到外接显示器或电视时，即使带宽较低也能获得 4K HDR 画面。
- **亮度校正：** 设定基准亮度，使 HDR 画面以正确的亮度渲染。可按个人喜好实时调整。
- **色彩调整：** 将插件中设置的对比度、伽马和饱和度应用到串流。可按个人喜好实时调整。
- **帧生成：** 将 LSFG-VK 中 StreamHDR 专用的配置文件应用到串流。倍率等设置可实时调整。
- **HDR 分析工具：** 可查看 HDR 可视化和串流信息。

## 安装方法

运行串流的设备上必须先安装 [Decky Loader](https://decky.xyz/)。

### 通过终端自动安装

在桌面模式下打开终端（Konsole），运行以下命令即可安装最新版本。如果已经安装，则会更新到最新版本。

```bash
curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/latest/download/install.sh | sh
```

### 通过 Decky Loader 安装 ZIP 文件

1. 从 [GitHub Releases](https://github.com/gyuholee-dev/decky-stream-hdr/releases) 下载 StreamHDR 最新版本的 zip 文件。
2. 在 Decky 设置中开启“开发者模式”。
3. 在 Decky 设置的开发者菜单中选择“从 ZIP 压缩文件安装插件”，选中下载的文件进行安装。

## 使用方法

1. 在插件菜单中开启 HDR Streaming，然后启动远程畅玩。如果正在串流，需结束后重新开始才会生效。
2. 开启 FSR Upscaling 后，SteamOS 内置的 FSR 会应用到串流。如需向外接显示器或电视输出 4K HDR，请参阅下文“[4K HDR 输出](#4k-hdr-输出)”。
3. 开启 Frame Generation 后，通过 LSFG-VK 进行的帧生成会应用到串流。请参阅下文“[帧生成](#帧生成)”。
4. 可以用 Content Brightness、Contrast、Gamma、Saturation 按个人喜好调整 HDR 画面。请参阅下文“[色彩调整](#色彩调整)”。
5. 可以通过 Analysis Tools 检查当前 HDR 串流是否正常工作。请参阅下文“[分析工具](#分析工具)”。
6. 在插件菜单的控制器叠加界面中，可以指定打开串流菜单的控制器按钮。
7. 如需更改远程畅玩设置，请使用标题栏的远程畅玩设置按钮打开设置菜单。

### 4K HDR 输出

- 将设备连接到支持 4K HDR 输出的显示器或电视等外接显示设备，并在显示设置中将分辨率和游戏最大分辨率设为 3840×2160。
- 在远程畅玩 > 高级客户端选项中，将分辨率限制设为 2560×1440（2K）。
- 在快捷访问菜单 > 性能中，将缩放模式设为适应、缩放滤波器设为锐化、锐度设为 1～2。
- 在游戏内菜单中设置帧率限制。高刷新率显示器建议设为 120，使用帧生成时建议设为 60。

### 帧生成

- 需要安装 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 或更高版本，以及 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) 3.3.0 或更高版本。
- LSFG-VK 请安装非官方社区插件 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk)。安装 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) 后，请务必选择 lsfg-vk 分支。使用 Decky 商店的 LSFG-VK 插件或 Lossless Scaling 的其他分支时，帧生成可能无法工作。
- 帧生成使用 LSFG-VK 中“StreamHDR”配置文件的设置。该配置文件由插件添加；要更改倍率等设置，请在 LSFG-VK 的配置文件列表中选择“StreamHDR”。
- 在快捷访问菜单 > 性能中，将帧率限制设为最高或解除限制。如果显示器支持 VRR，请启用可变刷新率。
- 在游戏内菜单中将帧率限制设为 60，并建议关闭游戏自身的帧生成（DLSS FG、Smooth Motion 等）。

### 色彩调整

- Content Brightness：调整 HDR 输出的亮度。1000 nits 显示器建议 200～230。
- Contrast：调整 HDR 输出的对比度。OLED 屏幕建议保持默认值。
- Gamma：调整 HDR 输出的伽马值。OLED 屏幕建议设为 0.85～1.00。
- Saturation：调整 HDR 输出的饱和度。OLED 屏幕建议设为 125～135%。
- 所有数值都可以在串流中更改，并立即生效。
- 串流时开启“使用按游戏设置的配置文件”，上述四个数值会单独保存为该游戏的设置。关闭后会删除该游戏的配置文件，并使用 Global 设置。

### 分析工具

- HDR 调试可视化：显示波形与色域、热图。
- 输出峰值亮度：将 Content Brightness 计入串流峰值亮度后算出的输出峰值亮度。
- 主机色域：主机发送视频的色域以及是否为 HDR。
- 客户端色域：客户端输出画面的色域以及是否为 HDR。
- 串流分辨率：主机发送视频的分辨率。
- 编解码器：主机编码所用的编解码器。

## HDR 串流要求

- 游戏：需要支持 HDR 的游戏。对于不支持 HDR 的游戏，Windows 自动 HDR 和 RTX HDR 无法用于 HDR 串流，建议安装并设置 [RenoDX](https://github.com/clshortfuse/renodx)。
- 主机（运行游戏的电脑）：需在性能足以流畅运行 HDR 游戏的电脑上运行 Steam，并完成远程畅玩配对。
- 客户端（运行串流的设备）：需在内置或外接 HDR 显示器的设备上，以游戏模式运行 SteamOS。
- 网络：建议使用高带宽、低延迟的网络环境。固定设备建议使用 1GbE 以上的有线连接；掌机建议关闭 Wi-Fi 省电并固定 Wi-Fi 的 BSSID。
- 帧生成（可选）：客户端需安装 Decky LSFG-VK 和 Lossless Scaling。
- 在 Lenovo Legion Go 2 等内置 OLED 屏幕的设备上进行 HDR 串流时，建议使用已确认放宽内容亮度限制的 SteamOS 3.10.1 或更高版本。
- 必须使用 Steam 于 2026 年 10 月加入的 PyroWave 视频选项。PyroWave 不受 Steam 常规带宽限制，传输量超过 1Gbps，非常大（开启 YUV 4:4:4、质量调整为 2 时，1080p 下最高 1.2Gbps，在 6GHz Wi-Fi 连接下测试）。如果串流时出现帧率下降或卡顿，请关闭 YUV 4:4:4 并将质量调整降到 1 或更低（1080p 下约 620～730Mbps）。

## 主机推荐设置

- 主机的 Steam 设置 > 远程畅玩 > 高级主机选项
- 启用高级主机选项：开
- 串流时的主显示器：HDR 显示器
- 串流显示器 HDR：默认或自定义（启用 HDR：开）
- 使用 NVIDIA GPU 上的 NVFBC 捕获功能：关
- 启用硬件编码：开
- 优化网络流量：开
- Windows 设置 > 系统 > 屏幕 > HDR：使用 HDR 开，SDR 内容亮度 50
- Windows HDR 颜色配置文件：用 Windows HDR Calibration 创建最大亮度 1000 nits 的配置文件并应用
- 游戏设置：HDR 开，最大亮度 1000 nits，帧率限制 60～120
- 在客户端使用帧生成时，主机端的帧生成（DLSS FG、Smooth Motion 等）：关

## 客户端推荐设置

- 客户端的 Steam 设置 > 远程畅玩 > 高级客户端选项
- 启用高级客户端选项：开
- 视频：精美
- 分辨率限制：运行串流设备的分辨率（4K 输出时建议 2560×1440）
- 帧率限制：运行串流设备的刷新率
- HDR：开
- 启用硬件解码：开
- HEVC 视频：开
- AV1 视频：关
- PyroWave 视频：开（YUV 4:4:4 关，自动比特率开，质量调整 1）
- 低延迟网络：开
- 快捷访问菜单 > 性能：帧率限制最高，启用可变刷新率，缩放模式适应，缩放滤波器锐化，锐度 2
- 设置 > 互联网：关闭 Wi-Fi 电源管理
- 设置 > 开发者：开启 HDR 兼容性测试
- 无线串流时，使用 [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker) 固定 Wi-Fi 的 BSSID

## 已知问题

- 插件错误、串流问题和帧生成问题的解决方法，请参阅 GitHub 上的[疑难解答](docs/TROUBLESHOOTING.zh-CN.md)文档。
- Steam 启动后的约 15 秒内插件不会生效（异常关闭后约 30 秒）。在此期间开始的串流不会以 HDR 显示，请在插件就绪后重新开始串流。
- 安装 LSFG-VK 后立即运行远程畅玩时，帧生成无法工作。这种情况下请重启 Steam 或重启设备，然后再运行远程畅玩。
- 掌机内置屏幕在 HDR 峰值亮度区域可能出现削波。SteamOS 将内置屏幕上 HDR 内容的最大亮度限制为约 617 nits（亮度滑块为 100 时），超过该值的像素会显示为白色。如果天空中的太阳等非常亮的区域看起来过曝发白，可以将主机游戏的最大亮度降到 800 nits 以下，或降低 Content Brightness 来缓解。
- 主机的“串流显示器 HDR”选项设为“与客户端匹配”时，串流开始后编码会立即退回 SDR。请务必设为“默认”或“自定义”。
- 主机开启“NVFBC 捕获”选项时，捕获的数据不会以 HDR 色域编码。请务必关闭此选项。
- Steam 更新导致 streaming_client 变化时，插件可能无法工作。如果无法更新插件，停用或删除插件并重启 Steam 即可恢复原状。

## 文档

- [疑难解答](docs/TROUBLESHOOTING.zh-CN.md): 解决插件错误、HDR 串流问题和帧生成问题
- [开发信息](docs/DEVELOPMENT.zh-CN.md): 开发环境、工作原理、选项、文件结构、构建、手动恢复

## 许可证

本项目以 [GPL-3.0](LICENSE) 许可证发布。所使用的第三方软件声明见 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)。
