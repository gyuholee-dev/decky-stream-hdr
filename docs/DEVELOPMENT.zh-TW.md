# 開發資訊

[README](../README.zh-TW.md) · [English](DEVELOPMENT.md) · [한국어](DEVELOPMENT.ko.md) · [日本語](DEVELOPMENT.ja.md) · [简体中文](DEVELOPMENT.zh-CN.md)

## 開發環境

開發本專案需要 Node.js、yarn（1.x）與 Python 3。建置注入函式庫時還需要 Linux 上的 `make` 與 `gcc`。

## 測試環境

- 用戶端裝置：Lenovo Legion Go 2 OLED
- 用戶端系統：SteamOS 3.10.1、CachyOS（截至 2026 年 12 月 8 日：gamescope 3.17.0、核心 7.3.7、mesa 26.3.1），兩個系統皆在遊戲模式下測試
- 主機：AMD Ryzen 9 9950X3D、NVIDIA RTX 5090、Windows 11 Pro 26H2、GeForce Game Ready Driver 621.47
- 外接螢幕：LG 45GX950A（USB-C）、Samsung G80SD（HDMI 2.1）
- 網路：2.5GbE 有線連線、5GHz Wi-Fi 連線、關閉 MLO 的 6GHz Wi-Fi 連線
- 在其他裝置與系統環境中，外掛程式可能無法運作或運作不穩定。

## 設計原則

- **外掛程式修改的系統檔案只有 `streaming_client` 一個。** 外掛程式一律將原始的 `streaming_client` 以 `streaming_client.real` 的名稱保存在同一資料夾。當使用者移除外掛程式或 Steam 結束時，外掛程式將原始檔案還原為原本的名稱。
- **外掛程式考量 Steam 的檔案檢查，決定放在 `streaming_client` 位置的 shell 指令稿（包裝指令稿）的安裝時機，以及原始 `streaming_client` 的還原時機。** Steam 每次啟動都會檢查 `streaming_client` 的大小。如果該檔案的大小與 Steam 記錄的原始檔案大小不同，Steam 會執行更新，將 `streaming_client` 還原為原始檔案後自行重新啟動。如果外掛程式此時立刻重新安裝包裝指令稿，Steam 會一再重複同樣的流程（包裝指令稿還原迴圈），遊戲模式可能無法開機。因此，外掛程式在 Steam 結束時先還原原始的 `streaming_client`，並在 Steam 啟動一段時間後才安裝包裝指令稿。
- **後端以事件驅動方式運作，而不是輪詢。** 後端用 `inotify` 偵測檔案變更，用 `pidfd` 偵測行程結束，不使用計時器輪詢。只有在 Steam 未執行時，後端才以指數退避（exponential backoff）的方式重新確認 Steam 是否在執行。
- **外掛程式的所有功能僅用於串流。** 包裝指令稿只參與 `streaming_client` 的執行。外掛程式在串流開始時套用色彩調整，在串流結束時移除。因此外掛程式的功能不影響本機遊戲。當串流仍然存在而另一個遊戲來到前景時（在執行中的串流之上啟動了另一個遊戲），後端也會解除色彩調整。
- **外掛程式只在遊戲模式下運作。** 在 Steam 不經由 gamescope 執行的桌面模式（包括 Big Picture）中，外掛程式不安裝包裝指令稿，若包裝指令稿仍存在，則還原原始的 `streaming_client`。在此模式下，外掛程式不進行色彩調整、LSFG-VK 設定變更、安全模式按鍵偵測、選項變更與彈出通知顯示，面板上只顯示提示文字。如果 Steam 行程的環境中沒有 `GAMESCOPE_WAYLAND_DISPLAY`，後端判定為桌面模式。
- **外掛程式將選項定義集中於一處。** 外掛程式選項的範圍、級距、預設值以及串流中是否鎖定只寫在 `py_modules/streamhdr/options.json`，由前端、後端與瀏覽器模擬頁面共同讀取該檔案。

## 運作方式

1. **安裝包裝指令稿：** 外掛程式將原始的 `streaming_client` 保存為 `streaming_client.real`，並在原位置放置名為 `streaming_client` 的 shell 指令稿（包裝指令稿）。若不是遊戲模式（沒有 `GAMESCOPE_WAYLAND_DISPLAY`），包裝指令稿不做任何處理，直接 `exec` 原始程式。在遊戲模式下，若存在注入函式庫（`sdl_hdr_shim.so`），包裝指令稿一律將該函式庫指定到 `LD_PRELOAD`。若沒有 HDR Streaming 旗標（`enabled`），包裝指令稿設定 `STREAMHDR_NO_HDR`，使注入函式庫不執行 HDR 行為。接著包裝指令稿在 `stream_event` 檔案寫入 `start <pid> <appid>`（僅有 `--appid` 引數時包含 `appid`），並 `exec` 原始程式。無論選項設定如何，外掛程式都會安裝包裝指令稿；包裝指令稿每次執行時依旗標檔案決定是否開啟 HDR、解析度調整與畫格生成。
2. **要求 HDR：** Linux 版 Steam 向 X11 上的 SDL 查詢螢幕是否為 HDR，但一律得到 `false`，因此向主機要求 SDR。所以注入函式庫（`backend/src/sdl_hdr_shim.c`）對 `SDL.display.HDR_enabled` 查詢回傳 `true`，使 Steam 向主機要求 HDR。當使用者在串流中變更效能重疊資訊等串流設定時，串流用戶端會查詢視窗的 `SDL.window.HDR_enabled`。注入函式庫對此查詢也回傳 `true`，避免算繪器切換為 SDR。
3. **Content Brightness：** X11 上的 SDL 算繪器以 80 nits 作為 SDR 白色基準，因此串流畫面偏暗。注入函式庫在串流用戶端建立算繪器之前，將視窗屬性 `SDL.window.SDR_white_level` 設為 `Content Brightness ÷ 80`。此屬性的值在建立串流的第一個算繪器時決定，之後建立的算繪器也使用相同的值。因此當使用者在串流中變更 Content Brightness 時，後端不更動算繪器，而是將增益（`目前值 ÷ 串流開始時的值`）乘到色彩調整 LUT 上來反映變更。算繪器的色彩增益（`SDL_SetRenderColorScale`）在外接螢幕等情況下不會反映到畫面上，因此不使用。後端將串流開始時的 Content Brightness 與串流用戶端的 PID 一起儲存到 `stream_white` 檔案。如此即使使用者在串流中重新啟動 Decky，後端仍以相同的基準計算增益。
4. **解析度調整（FSR Upscaling）：** 串流用戶端自行將串流畫面放大或縮小到螢幕尺寸進行算繪，因此 gamescope 的縮放器（FSR、快速存取選單的縮放模式與縮放濾鏡）不會套用到串流畫面。當使用者開啟 HDR Streaming 與 FSR Upscaling 時，外掛程式依下列方式讓 gamescope 像處理本機遊戲一樣放大或縮小串流畫面。
    - **在遊戲用的 X 畫面上執行：** 串流視窗原本顯示在與 Steam UI 相同的 X 畫面（`:0`）上。若外掛程式變更該畫面的尺寸，快速存取選單也會受影響而被裁切。因此外掛程式建立 `upscale` 旗標檔案。當此旗標存在時，包裝指令稿在執行遊戲的第二個 X 畫面（`:1`）執行串流用戶端，並寫入 `stream_screen` 檔案告知外掛程式。Steam 容器內沒有 `:1` 的通訊端檔案，因此包裝指令稿在抽象通訊端清單（`/proc/net/unix`）中確認 `:1` 是否存在。若 `:1` 不存在，包裝指令稿在 `:0` 執行串流用戶端，外掛程式也不變更解析度。
    - **指定解析度：** 當 Steam 的解析度限制（`localconfig.vdf` 中的 `ClientConfig`，欄位 2 與 3）與螢幕解析度不同時，後端在串流開始時以 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 屬性將 `:1` 的解析度指定為限制值。串流結束時，後端將 `:1` 的解析度還原為結束當時的畫面尺寸。因此即使使用者在串流中連接或中斷螢幕，`:1` 也會還原為符合目前畫面的解析度。後端將 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 屬性的最後一個值指定為 `1`，因為該值為 `0` 時 gamescope 會將解析度限縮到螢幕尺寸，大於螢幕的解析度不會生效。
    - **配合影像尺寸：** 解析度限制只是影像尺寸的上限，因此當主機畫面的比例與限制值的比例不同時，主機傳送的影像會小於限制值（例如，限制值為 3840x2160 時，16:10 主機傳送 2560x1600）。如果後端讓 `:1` 保持限制值的解析度，串流用戶端會在影像左右加上黑邊，gamescope 將該畫面配合 16:10 顯示器時又會在上下加上黑邊。因此後端只在串流期間以 `inotify` 監看串流用戶端記錄檔，當記錄中的 `Video size` 變化時，將 `:1` 的解析度指定為影像尺寸。此處理只適用於因限制值與顯示解析度不同、由後端指定了 `:1` 解析度的串流。
    - **縮放模式：** 當 Steam 的解析度限制小於螢幕解析度時，gamescope 依快速存取選單中選擇的縮放模式放大串流畫面。當 gamescope 將大於螢幕的 16:9 串流縮小以符合 16:10 畫面時，自動、置中、符合三種模式得到的畫面相同，上下皆有黑邊。
5. **Steam 畫面覆蓋期間的輸入阻擋：** 使用者在串流中開啟 Steam 選單或快速存取選單，是為了操作 Steam 畫面。然而，當串流用戶端在遊戲用的 X 畫面（`:1`）上執行時，即使 `:0` 上開啟了 Steam 選單，串流用戶端仍會持續向主機傳送控制器輸入。結果，使用者操作選單的輸入也會傳到主機上的遊戲或程式，主機上會執行使用者並未打算進行的動作。本機遊戲的輸入由 Steam 在虛擬控制器階段阻擋，但串流用戶端直接讀取控制器，因此 Steam 的阻擋對它不起作用。所以外掛程式在 Steam 畫面覆蓋串流畫面期間阻擋串流用戶端的輸入。
    - **偵測：** 前端（`overlay-input.ts`）以 `observe_` 訂閱保存 Steam 畫面狀態（`CompositionStateStore.m_eLatestCompositionState`）的 MobX 可觀察物件，不定時讀取該值。Steam 可能較晚建立這個儲存物件或重新建立，因此前端在遊戲啟動或結束時以及焦點移動時重新確認訂閱對象。當該值不是 0（沒有覆蓋）、1（通知）或 4（螢幕鍵盤）時，前端通知後端 Steam 畫面已覆蓋串流。如果此時有在 `:1` 上執行的串流，後端將自身的 PID 寫入 `input_block` 檔案。注入函式庫只在該檔案所寫 PID 的行程存活期間封鎖輸入。這個儲存物件不是 Steam 的公開介面，因此前端找不到它時，輸入不會被封鎖。Steam 選單中的下拉選擇框關閉時，即使選單仍然開啟，該值也會有約 12ms 變為 0。如果此時解除封鎖，仍按著的按鍵會傳到主機，因此前端只在未覆蓋狀態持續超過 0.15 秒時才通知解除。覆蓋則立即通知。
    - **內建控制器：** 串流用戶端以 `SDL_hid_read_timeout` 讀取內建控制器的狀態報告（Steam Deck 格式）。注入函式庫將此報告中的按鍵、觸控板、角速度、扳機、搖桿與觸控板壓力的值遮罩為 0 後傳給串流用戶端。因此使用者開啟 Steam 選單時正在按住的輸入在主機上也會被放開。阻擋輸入期間，注入函式庫不將其他格式的報告傳給串流用戶端。
    - **關閉選單的按鍵：** 當使用者以 B 鍵等按鍵關閉 Steam 畫面時，封鎖解除後該鍵仍處於按下狀態，主機會將其當作新的輸入。因此注入函式庫在使用者放開之前，不傳遞封鎖期間新按下的 A、B、X、Y。封鎖開始前就一直按住的 A、B、X、Y 以及其他所有輸入，在封鎖解除後立即傳遞。這與 Steam 在本機遊戲中只過濾 A、B、X、Y 的行為一致。此處理適用於內建控制器的狀態回報。
    - **解除 Steam 的按鍵重複：** 當使用者按住方向鍵並觸控畫面關閉 Steam 畫面時，串流中 Steam 畫面收不到放開按鍵的訊號，方向重複和音效會持續。因此 Steam 畫面關閉時，前端清除 `FocusNavController` 中每個輸入來源的按鍵重複計時器。
    - **SDL 事件：** 串流用戶端透過 `SDL_PollEvent` 與 `SDL_AddEventWatch` 的回呼接收 SDL 事件，因此注入函式庫對兩條路徑的事件都進行篩選。外接控制器的輸入經由監看回呼傳入。阻擋輸入期間，注入函式庫丟棄按下與移動事件，將搖桿與扳機事件的值改為 0，按鍵與鍵盤的放開事件則照常傳遞。不過，若使用者按住外接控制器的按鍵開啟選單，注入函式庫不會代替使用者產生該按鍵的放開事件。
6. **控制器內嵌介面：** 在遊戲模式中，Steam 不在畫面上顯示控制器內嵌介面快速鍵設定，並以 `--controller-overlay-hotkey none` 執行串流用戶端。在 Legion Go 2 上，因虛擬鍵盤之故，內嵌介面快速鍵的預設值為 ESC，使用者無法開啟串流選單。外掛程式透過 `SteamClient.RemotePlay` 讀寫遠端暢玩用戶端設定（protocol buffer 的欄位 16），將使用者選擇的快速鍵儲存到 Steam。快速存取面板沒有 `SteamClient.RemotePlay`，因此外掛程式從開啟面板的主頁面（`window.opener`）取得此物件。包裝指令稿（v5）以 Steam 透過 `--settingsdata` 引數傳來的已儲存快速鍵取代 `--controller-overlay-hotkey none` 引數後執行原始程式。若已儲存的快速鍵為自動或不存在，包裝指令稿不變更 Steam 給的引數。串流用戶端只在啟動時讀取一次快速鍵，因此使用者無法在串流中變更快速鍵。外掛程式也將使用者選擇的快速鍵儲存到 `settings.json`。外掛程式啟動時若 Steam 的值與儲存的值不同，外掛程式將儲存的值重新套用到 Steam。之後當 Steam 的值變更時，外掛程式儲存新的值（`overlay-keep.ts`）。
7. **畫格生成：** 外掛程式的畫格生成支援 LSFG-VK 2（Decky LSFG-VK 0.15，DLL 為 `lsfg-vk.dll`）與 LSFG-VK 1（0.12，`Lossless.dll`），依設定檔案（`~/.config/lsfg-vk/conf.toml`）的 `version` 區分兩個版本。兩個版本都需要 Lossless Scaling 的 `lsfg-vk` 分支才能運作。判定畫格生成是否可用並處理設定檔的程式碼位於 `py_modules/streamhdr/lsfg.py`。
    - **專用設定檔：** LSFG-VK 2 以本裝置安裝的遊戲為基準建立設定檔清單，因此只安裝在主機上的遊戲沒有設定檔。所以外掛程式加入 `StreamHDR` 設定檔（`multiplier = 2`、`flow_scale = 0.8`），並在所有串流中使用此設定檔。LSFG-VK 在清單中顯示 `active_in` 裡有一個數字 ID 的設定檔，因此外掛程式在 `active_in` 中填入一個與本裝置遊戲不重複的 non-Steam 範圍 ID（`4058817317`）。若 `StreamHDR` 設定檔已經存在，外掛程式不覆寫其設定值，僅在缺少 `active_in` 時填入。外掛程式不修改設定檔案的其餘部分。另外，為了保留使用者調整過的值，外掛程式在更新或移除外掛程式時也不刪除此設定檔。使用 LSFG-VK 1 時，外掛程式不建立設定檔，而是使用 LSFG-VK 中選定的 `current_profile`。
    - **可用性判定：** LSFG-VK 載入到無法運作的 DLL 時會終止程式，而串流用戶端以這種方式終止時整個系統會當機。因此外掛程式只在下表中的條件一項都不符合時才開啟畫格生成。只要符合任一條件，無論 Frame Generation 開關處於何種狀態，外掛程式都會關閉畫格生成，並在面板上顯示該條件的提示文字。

        | 代碼 | 條件 |
        |---|---|
        | `lsfg_missing` | 缺少 LSFG-VK 的 Vulkan 層資訊清單或函式庫 |
        | `config_missing` | 沒有設定檔案或 `version`（LSFG-VK 1 也包含沒有 `current_profile` 的情況） |
        | `engine_mismatch` | LSFG-VK 設定檔案的 `version` 與已安裝的 LSFG-VK 版本不同 |
        | `ls_missing` | 沒有 Lossless Scaling |
        | `ls_updating` | `appmanifest` 中的 `StateFlags` 不是 `4`（安裝完成）。附加了 `32`（檔案遺失）的值仍然允許：`lsfg-vk` 分支沒有可執行程式，嘗試啟動時 Steam 會留下該標記。 |
        | `ls_branch` | `BetaKey` 不是 `lsfg-vk` |
        | `dll_missing` | 沒有 DLL 檔案（設定中的 `dll` 路徑，未指定路徑時為 Lossless Scaling 資料夾） |
        | `probe_failed` | 僅限 LSFG-VK 1。以 `vulkaninfo` 檢查時著色器擷取失敗 |
        | `steam_restart` | 執行中的 Steam 的執行階段環境中沒有 LSFG-VK 層。Steam 只提供啟動時已安裝的 Vulkan 層，因此若使用者在此之後安裝了 LSFG-VK，需重新啟動 Steam 才會套用到串流 |

        後端在外掛程式載入時、使用者開啟面板或變更 Frame Generation 時、監看的檔案變更時、串流用戶端執行時重新判定畫格生成是否可用。後端在串流中不進行判定。
    - **旗標與再次確認：** 當畫格生成可以開啟時，後端寫入 `lsfg` 旗標檔案。第一行寫入 LSFG-VK 版本（`v1` 或 `v2`），後續各行寫入已確認的函式庫與 DLL 的 `路徑|大小|修改時間`。包裝指令稿在開始串流之前將這些資訊與實際檔案再次核對，任何一項不同時，以不含畫格生成的方式啟動串流用戶端。包裝指令稿在 Steam 的執行階段環境內執行，因此也會確認該環境中的層清單（`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`）。後端透過 `steamrt64/steam` 行程的 `/proc/<pid>/root` 讀取同一清單。當後端無法讀取該清單時，不會以清單條件為由關閉畫格生成。
    - **套用：** 在開啟畫格生成的串流中，包裝指令稿指定環境變數。使用 LSFG-VK 2 時指定 `LSFGVK_PROFILE=StreamHDR`，使用 LSFG-VK 1 時指定 `LSFG_PROCESS=<current_profile>`，兩種情況都設定 `STREAMHDR_LSFG=1`。在不開啟畫格生成的串流中，包裝指令稿指定 `DISABLE_LSFGVK=1`，因為 LSFG-VK 2 是作用於所有 Vulkan 程式的層。
    - **串流中變更設定：** LSFG-VK 只有在自身設定檔案變更後應用程式重建 swapchain 時才讀取新值，但串流用戶端不會重建 swapchain。因此當設定了 `STREAMHDR_LSFG` 時，注入函式庫監看 LSFG-VK 設定檔案（`LSFGVK_CONFIG`、`LSFG_CONFIG` 或預設路徑）的變更，並短暫切換 VSync，促使串流用戶端重建 swapchain。
8. **記錄色域：** 注入函式庫將串流用戶端建立的影像（YCbCr）紋理的色域與傳遞函數記錄到 `host_gamut` 檔案。
9. **安裝時機：** 外掛程式只在 Steam 執行時安裝包裝指令稿。當可以確定 `streaming_client` 處於原始狀態時（外掛程式載入時即為原始檔案，或 Steam 結束時外掛程式已將其還原），外掛程式在 Steam 啟動 15 秒後安裝包裝指令稿。像強制斷電那樣 Steam 可能在包裝指令稿仍存在的情況下啟動時，外掛程式考量 Steam 還原 `streaming_client` 並重新啟動所需的時間，等待 30 秒。即使使用者在這段等待時間內從面板變更選項，外掛程式也不立即安裝包裝指令稿，只儲存設定。當包裝指令稿與注入函式庫已安裝，且沒有錯誤、未處於安全模式時，外掛程式判定為「已就緒」。
10. **Steam 結束時還原：** 後端以 `pidfd` 監看 `steamrt64/steam` 行程，在 Steam 的最上層用戶端結束時立即還原原始的 `streaming_client`。像結束遊戲時一併終止的行程那樣，由執行中的 Steam 用戶端啟動的子行程，其父行程仍然存在，因此後端不將其結束視為 Steam 結束。因為若後端看到子行程結束就還原原始檔案，會在 Steam 仍執行時拿掉包裝指令稿。這種情況下，外掛程式在重新安裝包裝指令稿之前的 15 秒內未就緒，期間開始的串流不會套用外掛程式的功能。每當被監看的行程結束，後端都將該行程的父行程與命令列開頭記入記錄檔。每當 Steam 結束，後端還會預約一次包裝指令稿的安裝檢查。像桌面模式那樣，在原始 `streaming_client` 已經位於原位置的狀態下 Steam 結束時，檔案不會發生變化，因此若不預約檢查，下一次執行的遊戲模式 Steam 就不會安裝包裝指令稿。
11. **偵測串流：** 後端讀取包裝指令稿寫入 `stream_event` 檔案的內容得知串流開始，串流用戶端行程的結束則用 `pidfd` 偵測。後端以 `status` 事件將串流的開始與結束傳給面板，面板用此資訊顯示提示方塊並鎖定選項。為了找出在包裝指令稿安裝之前開始的串流，後端用 `inotify` 偵測 `streaming_client` 檔案被開啟。當檔案被開啟時，後端在 1 秒後確認執行中的串流用戶端的函式庫清單裡是否有注入函式庫。若沒有注入函式庫，後端將 `status` 的 `stream` 回報為「未套用」（`missed`），該行程的結束同樣用 `pidfd` 偵測。後端將在桌面模式下執行的串流用戶端排除在偵測對象之外。
12. **色彩調整：** 後端依 Contrast、Gamma、Saturation 的值與 Content Brightness 的變化量（增益）產生 17×17×17 的 3D LUT（`.cube`），並以 `xprop` 將此 LUT 指定到 gamescope 的 `GAMESCOPE_COLOR_LOOK_PQ` 屬性。後端為每種設定組合寫入一個 `look_pq_v5_s###_c###_g###_p###_b###_m#####.cube` 檔案，並刪除未使用的檔案。Contrast、Gamma、Saturation 的範圍為 0～100，50 表示不做任何變更。Gamma 將黑色與螢幕峰值亮度之間的 PQ 訊號中點在該區間的 25% 到 75% 之間上移（大於 50）或下移，並使冪函數曲線通過該中點。Contrast 是 PQ 訊號上以 Content Brightness 的 13% 為中間調中心的 S 形曲線，其斜率的取值使每一格帶來相同幅度的畫面變化。兩條曲線只作用於亮度，黑色與螢幕峰值亮度的位置維持不變。後端從螢幕的 EDID 讀取峰值亮度，螢幕未提供時使用 1000 nits。當 Contrast、Gamma、Saturation 皆為預設值且增益為 1 時，後端移除該屬性。色彩調整需要 `xprop`（SteamOS 預設包含）。沒有 `xprop` 時，外掛程式無法套用色彩調整與串流中的 Content Brightness 變更，並顯示錯誤方塊。不過，HDR 串流本身以及串流開始時套用 Content Brightness 不需要 `xprop`。串流期間，後端用 `xprop -spy` 讀取 gamescope 的 `GAMESCOPE_FOCUSED_APP_GFX`、`GAMESCOPE_FOCUSABLE_WINDOWS` 屬性和 `CAPTUREHDR_HDR_VIEW` 屬性。當前景遊戲與串流視窗的遊戲（PID 為串流用戶端 PID 的視窗所屬遊戲）不同，或 CaptureHDR 外掛程式顯示其 HDR 螢幕截圖檢視器時（`CAPTUREHDR_HDR_VIEW = 1`），後端解除色彩調整 LUT，兩個條件都消失後重新套用。當 Steam 介面在前景，或找不到串流視窗時，後端保持色彩調整。顯示可視化期間，由 ReShade 效果（`adjust.fxh`）代替 LUT 以相同的計算調整色彩，因此可視化顯示的是調整後的畫面。後端透過 `gamescope_reshade` 協定傳送調整值，不需重新編譯效果即可生效。LUT 與效果不會同時套用。
13. **分析工具：** 外掛程式透過 gamescope 的 `GAMESCOPE_RESHADE_EFFECT`、`GAMESCOPE_RESHADE_TECHNIQUE_IDX` 屬性執行 `shaders/` 中內附的 ReShade 效果，以開啟與關閉 HDR 調整可視化。波形與色域檢視使用 `lilium__hdr_analysis.fx`，三種熱度圖使用 `heatmaps.fx`。開啟可視化時，後端將著色器複製到 `~/.local/share/gamescope/reshade/` 下的 `Shaders/streamhdr` 與 `Textures/streamhdr`，解除安裝外掛程式時刪除。gamescope 套用沒有 uniform 變數的效果時會當掉，因此每個效果至少需要一個 uniform 變數。顯示可視化期間，後端關閉 gamescope 的預先升頻（`upscale_preemptive`）。當前景遊戲與串流視窗的遊戲不同，或 CaptureHDR 的檢視器正在顯示時，後端會解除可視化。後端在外掛程式啟動時和串流開始時重新開啟預先升頻。串流結束時可視化會關閉，下一次串流以關閉狀態開始。波形與色域檢視繪製數值框、色域圖和波形（`analysis_layout.fxh`），數值框的文字使用由 `scripts/make-analysis-font.py` 預先繪製的紋理。後端從串流用戶端記錄檔（`/tmp/streaming_client.log`）、Steam 的 `console-linux.txt` 與 `host_gamut` 檔案讀取串流資訊。
14. **防止反覆還原：** 若 Steam 在 10 分鐘內 3 次將 `streaming_client` 還原為原始檔案，外掛程式停止重新安裝包裝指令稿並顯示錯誤方塊。當使用者變更 HDR Streaming 或重新載入外掛程式時，外掛程式重新嘗試安裝包裝指令稿。
15. **安全模式：** 從外掛程式載入或 Steam 結束時起到安裝包裝指令稿之前（最長 5 分鐘），後端監看具有音量＋鍵的輸入裝置（`/dev/input/event*`）。當使用者按住音量＋鍵 3 秒以上時，後端建立 `safe_mode` 檔案，還原原始的 `streaming_client`，然後停止事件監看。為了在其他程式 grab 輸入裝置時仍能察覺按鍵輸入，後端在監看輸入裝置期間以 1 秒間隔輪詢按鍵狀態。當使用者解除安全模式時，後端刪除 `safe_mode` 檔案，並照常開始等待安裝包裝指令稿。
16. **彈出通知：** 外掛程式顯示三種彈出通知。外掛程式在 Steam 畫面顯示之後顯示安全模式通知與就緒通知（收到 Steam 的服務就緒訊號 `App.WaitForServicesInitialized` 5 秒後，沒有訊號時為 20 秒後）。外掛程式只在載入時啟動一次此等待。
    - **安全模式：** 當外掛程式以安全模式啟動時，顯示一次安全模式通知。
    - **未套用：** 當使用者在包裝指令稿安裝之前開始串流時，外掛程式一偵測到就顯示「未套用」通知。外掛程式不等待 Steam 畫面就顯示此通知，面板關閉時也會顯示。外掛程式在安全模式下不顯示「未套用」通知。
    - **就緒：** 外掛程式在 Steam 啟動後首次就緒時顯示一次就緒通知。外掛程式在 Steam 視窗上留下已顯示通知的標記，因此即使使用者重新載入外掛程式，也不會重複顯示通知。當使用者重新啟動 Steam 時，外掛程式會再次顯示通知。外掛程式在串流中不顯示通知，在串流結束 2 秒後顯示。若在外掛程式就緒前開始的串流在就緒前結束，外掛程式一就緒就顯示通知。外掛程式在顯示之前重新查詢狀態，若正在串流或外掛程式未處於就緒狀態，則不顯示通知，並在下次狀態變更時重新判定。
17. **個別遊戲設定檔：** 外掛程式依遊戲分別儲存 Content Brightness、Contrast、Gamma、Saturation 的值。其他選項所有遊戲共用 Global 值。
    - **辨識遊戲：** 後端依包裝指令稿寫入 `stream_event` 的 `--appid` 區分遊戲，因為串流用戶端行程的命令列在 `exec` 剛完成時讀取可能仍是空的。對於外掛程式載入之前就在執行的串流，後端從 `/proc/<pid>/cmdline` 讀取 `--appid`。當後端無法辨識正在執行的遊戲時，面板不顯示設定檔選單。前端從 Steam 收藏庫（`appStore`）讀取遊戲名稱。
    - **儲存：** 外掛程式在 `settings.json` 的 `games` 項目中依 appid 儲存 Content Brightness、Contrast、Gamma、Saturation 的值。三個色彩值的鍵為 `contrast_level`、`gamma_level`、`saturation_level`。外掛程式讀取 1.3.10 及更早版本儲存的 `contrast`、`gamma`、`saturation` 值時，會將其換算為 0～100 刻度。當使用者開啟設定檔開關時，外掛程式複製目前的 Global 值建立該遊戲的設定檔；當使用者關閉開關時，外掛程式刪除設定檔。面板只在串流中顯示此開關，安全模式下開關不運作。
    - **套用：** 當串流的遊戲有設定檔時，外掛程式在串流期間讀寫設定檔的值，串流結束後使用 Global 值。後端對 `paper_white` 檔案一律寫入 Global 值。注入函式庫在建立算繪器時讀取該檔案的值，因此後端將遊戲的 Content Brightness 以 LUT 增益（`遊戲值 ÷ 串流開始時的 Global 值`）套用。
    - **重設：** 當使用者在使用個別遊戲設定檔時按下 Reset All Settings，外掛程式只將該遊戲的設定檔還原為預設值。其他情況下，外掛程式只將 Global 設定還原為預設值，保留遊戲設定檔。
    - **滑桿：** Steam 的滑桿不會再次通知上次通知過的值。因此當值以設定檔開關或重設等滑桿操作以外的方式變更時，之後的滑桿輸入可能被忽略。面板在這種情況下重建滑桿（`option-fields.tsx`）。

## 選項

| 選項 | 預設值 | 範圍 | 備註 |
|---|---|---|---|
| HDR Streaming | 開 | 開 / 關 | 串流中無法變更，下次連線起套用 |
| FSR Upscaling | 開 | 開 / 關 | 串流中無法變更，下次連線起套用 |
| Frame Generation | 關 | 開 / 關 | 需要 LSFG-VK 與 Lossless Scaling，條件不符時關閉，串流中無法變更，下次連線起套用 |
| 控制器內嵌介面 | 自動 | 自動 / Start / Back / Guide / Y / 停用 | 儲存在 Steam 的遠端暢玩用戶端設定與外掛程式設定檔案，串流中無法變更，下次連線起套用 |
| Content Brightness | 200 nits | 80～480 nits，級距 10 nits | 串流中可變更 |
| Contrast | 50 | 0～100，級距 1 | 串流中可變更 |
| Gamma | 50 | 0～100，級距 1 | 串流中可變更 |
| Saturation | 50 | 0～100，級距 1 | 串流中可變更 |

使用者可以將 Content Brightness、Contrast、Gamma、Saturation 分別儲存到個別遊戲設定檔。當使用者按下 Reset All Settings 時，外掛程式將選項還原為預設值（使用個別遊戲設定檔時僅還原該設定檔）。不過，串流中進行重設時，外掛程式不變更串流中無法變更的選項（HDR Streaming、FSR Upscaling、Frame Generation）的值。控制器內嵌介面與 HDR 調整可視化不在 Reset All Settings 的範圍內。即使使用者移除外掛程式，設定檔案（`settings.json`）與 `StreamHDR` 設定檔仍會保留。

## 亮度計算

以下內容是在 Windows 主機與 SteamOS 3.10.1 上測試的結果。串流畫面的亮度依下列順序決定。

1. 主機遊戲決定 HDR 內容的亮度（遊戲設定中的最高亮度等）。
2. 主機 Windows 的 SDR 內容亮度（滑桿值 s）將串流的參考白設為 `80 + 4 × s` nits。滑桿為 50 時是 280 nits。
3. 串流用戶端將主機的參考白依 Content Brightness 的亮度重新算繪。其結果是內容亮度變為 `Content Brightness ÷ 主機參考白` 倍，本文件將此比值稱為 PW 校正。當主機的 SDR 內容亮度為 50、Content Brightness 為預設的 200 nits 時，PW 校正為 200 nits ÷ 280 nits ≈ 0.71。當使用者調低主機的 SDR 內容亮度時，PW 校正變大，串流畫面變亮；當使用者調高該亮度時，串流畫面變暗。
4. gamescope 乘上亮度滑桿的增益後繪製畫面。

主機遊戲的最高亮度與紙白設定只改變主機的內容，不改變 PW 校正。

### 算繪上限

算繪上限是 HDR 內容所能具有的最高亮度的限制。它與螢幕實際顯示多少 nits 無關。超過此值的內容亮度全部繪成同一種白色，因而產生削波。算繪上限與亮度滑桿的增益成反比，為 `約 1850 nits ÷ 增益`，此計算式的量測誤差約為 ±5%。

| 亮度滑桿 | 增益 | 算繪上限 |
|---|---|---|
| 100 | 3.0 | 約 617 nits |
| 88 | 2.395 | 約 772 nits |
| 80 | 1.945 | 約 951 nits |
| 76 | 1.753 | 約 1055 nits |

當主機內容的亮度乘上 PW 校正後超過算繪上限時，會產生削波。例如，當主機的 SDR 內容亮度為 50、Content Brightness 為 200 nits 時，若主機遊戲的最高亮度為 800 nits，內容值約為 571 nits，因此在亮度滑桿 100 時沒有削波。若最高亮度為 1000 nits，內容值約為 714 nits，因此會產生削波。

## 檔案結構

```
plugin.json, package.json    外掛程式資訊與建置設定（版本以 package.json 為準）
main.py                      後端進入點（交由各模組處理）
py_modules/streamhdr/        後端
  options.json               選項定義的唯一來源
  options.py                 讀取選項與驗證值
  controller.py              串接設定、包裝指令稿與 gamescope，處理狀態與選項變更
  wrapper.py                 安裝、檢查與還原包裝指令稿
  streaming_client.sh.tmpl   包裝指令稿範本
  clientconfig.py            從 Steam 的遠端暢玩用戶端設定（localconfig.vdf）讀取解析度限制
  events.py                  inotify 與 pidfd 事件（檔案變更，串流與 Steam 的開始與結束）
  safemode.py                偵測安全模式按鍵
  look.py                    產生對比、Gamma、飽和度 LUT
  gamescope.py               讀取 gamescope 環境，設定、移除與監視 xprop 屬性
  paperwhite.py              Content Brightness 值檔案
  lsfg.py                    畫格生成可用性判定與 LSFG-VK 專用設定檔
  streaminfo.py              讀取分析工具用的串流資訊
  paths.py, settings.py, errors.py
src/                         前端（React、Decky UI）
  index.tsx                  面板
  header.tsx                 選單標題列
  collapsible.tsx            可收合的群組（Color Adjustment、Analysis Tools）
  option-fields.tsx          選項項目（開關、滑桿）
  game-profile.tsx           個別遊戲設定檔的顯示與開關
  value-row.tsx              以一行顯示名稱與值的項目
  keep-all.tsx, word-breaks.ts  說明文字依詞換行
  overlay-hotkey.ts          控制器內嵌介面：讀寫遠端暢玩設定
  overlay-hotkey-field.tsx   控制器內嵌介面下拉選單
  overlay-keep.ts            還原與追蹤控制器內嵌介面的儲存值
  overlay-input.ts           將 Steam 畫面是否覆蓋串流畫面告知後端
  analysis-tools.tsx         分析工具
  info-page.tsx              Plugin Info 頁面
  status.ts                  後端狀態與事件
  view.ts                    依狀態決定面板顯示內容
  safe-toast.ts              安全模式通知
  missed-toast.ts            未套用通知
  ready-toast.ts             就緒通知
  locales/                   文案（以 en.ts 為基準，ko.ts、ja.ts、zh-CN.ts、zh-TW.ts）
shaders/                     分析工具的 ReShade 效果與材質
backend/                     注入函式庫原始碼（src/sdl_hdr_shim.c）與建置設定
preview/                     瀏覽器模擬頁面（使用模仿 Steam UI 的 mock_steam.css）
scripts/                     package.sh（發行 zip）、install.sh（終端機安裝）、install-dev.sh（安裝到裝置）
tests/                       後端單元測試
docs/                        疑難排解與開發資訊文件
```

外掛程式在裝置上建立或修改下列檔案。

| 路徑 | 內容 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | 包裝指令稿（原始檔案為 `streaming_client.real`） |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 注入函式庫 |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming 旗標（檔案存在時開啟） |
| `~/.local/share/decky-stream-hdr/safe_mode` | 安全模式旗標（檔案存在時為安全模式） |
| `~/.local/share/decky-stream-hdr/lsfg` | 畫格生成旗標（檔案存在時開啟；LSFG-VK 版本與已確認檔案的狀態） |
| `~/.local/share/decky-stream-hdr/host_gamut` | 注入函式庫記錄的主機影像色域 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness 值 |
| `~/.local/share/decky-stream-hdr/stream_event` | 包裝指令稿記錄的串流開始事件 |
| `~/.local/share/decky-stream-hdr/upscale` | 解析度調整旗標（檔案存在時包裝指令稿在 `:1` 執行串流用戶端） |
| `~/.local/share/decky-stream-hdr/stream_screen` | 包裝指令稿用來告知目前串流在 `:1` 執行的檔案 |
| `~/.local/share/decky-stream-hdr/stream_white` | 目前串流開始時的 Content Brightness |
| `~/.local/share/decky-stream-hdr/input_block` | 阻擋串流輸入期間的後端 PID |
| `~/.local/share/decky-stream-hdr/luts/` | 色彩調整 LUT 檔案 |
| `~/.local/share/gamescope/reshade/{Shaders,Textures}/streamhdr/` | 分析工具的 ReShade 效果與材質 |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | 選項值、個別遊戲設定檔、控制器內嵌介面的值 |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK 的設定檔案（外掛程式只加入 `StreamHDR` 設定檔） |

## 開發指令

開發者以下列指令安裝前端相依套件，並執行型別檢查、後端單元測試與前端建置。

```bash
yarn install
yarn typecheck    # 型別檢查
yarn test         # 後端單元測試（unittest）
yarn build        # 前端建置（dist/）
yarn serve        # 瀏覽器模擬頁面：http://localhost:5173/（以 Language 選取或 ?lang=en, ko, ja, zh-CN, zh-TW）
```

瀏覽器模擬頁面是對 Decky 與 Steam UI 的仿製，間距與字型可能與實際不同。開發者需要在裝置上確認畫面的最終外觀。

注入函式庫只能在 Linux 上建置，因此開發者在 Linux 機器上製作發行 zip。

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

開發者在發行時將 `release/` 中的三個檔案上傳到 GitHub Releases。這三個檔案是 `decky-stream-hdr-<version>.zip`、其總和檢查碼檔案 `decky-stream-hdr-<version>.zip.sha256`，以及終端機安裝指令稿 `install.sh`。`install.sh` 下載最新發行版的 zip 並核對總和檢查碼，再透過 Decky Loader 的本機 API 要求安裝外掛程式，因此使用者不需要開啟 Decky 的開發人員模式。若外掛程式已經安裝，`install.sh` 會將外掛程式更新到最新版本。

開發者先將新版本以預先發行版發布，實際使用後再升級為正式版本。

1. 開發者以 `gh release create v<version> --prerelease` 發布三個檔案。預先發行版不會被設為最新版本，因此 README 中的安裝指令仍安裝上一個正式版本。
2. 在測試預先發行版的裝置上，指定要安裝的版本。

    ```bash
    curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/download/v<version>/install.sh | STREAMHDR_VERSION=<version> sh
    ```

3. 測試中發現錯誤時，開發者刪除預先發行版及其標籤（`gh release delete v<version> --cleanup-tag`），修正後以新的版本號重新發布。已發布的檔案不做替換。
4. 沒有問題時，開發者不重新建置，直接將預先發行版升級（`gh release edit v<version> --prerelease=false --latest`）。

開發期間，開發者可以在裝置上拉取儲存庫，以下列指令建置外掛程式並安裝到 Decky。安裝指令稿在執行過程中會要求輸入 `sudo` 密碼。

```bash
git pull
sh scripts/install-dev.sh
```

## 手動復原

若無法移除外掛程式，或 Steam 更新畫面反覆出現、遊戲模式無法開機，請透過 SSH 或 TTY 連線到裝置，依序執行下列指令。

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

若上面第二個指令（`mv`）出現「檔案不存在」的錯誤，表示 `streaming_client` 已經還原為原始檔案，請略過該指令。

## 多語言支援

外掛程式的 UI 與資訊頁面支援英文、韓文、日文、簡體中文與繁體中文，README 與文件也以這五種語言提供。UI 與資訊頁面的文案位於 `src/locales/` 的 `en.ts`（基準語言）、`ko.ts`、`ja.ts`、`zh-CN.ts`、`zh-TW.ts`。外掛程式依 Steam 的語言設定決定顯示語言，不支援的語言以英文顯示。翻譯文案時，請將 Steam 使用的用語依該語言 Steam 介面的寫法翻譯，OLED、HDR 等以英文通用的技術術語以英文書寫。UI 與資訊頁面的日文、中文說明文字由 `src/word-breaks.ts` 依詞換行。若某個用語被拆成兩行，請將該用語加入 `src/word-breaks.ts` 的清單。新增語言時，請建立 `src/locales/<語言>.ts` 並在 `src/locales/index.ts` 中註冊。資訊頁面的文案需要與 [README](../README.zh-TW.md) 的介紹段落，以及從「使用方式」到「已知問題」的內容保持一致（資訊頁面不含安裝方式）。資訊頁面不放入[疑難排解](TROUBLESHOOTING.zh-TW.md)的內容，而是指向 GitHub 上的文件。
