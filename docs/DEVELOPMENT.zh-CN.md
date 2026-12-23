# 开发信息

[README](../README.zh-CN.md) · [English](DEVELOPMENT.md) · [한국어](DEVELOPMENT.ko.md) · [日本語](DEVELOPMENT.ja.md) · [繁體中文](DEVELOPMENT.zh-TW.md)

## 开发环境

需要 Node.js、yarn（1.x）和 Python 3。构建注入库需要 Linux 上的 `make` 和 `gcc`。

## 测试环境

- 客户端设备：Lenovo Legion Go 2 OLED
- 客户端系统：SteamOS 3.10.1、CachyOS（截至 2026 年 12 月 8 日：gamescope 3.17.0、内核 7.3.7、mesa 26.3.1），均在游戏模式下运行
- 主机：AMD Ryzen 9 9950X3D、NVIDIA RTX 5090、Windows 11 Pro 26H2、GeForce Game Ready Driver 621.47
- 外接显示器：LG 45GX950A（USB-C）、Samsung G80SD（HDMI 2.1）
- 网络：2.5GbE 有线连接、5GHz Wi-Fi 连接、关闭 MLO 的 6GHz Wi-Fi 连接
- 在其他设备和系统环境中，插件可能无法工作或运行不稳定。

## 设计原则

- **只修改一个系统文件：`streaming_client`。** 原文件始终以 `streaming_client.real` 保存在同一目录，删除插件或 Steam 退出时恢复原状。
- **根据 Steam 的文件检查决定安装和恢复的时机。** Steam 每次启动都会检查 `streaming_client` 的大小，如果不一致，会当作更新进行修复并自行重启。如果插件此时立即重新套上包装脚本，Steam 会反复执行同一过程（包装脚本恢复循环），游戏模式可能无法启动。因此 Steam 退出时先恢复原文件，Steam 启动一段时间后才安装包装脚本。
- **以事件代替轮询。** 用 `inotify` 检测文件变化，用 `pidfd` 检测进程退出，不做定时检查。只有在 Steam 未运行时，才以逐渐拉长的间隔重新检查。
- **所有功能仅用于串流。** 包装脚本只影响 `streaming_client`，色彩调整在串流开始时应用、结束时移除。不影响本地游戏。
- **选项定义集中在一处。** 范围、步长、默认值以及串流中是否锁定都放在 `py_modules/streamhdr/options.json` 中，前端、后端和浏览器模拟页面共同读取。

## 工作原理

1. **安装包装脚本：** 将 `streaming_client` 保存为 `streaming_client.real`，并以原名放置一个 shell 脚本（包装脚本）。只要存在 `sdl_hdr_shim.so`，包装脚本就设置 `LD_PRELOAD`。如果没有 HDR Streaming 标志（`enabled`），则设置 `STREAMHDR_NO_HDR`，使 HDR 行为不生效。向 `stream_event` 文件写入 `start <pid> <appid>`（仅当有 `--appid` 参数时包含 `appid`）后，`exec` 原程序。无论设置如何都会安装包装脚本，是否启用由标志文件决定。
2. **请求 HDR：** Linux 版 Steam 在 X11 上向 SDL 查询显示器是否支持 HDR 时，得到的回答总是“否”，因此向主机请求 SDR。注入库（`backend/src/sdl_hdr_shim.c`）对 `SDL.display.HDR_enabled` 查询返回 `true`，让 Steam 请求 HDR。串流中设置发生变化时，客户端会查询窗口的 `SDL.window.HDR_enabled`，这里同样返回 `true`，避免渲染器退回 SDR。
3. **Content Brightness：** X11 上的 SDL 渲染器以 80 nits 作为 SDR 白色，因此串流画面显得偏暗。注入库在创建渲染器之前，将窗口属性 `SDL.window.SDR_white_level` 设为 `Content Brightness ÷ 80`。该值在创建串流的第一个渲染器时确定，之后的渲染器沿用。串流中的更改不应用于渲染器，而是作为增益（`当前值 ÷ 串流开始时的值`）应用到色彩调整的 LUT。因为在外接显示器等情况下，渲染器的颜色缩放（`SDL_SetRenderColorScale`）不会反映到屏幕上。
4. **分辨率调整（FSR Upscaling）：** 客户端自行将串流画面放大或缩小到显示器尺寸绘制，因此 gamescope 的缩放器（FSR、快捷访问菜单的缩放模式和缩放滤波器）不会起作用。开启 HDR Streaming 和 FSR Upscaling 时，插件按如下方式让 gamescope 像处理本地游戏一样进行缩放。
    - **在游戏用的 X 屏幕上运行：** 串流窗口原本与 Steam UI 位于同一个 X 屏幕（`:0`），改变该屏幕的尺寸会影响快捷访问菜单并使其被裁切。因此插件写入 `upscale` 标志文件，包装脚本在运行游戏的第二个 X 屏幕（`:1`）上启动客户端，并通过 `stream_screen` 文件告知。Steam 容器内没有 `:1` 的套接字文件，因此通过抽象套接字（`/proc/net/unix`）确认。非游戏模式或没有 `:1` 时，在 `:0` 上运行且不更改分辨率。
    - **指定分辨率：** 当 Steam 的分辨率限制（`localconfig.vdf` 中的 `ClientConfig`，字段 2 和 3）与显示器分辨率不同时，串流开始时通过 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 属性将 `:1` 设为该尺寸，串流结束时恢复。要应用比显示器更大的尺寸，属性的最后一个值必须为 `1`；为 `0` 时 gamescope 会裁到显示器尺寸。
    - **缩放模式：** 小于显示器的分辨率限制按缩放模式放大。将大于显示器的 16:9 串流缩小到 16:10 屏幕时，自动、居中、适应得到的画面相同，上下均有黑边。
5. **控制器叠加界面：** 在游戏模式下，Steam 隐藏此设置，并以 `--controller-overlay-hotkey none` 启动串流客户端。在 Legion Go 2 上，由于虚拟键盘，默认值为 ESC，无法打开串流菜单。插件通过 `SteamClient.RemotePlay` 读写远程畅玩客户端设置（protocol buffer 的字段 16），将值保存到 Steam。快捷访问面板中没有 `SteamClient.RemotePlay`，因此从打开面板的主页面（`window.opener`）获取。包装脚本（v5）用 `--settingsdata` 中的保存值替换 `--controller-overlay-hotkey none`；若为自动或没有值，则保留 Steam 给出的参数。客户端只在启动时读取一次，因此串流中无法更改。
6. **帧生成：** 支持 LSFG-VK 2（Decky LSFG-VK 0.15，DLL 为 `lsfg-vk.dll`）和 LSFG-VK 1（0.12，`Lossless.dll`），根据配置文件（`~/.config/lsfg-vk/conf.toml`）的 `version` 区分。两者都需要 Lossless Scaling 的 `lsfg-vk` 分支。判定和配置文件处理位于 `py_modules/streamhdr/lsfg.py`。
    - **专用配置文件：** LSFG-VK 2 根据本设备安装的游戏生成配置文件列表，因此只安装在主机上的游戏没有配置文件。插件会添加 `StreamHDR` 配置文件（`multiplier = 2`、`flow_scale = 0.8`），用于所有串流。LSFG-VK 的列表只显示 `active_in` 中有一个数字 ID 的配置文件，因此填入一个不属于本设备游戏的 non-Steam 范围 ID（`4058817317`）。已有配置文件的设置不会被覆盖，仅在缺少时填入 `active_in`，文件其余部分保持不动。删除插件时只删除该配置文件。LSFG-VK 1 使用 LSFG-VK 中选定的 `current_profile`。
    - **可用性判定：** LSFG-VK 遇到无法使用的 DLL 时会结束程序，而串流客户端以这种方式结束时整个系统会死机。因此只有在所有条件都确认时才开启；只要有一项不满足，无论开关状态如何都会关闭，并在面板上显示原因。

        | 原因 | 条件 |
        |---|---|
        | `lsfg_missing` | 缺少 LSFG-VK 的 Vulkan 层清单或库 |
        | `config_missing` | 没有配置文件或 `version`（LSFG-VK 1 还包括没有 `current_profile`） |
        | `engine_mismatch` | 配置的版本与已安装的 LSFG-VK 不同 |
        | `ls_missing` | 未安装 Lossless Scaling |
        | `ls_updating` | `appmanifest` 中的 `StateFlags` 不是 `4`（安装完成） |
        | `ls_branch` | `BetaKey` 不是 `lsfg-vk` |
        | `dll_missing` | 缺少 DLL 文件（配置中的 `dll` 路径，否则为 Lossless Scaling 目录） |
        | `probe_failed` | 仅限 LSFG-VK 1。用 `vulkaninfo` 检查时着色器提取失败 |
        | `steam_restart` | 正在运行的 Steam 的运行环境中没有 LSFG-VK 层。Steam 只提供启动时已安装的 Vulkan 层，因此之后安装的 LSFG-VK 需要重启 Steam 才能应用到串流 |

        在插件加载、打开面板、更改 Frame Generation、监视的文件变化以及串流客户端启动时重新判定。串流中不判定。
    - **标志与复核：** 可以开启时，在 `lsfg` 标志的第一行写入版本（`v1` 或 `v2`），后续各行写入已检查的库和 DLL 的 `路径|大小|修改时间`。包装脚本在串流开始前再次比较这些值，任何一项不同就以不带帧生成的方式启动。包装脚本在 Steam 的运行环境内执行，因此还会检查其中的层列表（`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`）。后端通过 `steamrt64/steam` 进程的 `/proc/<pid>/root` 读取同一列表，无法读取时不会因该条件关闭。
    - **应用：** 包装脚本为 LSFG-VK 2 设置 `LSFGVK_PROFILE=StreamHDR`，为 LSFG-VK 1 设置 `LSFG_PROCESS=<current_profile>`，并设置 `STREAMHDR_LSFG=1`。不启用帧生成的串流则设置 `DISABLE_LSFGVK=1`，因为 LSFG-VK 2 是作用于所有 Vulkan 程序的层。
    - **串流中更改设置：** LSFG-VK 只有在应用重建 swapchain 时才读取新值，而串流客户端不会重建。存在 `STREAMHDR_LSFG` 时，注入库监视配置文件（`LSFGVK_CONFIG`、`LSFG_CONFIG` 或默认路径）的变化，并短暂切换垂直同步以促使重建。
7. **记录色域：** 注入库将客户端创建的视频（YCbCr）纹理的色域和传递函数写入 `host_gamut` 文件。
8. **安装时机：** 仅在 Steam 运行时安装包装脚本。如果原文件处于干净状态（插件加载时即为原文件，或 Steam 退出时已恢复），则在 Steam 启动 15 秒后安装。如果 Steam 可能在包装脚本仍存在时启动（例如强制断电后），考虑到 Steam 修复文件并重启所需时间，等待 30 秒。在此期间从面板更改设置只会保存设置，不会立即安装。包装脚本和注入库已安装且没有错误、未处于安全模式时，视为“已就绪”。
9. **Steam 退出时恢复：** 用 `pidfd` 监视 `steamrt64/steam` 进程，Steam 顶层客户端结束后立即恢复原文件。由仍在运行的 Steam 客户端启动的子进程（例如退出游戏时结束的进程）父进程仍存活，因此不视为 Steam 退出。此时若恢复，会在 Steam 仍运行时移除包装脚本，插件在重新安装所需的 15 秒内未就绪，期间开始的串流不会应用插件。每当进程结束，都会将其父进程和命令行开头记录到日志。
10. **检测串流：** 通过包装脚本写入的 `stream_event` 得知串流开始，进程结束由 `pidfd` 通知。开始和结束以 `status` 事件发送到面板，用于提示框和选项锁定。在包装脚本安装之前开始的串流，通过 `inotify` 监视 `streaming_client` 文件被打开来发现，并在 1 秒后检查运行中客户端的库列表里是否有注入库。如果没有，将 `status` 的 `stream` 设为“未应用”（`missed`），其结束同样由 `pidfd` 通知。
11. **色彩调整：** 根据 Contrast、Gamma、Saturation 和 Content Brightness 的变化量（增益）生成 17×17×17 的 3D LUT（`.cube`），用 `xprop` 设置到 gamescope 的 `GAMESCOPE_COLOR_LOOK_PQ` 属性。每种设置组合写入一个 `look_pq_s###_c###_g###_p###.cube` 文件并清理其他文件；三个值均为默认且增益为 1 时移除该属性。需要 `xprop`（SteamOS 默认包含），缺少时无法应用色彩调整和串流中的 Content Brightness 更改，并显示错误框。HDR 串流本身和串流开始时的 Content Brightness 不使用 `xprop`。
12. **分析工具：** HDR 调试可视化通过 gamescope 的 `GAMESCOPE_DEBUG_HDR_HEATMAP`、`GAMESCOPE_RESHADE_EFFECT`（`lilium__hdr_analysis.fx`）属性开关，串流开始时应用、结束时移除。串流信息读取自客户端日志（`/tmp/streaming_client.log`）、Steam 的 `console-linux.txt` 和 `host_gamut` 文件。
13. **防止反复恢复：** 如果 Steam 在 10 分钟内 3 次恢复原文件，则停止重新安装并显示错误框。切换 HDR Streaming 或重新加载插件后会重试。
14. **安全模式：** 从插件加载或 Steam 退出到安装包装脚本之前（最长 5 分钟），监视带有音量+键的输入设备（`/dev/input/event*`）。按住 3 秒以上时创建 `safe_mode` 文件，恢复原文件并停止事件监视。为了在其他程序独占设备时也能察觉，监视期间每秒检查一次按键状态。解除后删除该文件，照常开始等待安装。
15. **弹出通知：** 插件有三种弹出通知。安全模式和就绪通知在 Steam 界面出现后显示（Steam 服务就绪信号 `App.WaitForServicesInitialized` 之后 5 秒，没有信号则 20 秒后）。该等待只在插件加载时启动一次。
    - **安全模式：** 以安全模式启动时显示一次。
    - **未应用：** 检测到在包装脚本安装前开始的串流时立即显示。不等待界面，面板关闭时也显示。安全模式下不显示。
    - **就绪：** Steam 启动后插件首次就绪时显示一次。在 Steam 窗口上留有标记，因此重新加载插件不会重复，重启 Steam 后会再次显示。串流中不显示，串流结束 2 秒后显示。如果在就绪前开始的串流在就绪前结束，则一就绪就显示。显示前再次查询状态，若正在串流或未就绪则不显示，下次状态变化时重新判定。
16. **按游戏设置的配置文件：** Content Brightness、Contrast、Gamma、Saturation 可按游戏分别保存。其他选项始终使用 Global 值。
    - **识别游戏：** 使用包装脚本写入 `stream_event` 的 `--appid`，因为进程的命令行在 `exec` 刚完成时可能尚不存在。插件加载前就在运行的串流从 `/proc/<pid>/cmdline` 读取。无法识别游戏时不显示配置文件菜单。游戏名称从 Steam 库（`appStore`）读取。
    - **保存：** 在 `settings.json` 的 `games` 中按 appid 保存四个值。打开开关时复制当前 Global 值创建，关闭时删除。开关仅在串流中显示，安全模式下不工作。
    - **应用：** 串流开始时如果该游戏有配置文件，则读写其中的值，结束后重新使用 Global 值。`paper_white` 文件始终写入 Global 值。注入库在创建渲染器时读取它，因此游戏的 Content Brightness 以 LUT 增益（`游戏值 ÷ 串流开始时的 Global 值`）应用。
    - **重置：** 使用配置文件时，Reset All Settings 只将该游戏的配置文件恢复为默认值。其他情况下只重置 Global 设置，保留游戏配置文件。
    - **滑块：** Steam 的滑块不会再次上报上次上报过的值。当值通过开关或重置等滑块以外的方式变化时，输入会被忽略，因此重新创建滑块（`option-fields.tsx`）。
17. **菜单打开时冻结串流：** 开启后，在 Steam 菜单或快捷访问菜单打开期间，用 `SIGSTOP` 暂停正在串流的游戏的 `streaming_client`（`--appid` 匹配的进程），关闭后用 `SIGCONT` 恢复。菜单状态通过监视 Steam UI 的 `MenuStore.m_eOpenSideMenu` 获得，因此 Steam 更新可能使其失效。Input Extender 也会暂停同一进程，因此在持有 `stream-freeze.lock` 的 `flock` 时处理 `/run/user/<uid>/` 中的 `stream-freeze`（本插件，内容为 PID）和 `hix-freeze`（Input Extender，只读），对方暂停期间不发送 `SIGCONT`。

## 选项

| 选项 | 默认值 | 范围 | 备注 |
|---|---|---|---|
| HDR Streaming | 开 | 开 / 关 | 串流中无法更改，下次连接时生效 |
| FSR Upscaling | 开 | 开 / 关 | 串流中无法更改，下次连接时生效 |
| Frame Generation | 关 | 开 / 关 | 需要 LSFG-VK 和 Lossless Scaling，条件不满足时关闭，串流中无法更改，下次连接时生效 |
| 控制器叠加界面 | 自动 | 自动 / Start / Back / Guide / Y / 停用 | 保存在 Steam 的远程畅玩客户端设置中（不保存在插件设置文件），串流中无法更改，下次连接时生效 |
| Content Brightness | 200 nits | 80～480 nits，步长 10 nits | 串流中可更改 |
| Contrast | 100% | 0～200%，步长 5 | 串流中可更改 |
| Gamma | 1.00 | 0.50～2.00，步长 0.05 | 串流中可更改 |
| Saturation | 100% | 0～200%，步长 5 | 串流中可更改 |

Content Brightness、Contrast、Gamma、Saturation 也可以保存到按游戏设置的配置文件。Reset All Settings 将插件选项恢复为默认值（使用游戏配置文件时仅恢复该配置文件），串流中无法更改的选项（HDR Streaming、FSR Upscaling、Frame Generation）保持不变。控制器叠加界面和 HDR 调试可视化不在重置范围内。

## 亮度计算

以下内容在 Windows 主机和 SteamOS 3.10.1 上测试。串流画面的亮度按以下顺序决定。

1. 主机游戏决定 HDR 内容的亮度（游戏设置中的最大亮度等）。
2. 主机 Windows 的 SDR 内容亮度（滑块值 s）将串流的参考白设为 `80 + 4 × s` nits。滑块为 50 时为 280 nits。
3. 客户端将该参考白按 Content Brightness 重新绘制。内容亮度变为 `Content Brightness ÷ 主机参考白` 倍，该比值称为 PW 校正。主机 SDR 内容亮度为 50、Content Brightness 为默认的 200 nits 时，PW 校正为 200 nits ÷ 280 nits ≈ 0.71。降低主机的 SDR 内容亮度会使校正增大、画面变亮，提高则变暗。
4. gamescope 乘以亮度滑块的增益后绘制。

游戏的最大亮度和纸白只改变主机的内容，不改变 PW 校正。

### 渲染上限

渲染上限是 HDR 内容所能具有的最高亮度限制，与实际显示器显示多少 nits 无关。超过该值的内容亮度都绘制为同一种白色，从而产生削波。渲染上限与亮度滑块的增益成反比，为 `约 1850 nits ÷ 增益`，测量误差约 ±5%。

| 亮度滑块 | 增益 | 渲染上限 |
|---|---|---|
| 100 | 3.0 | 约 617 nits |
| 88 | 2.395 | 约 772 nits |
| 80 | 1.945 | 约 951 nits |
| 76 | 1.753 | 约 1055 nits |

当主机内容亮度乘以 PW 校正超过渲染上限时产生削波。主机 SDR 内容亮度 50、Content Brightness 200 nits 时，若主机游戏最大亮度为 800 nits，内容值约 571 nits，滑块 100 时没有削波；若为 1000 nits，约 714 nits，会产生削波。

## 文件结构

```
plugin.json, package.json    插件信息和构建设置（版本以 package.json 为准）
main.py                      后端入口（交给各模块处理）
py_modules/streamhdr/        后端
  options.json               选项定义的唯一来源
  options.py                 读取选项和校验值
  controller.py              串联设置、包装脚本和 gamescope，处理状态与选项更改
  wrapper.py                 安装、检查和恢复包装脚本
  streaming_client.sh.tmpl   包装脚本模板
  clientconfig.py            从 Steam 的远程畅玩客户端设置（localconfig.vdf）读取分辨率限制
  events.py                  inotify 和 pidfd 事件（文件变化，串流和 Steam 的开始与结束）
  safemode.py                检测安全模式按键
  look.py                    生成对比度、伽马、饱和度 LUT
  gamescope.py               读取 gamescope 环境，设置和移除 xprop 属性
  paperwhite.py              Content Brightness 值文件
  lsfg.py                    帧生成可用性判定和 LSFG-VK 专用配置文件
  streaminfo.py              读取分析工具所需的串流信息
  paths.py, settings.py, errors.py
src/                         前端（React、Decky UI）
  index.tsx                  面板
  header.tsx                 菜单标题栏
  collapsible.tsx            可折叠分组（Color Adjustment、Analysis Tools）
  option-fields.tsx          选项项目（开关、滑块）
  game-profile.tsx           按游戏配置文件的显示和开关
  value-row.tsx              在一行中显示名称和值的项目
  keep-all.tsx, word-breaks.ts  说明文字按词换行
  overlay-hotkey.ts          控制器叠加界面：读写远程畅玩设置
  overlay-hotkey-field.tsx   控制器叠加界面下拉菜单
  analysis-tools.tsx         分析工具
  info-page.tsx              Plugin Info 页面
  status.ts                  后端状态和事件
  view.ts                    根据状态决定面板显示内容
  safe-toast.ts              安全模式通知
  missed-toast.ts            未应用通知
  ready-toast.ts             就绪通知
  locales/                   文案（以 en.ts 为基准，ko.ts、ja.ts、zh-CN.ts、zh-TW.ts）
backend/                     注入库源码（src/sdl_hdr_shim.c）和构建设置
preview/                     浏览器模拟页面（使用模仿 Steam UI 的 mock_steam.css）
scripts/                     package.sh（发布 zip）、install.sh（终端安装）、install-dev.sh（安装到设备）
tests/                       后端单元测试
docs/                        疑难解答和开发信息文档
```

插件在设备上创建以下文件。

| 路径 | 内容 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | 包装脚本（原文件为 `streaming_client.real`） |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 注入库 |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming 标志（存在即开启） |
| `~/.local/share/decky-stream-hdr/safe_mode` | 安全模式标志（存在即为安全模式） |
| `~/.local/share/decky-stream-hdr/lsfg` | 帧生成标志（存在即开启；LSFG-VK 版本和已检查文件的状态） |
| `~/.local/share/decky-stream-hdr/host_gamut` | 注入库记录的主机视频色域 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness 值 |
| `~/.local/share/decky-stream-hdr/stream_event` | 包装脚本记录的串流开始事件 |
| `~/.local/share/decky-stream-hdr/upscale` | 分辨率调整标志（存在时包装脚本在 `:1` 上运行客户端） |
| `~/.local/share/decky-stream-hdr/stream_screen` | 包装脚本用来告知当前串流运行在 `:1` 的文件 |
| `~/.local/share/decky-stream-hdr/luts/` | 色彩调整 LUT 文件 |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | 选项值和按游戏配置文件 |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK 的配置文件（插件只添加 `StreamHDR` 配置文件） |

## 开发命令

用以下命令安装、检查、测试和构建前端。

```bash
yarn install
yarn typecheck    # 类型检查
yarn test         # 后端单元测试（unittest）
yarn build        # 前端构建（dist/）
yarn serve        # 浏览器模拟页面：http://localhost:5173/（用 Language 选择或 ?lang=en, ko, ja, zh-CN, zh-TW）
```

模拟页面是对 Decky 和 Steam UI 的仿制，间距和字体只是近似。最终外观需在设备上确认。

注入库只能在 Linux 上构建，因此发布 zip 在 Linux 机器上制作。

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

发布时将 `release/` 中的三个文件上传到 GitHub Releases：`decky-stream-hdr-<version>.zip`、其校验和文件 `decky-stream-hdr-<version>.zip.sha256`，以及终端安装脚本 `install.sh`。`install.sh` 下载最新发布的 zip 并核对校验和，然后请求 Decky Loader 的本地 API 安装，因此不需要 Decky 的开发者模式。如果已经安装，则更新到最新版本。

开发时可以在设备上拉取仓库，一步完成构建并安装到 Decky。过程中会要求输入 `sudo` 密码。

```bash
git pull
sh scripts/install-dev.sh
```

## 手动恢复

如果无法删除插件，或 Steam 更新画面反复出现、游戏模式无法启动，请通过 SSH 或 TTY 连接，依次执行以下命令。

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

如果第二条命令提示文件不存在，说明已经恢复为原文件，跳过即可。

## 多语言支持

UI 和信息页面支持英语、韩语、日语、简体中文和繁体中文，README 和文档也以这五种语言提供。文案位于 `src/locales/` 的 `en.ts`（基准语言）、`ko.ts`、`ja.ts`、`zh-CN.ts`、`zh-TW.ts`。显示语言跟随 Steam 的语言设置，不支持的语言显示为英语。Steam 使用的术语沿用各语言 Steam 界面的写法，OLED、HDR 等通用英文技术术语用英文书写。日语和中文的说明文字由 `src/word-breaks.ts` 按词换行；如果某个术语被拆成两行，请将其添加到该文件的列表中。要添加新语言，请创建 `src/locales/<语言>.ts` 并在 `src/locales/index.ts` 中注册。信息页面的内容与 [README](../README.zh-CN.md) 的介绍段落以及从“使用方法”到“已知问题”的部分保持一致（信息页面不含安装方法）。[疑难解答](TROUBLESHOOTING.zh-CN.md) 不放入信息页面，而是指向 GitHub 上的文档。
