# 开发信息

[README](../README.zh-CN.md) · [English](DEVELOPMENT.md) · [한국어](DEVELOPMENT.ko.md) · [日本語](DEVELOPMENT.ja.md) · [繁體中文](DEVELOPMENT.zh-TW.md)

## 开发环境

开发本项目需要 Node.js、yarn（1.x）和 Python 3。构建注入库时还需要 Linux 上的 `make` 和 `gcc`。

## 测试环境

- 客户端设备：Lenovo Legion Go 2 OLED
- 客户端系统：SteamOS 3.10.1、CachyOS（截至 2026 年 12 月 8 日：gamescope 3.17.0、内核 7.3.7、mesa 26.3.1），两个系统均在游戏模式下测试
- 主机：AMD Ryzen 9 9950X3D、NVIDIA RTX 5090、Windows 11 Pro 26H2、GeForce Game Ready Driver 621.47
- 外接显示器：LG 45GX950A（USB-C）、Samsung G80SD（HDMI 2.1）
- 网络：2.5GbE 有线连接、5GHz Wi-Fi 连接、关闭 MLO 的 6GHz Wi-Fi 连接
- 在其他设备和系统环境中，插件可能无法工作或运行不稳定。

## 设计原则

- **插件修改的系统文件只有 `streaming_client` 一个。** 插件始终将原始的 `streaming_client` 以 `streaming_client.real` 的名称保存在同一目录中。当用户删除插件或 Steam 退出时，插件将原文件恢复为原来的名称。
- **插件考虑到 Steam 的文件检查，决定在 `streaming_client` 位置放置的 shell 脚本（包装脚本）的安装时机，以及原始 `streaming_client` 的恢复时机。** Steam 每次启动都会检查 `streaming_client` 的大小。如果该文件的大小与 Steam 记录的原文件大小不同，Steam 会执行更新，将 `streaming_client` 恢复为原文件后自行重启。如果插件此时立即重新安装包装脚本，Steam 会反复执行同一过程（包装脚本恢复循环），游戏模式可能无法启动。因此，插件在 Steam 退出时先恢复原始的 `streaming_client`，并在 Steam 启动一段时间后才安装包装脚本。
- **后端以事件驱动方式工作，而不是轮询。** 后端用 `inotify` 检测文件变化，用 `pidfd` 检测进程退出，不使用定时器轮询。只有在 Steam 未运行时，后端才以指数退避（exponential backoff）的方式重新确认 Steam 是否在运行。
- **插件的所有功能仅用于串流。** 包装脚本只参与 `streaming_client` 的运行。插件在串流开始时应用色彩调整，在串流结束时移除。因此插件的功能不影响本地游戏。当串流仍然存在而另一个游戏来到前台时（在运行中的串流之上启动了另一个游戏），后端也会解除色彩调整。
- **插件只在游戏模式下工作。** 在 Steam 不经由 gamescope 运行的桌面模式（包括大屏幕模式）下，插件不安装包装脚本，如果包装脚本仍存在，则恢复原始的 `streaming_client`。在该模式下，插件不进行色彩调整、LSFG-VK 设置更改、安全模式按键检测、选项更改和弹出通知显示，面板上只显示提示文字。如果 Steam 进程的环境中没有 `GAMESCOPE_WAYLAND_DISPLAY`，后端判定为桌面模式。
- **插件将选项定义集中在一处。** 插件选项的范围、步长、默认值以及串流中是否锁定只写在 `py_modules/streamhdr/options.json` 中，前端、后端和浏览器模拟页面共同读取该文件。

## 工作原理

1. **安装包装脚本：** 插件将原始的 `streaming_client` 保存为 `streaming_client.real`，并在原位置放置一个名为 `streaming_client` 的 shell 脚本（包装脚本）。如果不是游戏模式（没有 `GAMESCOPE_WAYLAND_DISPLAY`），包装脚本不做任何处理，直接 `exec` 原程序。在游戏模式下，如果存在注入库（`sdl_hdr_shim.so`），包装脚本总是将该库指定到 `LD_PRELOAD`。如果没有 HDR Streaming 标志（`enabled`），包装脚本设置 `STREAMHDR_NO_HDR`，使注入库不执行 HDR 行为。随后包装脚本向 `stream_event` 文件写入 `start <pid> <appid>`（仅当有 `--appid` 参数时包含 `appid`），并 `exec` 原程序。无论选项设置如何，插件都会安装包装脚本；包装脚本每次运行时根据标志文件决定是否开启 HDR、分辨率调整和帧生成。
2. **请求 HDR：** Linux 版 Steam 向 X11 上的 SDL 查询显示器是否为 HDR，但总是得到 `false`，因此向主机请求 SDR。所以注入库（`backend/src/sdl_hdr_shim.c`）对 `SDL.display.HDR_enabled` 查询返回 `true`，使 Steam 向主机请求 HDR。当用户在串流中更改性能叠加层等串流设置时，串流客户端会查询窗口的 `SDL.window.HDR_enabled`。注入库对该查询也返回 `true`，避免渲染器切换为 SDR。
3. **Content Brightness：** X11 上的 SDL 渲染器以 80 nits 作为 SDR 白色基准，因此串流画面显得偏暗。注入库在串流客户端创建渲染器之前，将窗口属性 `SDL.window.SDR_white_level` 设为 `Content Brightness ÷ 80`。该属性的值在创建串流的第一个渲染器时确定，之后创建的渲染器也使用相同的值。因此当用户在串流中更改 Content Brightness 时，后端不改动渲染器，而是将增益（`当前值 ÷ 串流开始时的值`）乘到色彩调整 LUT 上来反映更改。渲染器的颜色增益（`SDL_SetRenderColorScale`）在外接显示器等情况下不会反映到屏幕上，因此不使用。后端将串流开始时的 Content Brightness 与串流客户端的 PID 一起保存到 `stream_white` 文件。这样即使用户在串流中重启 Decky，后端仍以相同的基准计算增益。
4. **分辨率调整（FSR Upscaling）：** 串流客户端自行将串流画面放大或缩小到显示器尺寸进行渲染，因此 gamescope 的缩放器（FSR、快捷访问菜单的缩放模式和缩放滤镜）不会应用于串流画面。当用户开启 HDR Streaming 和 FSR Upscaling 时，插件按以下方式让 gamescope 像处理本地游戏一样放大或缩小串流画面。
    - **在游戏用的 X 屏幕上运行：** 串流窗口原本显示在与 Steam UI 相同的 X 屏幕（`:0`）上。如果插件更改该屏幕的尺寸，快捷访问菜单也会受影响而被裁切。因此插件创建 `upscale` 标志文件。当该标志存在时，包装脚本在运行游戏的第二个 X 屏幕（`:1`）上运行串流客户端，并写入 `stream_screen` 文件告知插件。Steam 容器内没有 `:1` 的套接字文件，因此包装脚本在抽象套接字列表（`/proc/net/unix`）中确认 `:1` 是否存在。如果 `:1` 不存在，包装脚本在 `:0` 上运行串流客户端，插件也不更改分辨率。
    - **指定分辨率：** 当 Steam 的分辨率限制（`localconfig.vdf` 中的 `ClientConfig`，字段 2 和 3）与显示器分辨率不同时，后端在串流开始时通过 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 属性将 `:1` 的分辨率指定为限制值。串流结束时，后端将 `:1` 的分辨率恢复为结束时的屏幕尺寸。因此即使用户在串流中连接或断开显示器，`:1` 也会恢复为适合当前屏幕的分辨率。后端将 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 属性的最后一个值指定为 `1`，因为该值为 `0` 时 gamescope 会将分辨率钳制到显示器尺寸，大于显示器的分辨率不会生效。
    - **匹配视频尺寸：** 分辨率限制只是视频尺寸的上限，因此当主机画面的比例与限制值的比例不同时，主机发送的视频会小于限制值（例如，限制值为 3840x2160 时，16:10 主机发送 2560x1600）。如果后端让 `:1` 保持限制值的分辨率，串流客户端会在视频左右加上黑边，gamescope 将该画面适配到 16:10 显示屏时又会在上下加上黑边。因此后端只在串流期间用 `inotify` 监视串流客户端日志，当日志中的 `Video size` 变化时，将 `:1` 的分辨率指定为视频尺寸。此处理只适用于因限制值与显示分辨率不同、由后端指定了 `:1` 分辨率的串流。
    - **缩放模式：** 当 Steam 的分辨率限制小于显示器分辨率时，gamescope 按照快捷访问菜单中选择的缩放模式放大串流画面。当 gamescope 将大于显示器的 16:9 串流缩小以适应 16:10 屏幕时，自动、居中、适应三种模式得到的画面相同，上下均有黑边。
5. **Steam 界面覆盖期间的输入阻断：** 用户在串流中打开 Steam 菜单或快捷访问菜单，是为了操作 Steam 界面。然而，当串流客户端运行在游戏用的 X 屏幕（`:1`）上时，即使 `:0` 上打开了 Steam 菜单，串流客户端仍会继续向主机发送控制器输入。结果，用户操作菜单的输入也会传到主机上的游戏或程序，主机上会执行用户并不打算进行的操作。本地游戏的输入由 Steam 在虚拟控制器阶段阻断，但串流客户端直接读取控制器，因此 Steam 的阻断对它不起作用。所以插件在 Steam 界面覆盖串流画面期间阻断串流客户端的输入。
    - **检测：** 前端（`overlay-input.ts`）用 `observe_` 订阅保存 Steam 画面状态（`CompositionStateStore.m_eLatestCompositionState`）的 MobX 可观察对象，不定时读取该值。Steam 可能较晚创建这个存储对象或重新创建，因此前端在游戏启动或结束时以及焦点移动时重新确认订阅对象。当该值不是 0（没有覆盖）、1（通知）或 4（屏幕键盘）时，前端通知后端 Steam 画面已覆盖串流。如果此时有在 `:1` 上运行的串流，后端将自身的 PID 写入 `input_block` 文件。注入库只在该文件所写 PID 的进程存活期间屏蔽输入。这个存储对象不是 Steam 的公开接口，因此前端找不到它时，输入不会被屏蔽。Steam 菜单中的下拉选择框关闭时，即使菜单仍然打开，该值也会有约 12ms 变为 0。如果此时解除屏蔽，仍按着的按键会传到主机，因此前端只在未覆盖状态持续超过 0.15 秒时才通知解除。覆盖则立即通知。
    - **内置控制器：** 串流客户端通过 `SDL_hid_read_timeout` 读取内置控制器的状态报告（Steam Deck 格式）。注入库将该报告中的按键、触控板、角速度、扳机、摇杆和触控板压力的值屏蔽为 0 后传给串流客户端。因此用户打开 Steam 菜单时正在按住的输入在主机上也会被释放。阻断输入期间，注入库不将其他格式的报告传给串流客户端。
    - **关闭菜单的按键：** 当用户用 B 键等按键关闭 Steam 画面时，屏蔽解除后该键仍处于按下状态，主机会将其当作新的输入。因此注入库在用户松开之前，不传递屏蔽期间新按下的 A、B、X、Y。屏蔽开始前就一直按住的 A、B、X、Y 以及其他所有输入，在屏蔽解除后立即传递。这与 Steam 在本地游戏中只过滤 A、B、X、Y 的行为一致。此处理适用于内置控制器的状态报告。
    - **解除 Steam 的按键重复：** 当用户按住方向键并触摸画面关闭 Steam 画面时，串流中 Steam 画面收不到松开按键的信号，方向重复和音效会持续。因此 Steam 画面关闭时，前端清除 `FocusNavController` 中每个输入源的按键重复定时器。
    - **SDL 事件：** 串流客户端通过 `SDL_PollEvent` 和 `SDL_AddEventWatch` 的回调接收 SDL 事件，因此注入库对两条路径的事件都进行过滤。外接控制器的输入通过监视回调传入。阻断输入期间，注入库丢弃按下和移动事件，将摇杆和扳机事件的值改为 0，按键和键盘的释放事件则照常传递。不过，如果用户按住外接控制器的按键打开菜单，注入库不会代替用户生成该按键的释放事件。
6. **控制器叠加界面：** 在游戏模式下，Steam 不在界面上显示控制器叠加界面快捷键设置，并以 `--controller-overlay-hotkey none` 运行串流客户端。在 Legion Go 2 上，由于虚拟键盘，叠加界面快捷键的默认值为 ESC，用户无法打开串流菜单。插件通过 `SteamClient.RemotePlay` 读写远程畅玩客户端设置（protocol buffer 的字段 16），将用户选择的快捷键保存到 Steam。快捷访问面板中没有 `SteamClient.RemotePlay`，因此插件从打开面板的主页面（`window.opener`）获取该对象。包装脚本（v5）用 Steam 通过 `--settingsdata` 参数传来的已保存快捷键替换 `--controller-overlay-hotkey none` 参数后运行原程序。如果已保存的快捷键为自动或不存在，包装脚本不更改 Steam 给出的参数。串流客户端只在启动时读取一次快捷键，因此用户无法在串流中更改快捷键。插件也将用户选择的快捷键保存到 `settings.json`。插件启动时如果 Steam 的值与保存的值不同，插件将保存的值重新应用到 Steam。之后当 Steam 的值发生变化时，插件保存新的值（`overlay-keep.ts`）。
7. **帧生成：** 插件的帧生成支持 LSFG-VK 2（Decky LSFG-VK 0.15，DLL 为 `lsfg-vk.dll`）和 LSFG-VK 1（0.12，`Lossless.dll`），根据配置文件（`~/.config/lsfg-vk/conf.toml`）的 `version` 区分两个版本。两个版本都需要 Lossless Scaling 的 `lsfg-vk` 分支才能工作。判定帧生成是否可用并处理配置文件的代码位于 `py_modules/streamhdr/lsfg.py`。
    - **专用配置文件：** LSFG-VK 2 以本设备安装的游戏为基准生成配置文件列表，因此只安装在主机上的游戏没有配置文件。所以插件添加 `StreamHDR` 配置文件（`multiplier = 2`、`flow_scale = 0.8`），并在所有串流中使用该配置文件。LSFG-VK 在列表中显示 `active_in` 里有一个数字 ID 的配置文件，因此插件在 `active_in` 中填入一个与本设备游戏不重复的 non-Steam 范围 ID（`4058817317`）。如果 `StreamHDR` 配置文件已经存在，插件不覆盖其设置值，仅在缺少 `active_in` 时填入。插件不修改配置文件的其余部分。另外，为了保留用户调整过的值，插件在更新或删除插件时也不删除该配置文件。使用 LSFG-VK 1 时，插件不创建配置文件，而是使用 LSFG-VK 中选定的 `current_profile`。
    - **可用性判定：** LSFG-VK 加载到无法工作的 DLL 时会终止程序，而串流客户端以这种方式终止时整个系统会死机。因此插件只在下表中的条件一项都不符合时才开启帧生成。只要符合任一条件，无论 Frame Generation 开关处于何种状态，插件都会关闭帧生成，并在面板上显示该条件的提示文字。

        | 代码 | 条件 |
        |---|---|
        | `lsfg_missing` | 缺少 LSFG-VK 的 Vulkan 层清单或库 |
        | `config_missing` | 没有配置文件或 `version`（LSFG-VK 1 还包括没有 `current_profile` 的情况） |
        | `engine_mismatch` | LSFG-VK 配置文件的 `version` 与已安装的 LSFG-VK 版本不同 |
        | `ls_missing` | 没有 Lossless Scaling |
        | `ls_updating` | `appmanifest` 中的 `StateFlags` 不是 `4`（安装完成）。附加了 `32`（文件缺失）的值仍然允许：`lsfg-vk` 分支没有可执行程序，尝试启动时 Steam 会留下该标记。 |
        | `ls_branch` | `BetaKey` 不是 `lsfg-vk` |
        | `dll_missing` | 没有 DLL 文件（配置中的 `dll` 路径，未指定路径时为 Lossless Scaling 目录） |
        | `probe_failed` | 仅限 LSFG-VK 1。用 `vulkaninfo` 检查时着色器提取失败 |
        | `steam_restart` | 正在运行的 Steam 的运行时环境中没有 LSFG-VK 层。Steam 只提供启动时已安装的 Vulkan 层，因此如果用户在此之后安装了 LSFG-VK，需要重启 Steam 才能应用到串流 |

        后端在插件加载时、用户打开面板或更改 Frame Generation 时、监视的文件发生变化时、串流客户端运行时重新判定帧生成是否可用。后端在串流中不进行判定。
    - **标志与复核：** 当帧生成可以开启时，后端写入 `lsfg` 标志文件。第一行写入 LSFG-VK 版本（`v1` 或 `v2`），后续各行写入已确认的库和 DLL 的 `路径|大小|修改时间`。包装脚本在开始串流之前将这些信息与实际文件再次核对，任何一项不同时，以不带帧生成的方式启动串流客户端。包装脚本在 Steam 的运行时环境内运行，因此还会确认该环境中的层列表（`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`）。后端通过 `steamrt64/steam` 进程的 `/proc/<pid>/root` 读取同一列表。当后端无法读取该列表时，不会以列表条件为由关闭帧生成。
    - **应用：** 在开启帧生成的串流中，包装脚本指定环境变量。使用 LSFG-VK 2 时指定 `LSFGVK_PROFILE=StreamHDR`，使用 LSFG-VK 1 时指定 `LSFG_PROCESS=<current_profile>`，两种情况都设置 `STREAMHDR_LSFG=1`。在不开启帧生成的串流中，包装脚本指定 `DISABLE_LSFGVK=1`，因为 LSFG-VK 2 是作用于所有 Vulkan 程序的层。
    - **串流中更改设置：** LSFG-VK 只有在自身配置文件变化后应用重建 swapchain 时才读取新值，但串流客户端不会重建 swapchain。因此当设置了 `STREAMHDR_LSFG` 时，注入库监视 LSFG-VK 配置文件（`LSFGVK_CONFIG`、`LSFG_CONFIG` 或默认路径）的变化，并短暂切换 VSync，促使串流客户端重建 swapchain。
8. **记录色域：** 注入库将串流客户端创建的视频（YCbCr）纹理的色域和传递函数记录到 `host_gamut` 文件。
9. **安装时机：** 插件只在 Steam 运行时安装包装脚本。当可以确定 `streaming_client` 处于原始状态时（插件加载时即为原文件，或 Steam 退出时插件已将其恢复），插件在 Steam 启动 15 秒后安装包装脚本。像强制断电那样 Steam 可能在包装脚本仍存在的情况下启动时，插件考虑到 Steam 恢复 `streaming_client` 并重启所需的时间，等待 30 秒。即使用户在这段等待时间内从面板更改选项，插件也不立即安装包装脚本，只保存设置。当包装脚本和注入库已安装，且没有错误、未处于安全模式时，插件判定为“已就绪”。
10. **Steam 退出时恢复：** 后端用 `pidfd` 监视 `steamrt64/steam` 进程，在 Steam 的顶层客户端退出时立即恢复原始的 `streaming_client`。像退出游戏时一同结束的进程那样，由正在运行的 Steam 客户端启动的子进程，其父进程仍然存活，因此后端不将其退出视为 Steam 退出。因为如果后端看到子进程退出就恢复原文件，会在 Steam 仍在运行时移除包装脚本。这种情况下，插件在重新安装包装脚本之前的 15 秒内未就绪，期间开始的串流不会应用插件的功能。每当被监视的进程退出，后端都将该进程的父进程和命令行开头记录到日志。每当 Steam 退出，后端还会预约一次包装脚本的安装检查。像桌面模式那样，在原始 `streaming_client` 已经位于原位置的状态下 Steam 退出时，文件不会发生变化，因此如果不预约检查，下一次运行的游戏模式 Steam 就不会安装包装脚本。
11. **检测串流：** 后端读取包装脚本写入 `stream_event` 文件的内容得知串流开始，串流客户端进程的退出则用 `pidfd` 检测。后端以 `status` 事件将串流的开始和结束传给面板，面板用该信息显示提示框并锁定选项。为了找到在包装脚本安装之前开始的串流，后端用 `inotify` 检测 `streaming_client` 文件被打开。当文件被打开时，后端在 1 秒后确认运行中的串流客户端的库列表里是否有注入库。如果没有注入库，后端将 `status` 的 `stream` 报告为“未应用”（`missed`），该进程的退出同样用 `pidfd` 检测。后端将在桌面模式下运行的串流客户端排除在检测对象之外。
12. **色彩调整：** 后端根据 Contrast、Gamma、Saturation 的值和 Content Brightness 的变化量（增益）生成 17×17×17 的 3D LUT（`.cube`），并用 `xprop` 将该 LUT 指定到 gamescope 的 `GAMESCOPE_COLOR_LOOK_PQ` 属性。后端为每种设置组合写入一个 `look_pq_v5_s###_c###_g###_p###_b###_m#####.cube` 文件，并删除未使用的文件。Contrast、Gamma、Saturation 的范围为 0～100，50 表示不做任何更改。Gamma 将黑色与显示器峰值亮度之间的 PQ 信号中点在该区间的 25% 到 75% 之间上移（大于 50）或下移，并使幂函数曲线通过该中点。Contrast 是 PQ 信号上以 Content Brightness 的 13% 为中间调中心的 S 形曲线，其斜率的取值使每一格带来相同幅度的画面变化。两条曲线只作用于亮度，黑色和显示器峰值亮度的位置保持不变。后端从显示器的 EDID 读取峰值亮度，显示器未提供时使用 1000 nits。当 Contrast、Gamma、Saturation 均为默认值且增益为 1 时，后端移除该属性。色彩调整需要 `xprop`（SteamOS 默认包含）。没有 `xprop` 时，插件无法应用色彩调整和串流中的 Content Brightness 更改，并显示错误框。不过，HDR 串流本身以及串流开始时应用 Content Brightness 不需要 `xprop`。串流期间，后端用 `xprop -spy` 读取 gamescope 的 `GAMESCOPE_FOCUSED_APP_GFX`、`GAMESCOPE_FOCUSABLE_WINDOWS` 属性和 `CAPTUREHDR_HDR_VIEW` 属性。当前台游戏与串流窗口的游戏（PID 为串流客户端 PID 的窗口所属游戏）不同，或 CaptureHDR 插件显示其 HDR 截图查看器时（`CAPTUREHDR_HDR_VIEW = 1`），后端解除色彩调整 LUT，两个条件都消失后重新应用。当 Steam 界面在前台，或找不到串流窗口时，后端保持色彩调整。显示可视化期间，由 ReShade 效果（`adjust.fxh`）代替 LUT 以相同的计算调整色彩，因此可视化显示的是调整后的画面。后端通过 `gamescope_reshade` 协议发送调整值，无需重新编译效果即可生效。LUT 与效果不会同时应用。
13. **分析工具：** 插件通过 gamescope 的 `GAMESCOPE_RESHADE_EFFECT`、`GAMESCOPE_RESHADE_TECHNIQUE_IDX` 属性运行 `shaders/` 中自带的 ReShade 效果，以开启和关闭 HDR 调试可视化。波形与色域视图使用 `lilium__hdr_analysis.fx`，三种热力图使用 `heatmaps.fx`。开启可视化时，后端将着色器复制到 `~/.local/share/gamescope/reshade/` 下的 `Shaders/streamhdr` 和 `Textures/streamhdr`，卸载插件时删除。gamescope 应用没有 uniform 变量的效果时会崩溃，因此每个效果至少需要一个 uniform 变量。显示可视化期间，后端关闭 gamescope 的抢先放大（`upscale_preemptive`）。当前台游戏与串流窗口的游戏不同，或 CaptureHDR 的查看器正在显示时，后端会解除可视化。后端在插件启动时和串流开始时重新开启抢先放大。串流结束时可视化会关闭，下一次串流以关闭状态开始。波形与色域视图绘制数值框、色域图和波形（`analysis_layout.fxh`），数值框的文字使用由 `scripts/make-analysis-font.py` 预先绘制的纹理。后端从串流客户端日志（`/tmp/streaming_client.log`）、Steam 的 `console-linux.txt` 和 `host_gamut` 文件读取串流信息。
14. **防止反复恢复：** 如果 Steam 在 10 分钟内 3 次将 `streaming_client` 恢复为原文件，插件停止重新安装包装脚本并显示错误框。当用户更改 HDR Streaming 或重新加载插件时，插件重新尝试安装包装脚本。
15. **安全模式：** 从插件加载或 Steam 退出时起到安装包装脚本之前（最长 5 分钟），后端监视带有音量+键的输入设备（`/dev/input/event*`）。当用户按住音量+键 3 秒以上时，后端创建 `safe_mode` 文件，恢复原始的 `streaming_client`，然后停止事件监视。为了在其他程序 grab 输入设备时仍能察觉按键输入，后端在监视输入设备期间以 1 秒间隔轮询按键状态。当用户解除安全模式时，后端删除 `safe_mode` 文件，并照常开始等待安装包装脚本。
16. **弹出通知：** 插件显示三种弹出通知。插件在 Steam 界面显示之后显示安全模式通知和就绪通知（收到 Steam 的服务就绪信号 `App.WaitForServicesInitialized` 5 秒后，没有信号时为 20 秒后）。插件只在加载时启动一次该等待。
    - **安全模式：** 当插件以安全模式启动时，显示一次安全模式通知。
    - **未应用：** 当用户在包装脚本安装之前开始串流时，插件一检测到就显示“未应用”通知。插件不等待 Steam 界面就显示该通知，面板关闭时也会显示。插件在安全模式下不显示“未应用”通知。
    - **就绪：** 插件在 Steam 启动后首次就绪时显示一次就绪通知。插件在 Steam 窗口上留下已显示通知的标记，因此即使用户重新加载插件，也不会重复显示通知。当用户重启 Steam 时，插件会再次显示通知。插件在串流中不显示通知，在串流结束 2 秒后显示。如果在插件就绪前开始的串流在就绪前结束，插件一就绪就显示通知。插件在显示之前重新查询状态，如果正在串流或插件未处于就绪状态，则不显示通知，并在下次状态变化时重新判定。
17. **按游戏的配置文件：** 插件按游戏分别保存 Content Brightness、Contrast、Gamma、Saturation 的值。其他选项所有游戏共用 Global 值。
    - **识别游戏：** 后端根据包装脚本写入 `stream_event` 的 `--appid` 区分游戏，因为串流客户端进程的命令行在 `exec` 刚完成时读取可能仍为空。对于插件加载之前就在运行的串流，后端从 `/proc/<pid>/cmdline` 读取 `--appid`。当后端无法识别正在运行的游戏时，面板不显示配置文件菜单。前端从 Steam 库（`appStore`）读取游戏名称。
    - **保存：** 插件在 `settings.json` 的 `games` 项中按 appid 保存 Content Brightness、Contrast、Gamma、Saturation 的值。三个色彩值的键为 `contrast_level`、`gamma_level`、`saturation_level`。插件读取 1.3.10 及更早版本保存的 `contrast`、`gamma`、`saturation` 值时，会将其换算为 0～100 刻度。当用户开启配置文件开关时，插件复制当前的 Global 值创建该游戏的配置文件；当用户关闭开关时，插件删除配置文件。面板只在串流中显示该开关，安全模式下开关不起作用。
    - **应用：** 当串流的游戏有配置文件时，插件在串流期间读写配置文件的值，串流结束后使用 Global 值。后端向 `paper_white` 文件始终写入 Global 值。注入库在创建渲染器时读取该文件的值，因此后端将游戏的 Content Brightness 作为 LUT 增益（`游戏值 ÷ 串流开始时的 Global 值`）应用。
    - **重置：** 当用户在使用按游戏配置文件时按下 Reset All Settings，插件只将该游戏的配置文件恢复为默认值。其他情况下，插件只将 Global 设置恢复为默认值，保留游戏配置文件。
    - **滑块：** Steam 的滑块不会再次通知上次通知过的值。因此当值通过配置文件开关或重置等滑块操作以外的方式发生变化时，之后的滑块输入可能被忽略。面板在这种情况下重建滑块（`option-fields.tsx`）。

## 选项

| 选项 | 默认值 | 范围 | 备注 |
|---|---|---|---|
| HDR Streaming | 开 | 开 / 关 | 串流中无法更改，下次连接时生效 |
| FSR Upscaling | 开 | 开 / 关 | 串流中无法更改，下次连接时生效 |
| Frame Generation | 关 | 开 / 关 | 需要 LSFG-VK 和 Lossless Scaling，条件不满足时关闭，串流中无法更改，下次连接时生效 |
| 控制器叠加界面 | 自动 | 自动 / Start / Back / Guide / Y / 停用 | 保存在 Steam 的远程畅玩客户端设置和插件设置文件中，串流中无法更改，下次连接时生效 |
| Content Brightness | 200 nits | 80～480 nits，步长 10 nits | 串流中可更改 |
| Contrast | 50 | 0～100，步长 1 | 串流中可更改 |
| Gamma | 50 | 0～100，步长 1 | 串流中可更改 |
| Saturation | 50 | 0～100，步长 1 | 串流中可更改 |

用户可以将 Content Brightness、Contrast、Gamma、Saturation 单独保存到按游戏的配置文件中。当用户按下 Reset All Settings 时，插件将选项恢复为默认值（使用按游戏配置文件时仅恢复该配置文件）。不过，串流中进行重置时，插件不更改串流中无法更改的选项（HDR Streaming、FSR Upscaling、Frame Generation）的值。控制器叠加界面和 HDR 调试可视化不在 Reset All Settings 的范围内。即使用户删除插件，设置文件（`settings.json`）和 `StreamHDR` 配置文件仍会保留。

## 亮度计算

以下内容是在 Windows 主机和 SteamOS 3.10.1 上测试的结果。串流画面的亮度按以下顺序决定。

1. 主机游戏决定 HDR 内容的亮度（游戏设置中的最大亮度等）。
2. 主机 Windows 的 SDR 内容亮度（滑块值 s）将串流的参考白设为 `80 + 4 × s` nits。滑块为 50 时为 280 nits。
3. 串流客户端将主机的参考白按 Content Brightness 的亮度重新渲染。其结果是内容亮度变为 `Content Brightness ÷ 主机参考白` 倍，本文档将该比值称为 PW 校正。当主机的 SDR 内容亮度为 50、Content Brightness 为默认的 200 nits 时，PW 校正为 200 nits ÷ 280 nits ≈ 0.71。当用户降低主机的 SDR 内容亮度时，PW 校正增大，串流画面变亮；当用户提高该亮度时，串流画面变暗。
4. gamescope 乘以亮度滑块的增益后绘制画面。

主机游戏的最大亮度和纸白设置只改变主机的内容，不改变 PW 校正。

### 渲染上限

渲染上限是 HDR 内容所能具有的最高亮度的限制。它与显示器实际显示多少 nits 无关。超过该值的内容亮度全部绘制为同一种白色，从而产生削波。渲染上限与亮度滑块的增益成反比，为 `约 1850 nits ÷ 增益`，该计算式的测量误差约为 ±5%。

| 亮度滑块 | 增益 | 渲染上限 |
|---|---|---|
| 100 | 3.0 | 约 617 nits |
| 88 | 2.395 | 约 772 nits |
| 80 | 1.945 | 约 951 nits |
| 76 | 1.753 | 约 1055 nits |

当主机内容的亮度乘以 PW 校正后超过渲染上限时，会产生削波。例如，当主机的 SDR 内容亮度为 50、Content Brightness 为 200 nits 时，如果主机游戏的最大亮度为 800 nits，内容值约为 571 nits，因此在亮度滑块 100 时没有削波。如果最大亮度为 1000 nits，内容值约为 714 nits，因此会产生削波。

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
  gamescope.py               读取 gamescope 环境，设置、移除和监视 xprop 属性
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
  overlay-keep.ts            恢复和跟踪控制器叠加界面的保存值
  overlay-input.ts           将 Steam 界面是否覆盖串流画面告知后端
  analysis-tools.tsx         分析工具
  info-page.tsx              Plugin Info 页面
  status.ts                  后端状态和事件
  view.ts                    根据状态决定面板显示内容
  safe-toast.ts              安全模式通知
  missed-toast.ts            未应用通知
  ready-toast.ts             就绪通知
  locales/                   文案（以 en.ts 为基准，ko.ts、ja.ts、zh-CN.ts、zh-TW.ts）
shaders/                     分析工具的 ReShade 效果和纹理
backend/                     注入库源码（src/sdl_hdr_shim.c）和构建设置
preview/                     浏览器模拟页面（使用模仿 Steam UI 的 mock_steam.css）
scripts/                     package.sh（发布 zip）、install.sh（终端安装）、install-dev.sh（安装到设备）
tests/                       后端单元测试
docs/                        疑难解答和开发信息文档
```

插件在设备上创建或修改以下文件。

| 路径 | 内容 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | 包装脚本（原文件为 `streaming_client.real`） |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 注入库 |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming 标志（文件存在时开启） |
| `~/.local/share/decky-stream-hdr/safe_mode` | 安全模式标志（文件存在时为安全模式） |
| `~/.local/share/decky-stream-hdr/lsfg` | 帧生成标志（文件存在时开启；LSFG-VK 版本和已确认文件的状态） |
| `~/.local/share/decky-stream-hdr/host_gamut` | 注入库记录的主机视频色域 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness 值 |
| `~/.local/share/decky-stream-hdr/stream_event` | 包装脚本记录的串流开始事件 |
| `~/.local/share/decky-stream-hdr/upscale` | 分辨率调整标志（文件存在时包装脚本在 `:1` 上运行串流客户端） |
| `~/.local/share/decky-stream-hdr/stream_screen` | 包装脚本用来告知当前串流运行在 `:1` 的文件 |
| `~/.local/share/decky-stream-hdr/stream_white` | 当前串流开始时的 Content Brightness |
| `~/.local/share/decky-stream-hdr/input_block` | 阻断串流输入期间的后端 PID |
| `~/.local/share/decky-stream-hdr/luts/` | 色彩调整 LUT 文件 |
| `~/.local/share/gamescope/reshade/{Shaders,Textures}/streamhdr/` | 分析工具的 ReShade 效果和纹理 |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | 选项值、按游戏配置文件、控制器叠加界面的值 |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK 的配置文件（插件只添加 `StreamHDR` 配置文件） |

## 开发命令

开发者用以下命令安装前端依赖，并执行类型检查、后端单元测试和前端构建。

```bash
yarn install
yarn typecheck    # 类型检查
yarn test         # 后端单元测试（unittest）
yarn build        # 前端构建（dist/）
yarn serve        # 浏览器模拟页面：http://localhost:5173/（用 Language 选择或 ?lang=en, ko, ja, zh-CN, zh-TW）
```

浏览器模拟页面是对 Decky 和 Steam UI 的仿制，间距和字体可能与实际不同。开发者需要在设备上确认画面的最终外观。

注入库只能在 Linux 上构建，因此开发者在 Linux 机器上制作发布 zip。

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

开发者在发布时将 `release/` 中的三个文件上传到 GitHub Releases。这三个文件是 `decky-stream-hdr-<version>.zip`、其校验和文件 `decky-stream-hdr-<version>.zip.sha256`，以及终端安装脚本 `install.sh`。`install.sh` 下载最新发布的 zip 并核对校验和，然后通过 Decky Loader 的本地 API 请求安装插件，因此用户不需要开启 Decky 的开发者模式。如果插件已经安装，`install.sh` 会将插件更新到最新版本。

开发者先将新版本以预发布形式发布，实际使用后再升级为正式版本。

1. 开发者用 `gh release create v<version> --prerelease` 发布三个文件。预发布版本不会被设为最新版本，因此 README 中的安装命令仍安装上一个正式版本。
2. 在测试预发布版本的设备上，指定要安装的版本。

    ```bash
    curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/download/v<version>/install.sh | STREAMHDR_VERSION=<version> sh
    ```

3. 测试中发现错误时，开发者删除预发布版本及其标签（`gh release delete v<version> --cleanup-tag`），修复后以新的版本号重新发布。已发布的文件不做替换。
4. 没有问题时，开发者不重新构建，直接将预发布版本升级（`gh release edit v<version> --prerelease=false --latest`）。

开发期间，开发者可以在设备上拉取仓库，用以下命令构建插件并安装到 Decky。安装脚本在执行过程中会要求输入 `sudo` 密码。

```bash
git pull
sh scripts/install-dev.sh
```

## 手动恢复

如果无法删除插件，或 Steam 更新画面反复出现、游戏模式无法启动，请通过 SSH 或 TTY 连接设备，依次执行以下命令。

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

如果上面第二条命令（`mv`）提示“文件不存在”的错误，说明 `streaming_client` 已经恢复为原文件，请跳过该命令。

## 多语言支持

插件的 UI 和信息页面支持英语、韩语、日语、简体中文和繁体中文，README 和文档也以这五种语言提供。UI 和信息页面的文案位于 `src/locales/` 的 `en.ts`（基准语言）、`ko.ts`、`ja.ts`、`zh-CN.ts`、`zh-TW.ts`。插件根据 Steam 的语言设置决定显示语言，不支持的语言显示为英语。翻译文案时，请将 Steam 使用的术语按照该语言 Steam 界面的写法翻译，OLED、HDR 等以英文通用的技术术语用英文书写。UI 和信息页面的日语、中文说明文字由 `src/word-breaks.ts` 按词换行。如果某个术语被拆成两行，请将该术语添加到 `src/word-breaks.ts` 的列表中。添加新语言时，请创建 `src/locales/<语言>.ts` 并在 `src/locales/index.ts` 中注册。信息页面的文案需要与 [README](../README.zh-CN.md) 的介绍段落，以及从“使用方法”到“已知问题”的内容保持一致（信息页面不含安装方法）。信息页面不放入[疑难解答](TROUBLESHOOTING.zh-CN.md)的内容，而是指向 GitHub 上的文档。
