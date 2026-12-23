# 開發資訊

[README](../README.zh-TW.md) · [English](DEVELOPMENT.md) · [한국어](DEVELOPMENT.ko.md) · [日本語](DEVELOPMENT.ja.md) · [简体中文](DEVELOPMENT.zh-CN.md)

## 開發環境

需要 Node.js、yarn（1.x）與 Python 3。建置注入函式庫需要 Linux 上的 `make` 與 `gcc`。

## 測試環境

- 用戶端裝置：Lenovo Legion Go 2 OLED
- 用戶端系統：SteamOS 3.10.1、CachyOS（截至 2026 年 12 月 8 日：gamescope 3.17.0、核心 7.3.7、mesa 26.3.1），皆以遊戲模式執行
- 主機：AMD Ryzen 9 9950X3D、NVIDIA RTX 5090、Windows 11 Pro 26H2、GeForce Game Ready Driver 621.47
- 外接螢幕：LG 45GX950A（USB-C）、Samsung G80SD（HDMI 2.1）
- 網路：2.5GbE 有線連線、5GHz Wi-Fi 連線、關閉 MLO 的 6GHz Wi-Fi 連線
- 在其他裝置與系統環境中，外掛程式可能無法運作或運作不穩定。

## 設計原則

- **只修改一個系統檔案：`streaming_client`。** 原始檔案一律以 `streaming_client.real` 保存在同一資料夾，移除外掛程式或 Steam 結束時還原。
- **配合 Steam 的檔案檢查決定安裝與還原的時機。** Steam 每次啟動都會檢查 `streaming_client` 的大小，若不相符，會視為更新加以修復並自行重新啟動。如果外掛程式此時立刻重新套上包裝指令稿，Steam 會一再重複同樣的流程（包裝指令稿還原迴圈），遊戲模式可能無法開機。因此 Steam 結束時先還原原始檔案，Steam 啟動一段時間後才安裝包裝指令稿。
- **以事件取代輪詢。** 用 `inotify` 偵測檔案變更，用 `pidfd` 偵測行程結束，不做定時檢查。只有在 Steam 未執行時，才以逐漸拉長的間隔重新檢查。
- **所有功能僅用於串流。** 包裝指令稿只影響 `streaming_client`，色彩調整在串流開始時套用、結束時移除。不影響本機遊戲。
- **選項定義集中於一處。** 範圍、級距、預設值以及串流中是否鎖定都放在 `py_modules/streamhdr/options.json`，由前端、後端與瀏覽器模擬頁面共同讀取。

## 運作方式

1. **安裝包裝指令稿：** 將 `streaming_client` 保存為 `streaming_client.real`，並以原名放置 shell 指令稿（包裝指令稿）。只要有 `sdl_hdr_shim.so`，包裝指令稿就會設定 `LD_PRELOAD`。若沒有 HDR Streaming 旗標（`enabled`），則設定 `STREAMHDR_NO_HDR`，讓 HDR 行為不生效。在 `stream_event` 檔案寫入 `start <pid> <appid>`（僅有 `--appid` 引數時包含 `appid`）後，`exec` 原始程式。無論設定如何都會安裝包裝指令稿，是否啟用由旗標檔案決定。
2. **要求 HDR：** Linux 版 Steam 在 X11 上向 SDL 查詢螢幕是否支援 HDR 時，得到的回答總是「否」，因此向主機要求 SDR。注入函式庫（`backend/src/sdl_hdr_shim.c`）對 `SDL.display.HDR_enabled` 查詢回傳 `true`，讓 Steam 要求 HDR。串流中設定變更時，用戶端會查詢視窗的 `SDL.window.HDR_enabled`，此處同樣回傳 `true`，避免算繪器退回 SDR。
3. **Content Brightness：** X11 上的 SDL 算繪器以 80 nits 作為 SDR 白色，因此串流畫面偏暗。注入函式庫在建立算繪器前，將視窗屬性 `SDL.window.SDR_white_level` 設為 `Content Brightness ÷ 80`。此值在建立串流的第一個算繪器時決定，之後的算繪器沿用。串流中的變更不套用到算繪器，而是以增益（`目前值 ÷ 串流開始時的值`）套用到色彩調整的 LUT。因為在外接螢幕等情況下，算繪器的色彩縮放（`SDL_SetRenderColorScale`）不會反映到畫面上。
4. **解析度調整（FSR Upscaling）：** 用戶端自行將串流畫面放大或縮小到螢幕尺寸繪製，因此 gamescope 的縮放器（FSR、快速存取選單的縮放模式與縮放濾鏡）不會發揮作用。開啟 HDR Streaming 與 FSR Upscaling 時，外掛程式依下列方式讓 gamescope 像處理本機遊戲一樣進行縮放。
    - **在遊戲用的 X 畫面上執行：** 串流視窗原本與 Steam UI 位於同一個 X 畫面（`:0`），改變該畫面的尺寸會影響快速存取選單而造成裁切。因此外掛程式寫入 `upscale` 旗標檔案，包裝指令稿在執行遊戲的第二個 X 畫面（`:1`）啟動用戶端，並以 `stream_screen` 檔案告知。Steam 容器內沒有 `:1` 的通訊端檔案，因此透過抽象通訊端（`/proc/net/unix`）確認。非遊戲模式或沒有 `:1` 時，在 `:0` 執行且不變更解析度。
    - **指定解析度：** 當 Steam 的解析度限制（`localconfig.vdf` 中的 `ClientConfig`，欄位 2 與 3）與螢幕解析度不同時，串流開始時以 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 屬性將 `:1` 設為該尺寸，串流結束時還原。要套用大於螢幕的尺寸，屬性的最後一個值必須是 `1`；若為 `0`，gamescope 會裁成螢幕尺寸。
    - **縮放模式：** 小於螢幕的解析度限制依縮放模式放大。將大於螢幕的 16:9 串流縮小到 16:10 畫面時，自動、置中、符合得到的畫面相同，上下皆有黑邊。
5. **控制器內嵌介面：** 在遊戲模式中，Steam 隱藏此設定，並以 `--controller-overlay-hotkey none` 啟動串流用戶端。在 Legion Go 2 上，因虛擬鍵盤之故預設值為 ESC，無法開啟串流選單。外掛程式透過 `SteamClient.RemotePlay` 讀寫遠端暢玩用戶端設定（protocol buffer 的欄位 16），將值儲存到 Steam。快速存取面板沒有 `SteamClient.RemotePlay`，因此從開啟面板的主頁面（`window.opener`）取得。包裝指令稿（v5）以 `--settingsdata` 中的儲存值取代 `--controller-overlay-hotkey none`；若為自動或沒有值，則保留 Steam 給的引數。用戶端只在啟動時讀取一次，因此串流中無法變更。
6. **畫格生成：** 支援 LSFG-VK 2（Decky LSFG-VK 0.15，DLL 為 `lsfg-vk.dll`）與 LSFG-VK 1（0.12，`Lossless.dll`），依設定檔案（`~/.config/lsfg-vk/conf.toml`）的 `version` 區分。兩者都需要 Lossless Scaling 的 `lsfg-vk` 分支。判定與設定檔處理位於 `py_modules/streamhdr/lsfg.py`。
    - **專用設定檔：** LSFG-VK 2 依本裝置安裝的遊戲建立設定檔清單，因此只安裝在主機上的遊戲沒有設定檔。外掛程式會加入 `StreamHDR` 設定檔（`multiplier = 2`、`flow_scale = 0.8`），用於所有串流。LSFG-VK 的清單顯示 `active_in` 中有一個數字 ID 的設定檔，因此填入不屬於本裝置遊戲的 non-Steam 範圍 ID（`4058817317`）。既有設定檔的設定不會被覆寫，僅在缺少時填入 `active_in`，檔案其餘部分不更動。移除外掛程式時只刪除此設定檔。LSFG-VK 1 使用 LSFG-VK 中選定的 `current_profile`。
    - **可用性判定：** LSFG-VK 遇到無法使用的 DLL 時會結束程式，而串流用戶端以這種方式結束時整個系統會當機。因此只有在所有條件都確認時才開啟；只要有一項不符，無論開關狀態如何都會關閉，並在面板上顯示原因。

        | 原因 | 條件 |
        |---|---|
        | `lsfg_missing` | 缺少 LSFG-VK 的 Vulkan 層資訊清單或函式庫 |
        | `config_missing` | 沒有設定檔案或 `version`（LSFG-VK 1 也包含沒有 `current_profile`） |
        | `engine_mismatch` | 設定的版本與已安裝的 LSFG-VK 不同 |
        | `ls_missing` | 未安裝 Lossless Scaling |
        | `ls_updating` | `appmanifest` 中的 `StateFlags` 不是 `4`（安裝完成） |
        | `ls_branch` | `BetaKey` 不是 `lsfg-vk` |
        | `dll_missing` | 缺少 DLL 檔案（設定中的 `dll` 路徑，否則為 Lossless Scaling 資料夾） |
        | `probe_failed` | 僅限 LSFG-VK 1。以 `vulkaninfo` 檢查時著色器擷取失敗 |
        | `steam_restart` | 執行中的 Steam 的執行環境中沒有 LSFG-VK 層。Steam 只提供啟動時已安裝的 Vulkan 層，因此之後安裝的 LSFG-VK 需重新啟動 Steam 才會套用到串流 |

        在外掛程式載入、開啟面板、變更 Frame Generation、監看的檔案變更，以及串流用戶端啟動時重新判定。串流中不判定。
    - **旗標與再次確認：** 可以開啟時，在 `lsfg` 旗標第一行寫入版本（`v1` 或 `v2`），後續各行寫入已檢查的函式庫與 DLL 的 `路徑|大小|修改時間`。包裝指令稿在串流開始前再次比對這些值，任何一項不同就以不含畫格生成的方式啟動。包裝指令稿在 Steam 的執行環境內執行，因此也會檢查其中的層清單（`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`）。後端透過 `steamrt64/steam` 行程的 `/proc/<pid>/root` 讀取同一清單，無法讀取時不會因此條件關閉。
    - **套用：** 包裝指令稿為 LSFG-VK 2 設定 `LSFGVK_PROFILE=StreamHDR`，為 LSFG-VK 1 設定 `LSFG_PROCESS=<current_profile>`，並設定 `STREAMHDR_LSFG=1`。不啟用畫格生成的串流則設定 `DISABLE_LSFGVK=1`，因為 LSFG-VK 2 是作用於所有 Vulkan 程式的層。
    - **串流中變更設定：** LSFG-VK 只有在應用程式重建 swapchain 時才讀取新值，而串流用戶端不會重建。有 `STREAMHDR_LSFG` 時，注入函式庫監看設定檔案（`LSFGVK_CONFIG`、`LSFG_CONFIG` 或預設路徑）的變更，並短暫切換垂直同步以促使重建。
7. **記錄色域：** 注入函式庫將用戶端建立的影像（YCbCr）紋理的色域與傳遞函數寫入 `host_gamut` 檔案。
8. **安裝時機：** 僅在 Steam 執行中安裝包裝指令稿。若原始檔案處於乾淨狀態（外掛程式載入時即為原始檔案，或 Steam 結束時已還原），則在 Steam 啟動 15 秒後安裝。若 Steam 可能在包裝指令稿仍存在時啟動（例如強制斷電後），考量 Steam 修復檔案並重新啟動所需時間，等待 30 秒。期間在面板變更設定只會儲存設定，不會立即安裝。包裝指令稿與注入函式庫已安裝，且沒有錯誤、未處於安全模式時，視為「已就緒」。
9. **Steam 結束時還原：** 以 `pidfd` 監看 `steamrt64/steam` 行程，Steam 最上層用戶端結束後立即還原原始檔案。由仍在執行的 Steam 用戶端啟動的子行程（例如結束遊戲時終止的行程）其父行程仍存在，因此不視為 Steam 結束。此時若還原，會在 Steam 仍執行時拿掉包裝指令稿，外掛程式在重新安裝所需的 15 秒內未就緒，期間開始的串流不會套用外掛程式。每當行程結束，都會將其父行程與命令列開頭記入記錄檔。
10. **偵測串流：** 透過包裝指令稿寫入的 `stream_event` 得知串流開始，行程結束由 `pidfd` 通知。開始與結束以 `status` 事件傳到面板，用於提示方塊與選項鎖定。在包裝指令稿安裝前開始的串流，透過 `inotify` 監看 `streaming_client` 檔案被開啟來發現，並於 1 秒後檢查執行中用戶端的函式庫清單是否有注入函式庫。若沒有，將 `status` 的 `stream` 設為「未套用」（`missed`），其結束同樣由 `pidfd` 通知。
11. **色彩調整：** 依 Contrast、Gamma、Saturation 與 Content Brightness 的變化量（增益）產生 17×17×17 的 3D LUT（`.cube`），以 `xprop` 設定到 gamescope 的 `GAMESCOPE_COLOR_LOOK_PQ` 屬性。每種設定組合寫入一個 `look_pq_s###_c###_g###_p###.cube` 檔案並清除其他檔案；三個值皆為預設且增益為 1 時移除該屬性。需要 `xprop`（SteamOS 預設包含），缺少時無法套用色彩調整與串流中的 Content Brightness 變更，並顯示錯誤方塊。HDR 串流本身與串流開始時的 Content Brightness 不使用 `xprop`。
12. **分析工具：** HDR 調整可視化透過 gamescope 的 `GAMESCOPE_DEBUG_HDR_HEATMAP`、`GAMESCOPE_RESHADE_EFFECT`（`lilium__hdr_analysis.fx`）屬性開關，串流開始時套用、結束時移除。串流資訊讀取自用戶端記錄檔（`/tmp/streaming_client.log`）、Steam 的 `console-linux.txt` 與 `host_gamut` 檔案。
13. **防止反覆還原：** 若 Steam 在 10 分鐘內 3 次還原原始檔案，則停止重新安裝並顯示錯誤方塊。切換 HDR Streaming 或重新載入外掛程式後會再次嘗試。
14. **安全模式：** 從外掛程式載入或 Steam 結束到安裝包裝指令稿之前（最長 5 分鐘），監看具有音量＋鍵的輸入裝置（`/dev/input/event*`）。按住 3 秒以上時建立 `safe_mode` 檔案，還原原始檔案並停止事件監看。為了在其他程式獨占裝置時也能察覺，監看期間每秒檢查一次按鍵狀態。解除後刪除該檔案，照常開始等待安裝。
15. **彈出通知：** 外掛程式有三種彈出通知。安全模式與就緒通知在 Steam 畫面出現後顯示（Steam 服務就緒訊號 `App.WaitForServicesInitialized` 之後 5 秒，沒有訊號則 20 秒後）。此等待只在外掛程式載入時啟動一次。
    - **安全模式：** 以安全模式啟動時顯示一次。
    - **未套用：** 偵測到在包裝指令稿安裝前開始的串流時立即顯示。不等待畫面，面板關閉時也顯示。安全模式下不顯示。
    - **就緒：** Steam 啟動後外掛程式首次就緒時顯示一次。在 Steam 視窗上留有標記，因此重新載入外掛程式不會重複，重新啟動 Steam 後會再次顯示。串流中不顯示，串流結束 2 秒後顯示。若就緒前開始的串流在就緒前結束，則一就緒即顯示。顯示前再次查詢狀態，若正在串流或未就緒則不顯示，下次狀態變更時重新判定。
16. **個別遊戲設定檔：** Content Brightness、Contrast、Gamma、Saturation 可依遊戲分別儲存。其他選項一律使用 Global 值。
    - **辨識遊戲：** 使用包裝指令稿寫入 `stream_event` 的 `--appid`，因為行程的命令列在 `exec` 剛完成時可能尚不存在。外掛程式載入前就在執行的串流從 `/proc/<pid>/cmdline` 讀取。無法辨識遊戲時不顯示設定檔選單。遊戲名稱從 Steam 收藏庫（`appStore`）讀取。
    - **儲存：** 在 `settings.json` 的 `games` 中依 appid 儲存四個值。開啟開關時複製目前的 Global 值建立，關閉時刪除。開關僅在串流中顯示，安全模式下不運作。
    - **套用：** 串流開始時若該遊戲有設定檔，則讀寫其中的值，結束後恢復使用 Global 值。`paper_white` 檔案一律寫入 Global 值。注入函式庫在建立算繪器時讀取它，因此遊戲的 Content Brightness 以 LUT 增益（`遊戲值 ÷ 串流開始時的 Global 值`）套用。
    - **重設：** 使用設定檔時，Reset All Settings 只將該遊戲的設定檔還原為預設值。其他情況只重設 Global 設定，保留遊戲設定檔。
    - **滑桿：** Steam 的滑桿不會再次回報上次回報過的值。當值以開關或重設等滑桿以外的方式變更時，輸入會被忽略，因此重新建立滑桿（`option-fields.tsx`）。
17. **選單開啟時凍結串流：** 開啟後，在 Steam 選單或快速存取選單開啟期間，以 `SIGSTOP` 暫停串流中遊戲的 `streaming_client`（`--appid` 相符的行程），關閉後以 `SIGCONT` 繼續。選單狀態透過監看 Steam UI 的 `MenuStore.m_eOpenSideMenu` 取得，因此 Steam 更新可能使其失效。Input Extender 也會暫停同一行程，因此在持有 `stream-freeze.lock` 的 `flock` 時處理 `/run/user/<uid>/` 中的 `stream-freeze`（本外掛程式，內容為 PID）與 `hix-freeze`（Input Extender，唯讀），對方暫停期間不傳送 `SIGCONT`。

## 選項

| 選項 | 預設值 | 範圍 | 備註 |
|---|---|---|---|
| HDR Streaming | 開 | 開 / 關 | 串流中無法變更，下次連線起套用 |
| FSR Upscaling | 開 | 開 / 關 | 串流中無法變更，下次連線起套用 |
| Frame Generation | 關 | 開 / 關 | 需要 LSFG-VK 與 Lossless Scaling，條件不符時關閉，串流中無法變更，下次連線起套用 |
| 控制器內嵌介面 | 自動 | 自動 / Start / Back / Guide / Y / 停用 | 儲存在 Steam 的遠端暢玩用戶端設定（不儲存在外掛程式設定檔案），串流中無法變更，下次連線起套用 |
| Content Brightness | 200 nits | 80～480 nits，級距 10 nits | 串流中可變更 |
| Contrast | 100% | 0～200%，級距 5 | 串流中可變更 |
| Gamma | 1.00 | 0.50～2.00，級距 0.05 | 串流中可變更 |
| Saturation | 100% | 0～200%，級距 5 | 串流中可變更 |

Content Brightness、Contrast、Gamma、Saturation 也可儲存到個別遊戲設定檔。Reset All Settings 將外掛程式選項還原為預設值（使用遊戲設定檔時僅還原該設定檔），串流中無法變更的選項（HDR Streaming、FSR Upscaling、Frame Generation）維持不變。控制器內嵌介面與 HDR 調整可視化不在重設範圍內。

## 亮度計算

以下內容在 Windows 主機與 SteamOS 3.10.1 上測試。串流畫面的亮度依下列順序決定。

1. 主機遊戲決定 HDR 內容的亮度（遊戲設定中的最高亮度等）。
2. 主機 Windows 的 SDR 內容亮度（滑桿值 s）將串流的參考白設為 `80 + 4 × s` nits。滑桿為 50 時是 280 nits。
3. 用戶端將此參考白依 Content Brightness 重新繪製。內容亮度變為 `Content Brightness ÷ 主機參考白` 倍，此比值稱為 PW 校正。主機 SDR 內容亮度為 50、Content Brightness 為預設的 200 nits 時，PW 校正為 200 nits ÷ 280 nits ≈ 0.71。調低主機的 SDR 內容亮度會使校正變大、畫面變亮，調高則變暗。
4. gamescope 乘上亮度滑桿的增益後繪製。

遊戲的最高亮度與紙白只改變主機的內容，不改變 PW 校正。

### 算繪上限

算繪上限是 HDR 內容所能具有的最高亮度限制，與實際螢幕顯示多少 nits 無關。超過此值的內容亮度都繪成同一種白色，因而產生削波。算繪上限與亮度滑桿的增益成反比，為 `約 1850 nits ÷ 增益`，量測誤差約 ±5%。

| 亮度滑桿 | 增益 | 算繪上限 |
|---|---|---|
| 100 | 3.0 | 約 617 nits |
| 88 | 2.395 | 約 772 nits |
| 80 | 1.945 | 約 951 nits |
| 76 | 1.753 | 約 1055 nits |

當主機內容亮度乘上 PW 校正超過算繪上限時產生削波。主機 SDR 內容亮度 50、Content Brightness 200 nits 時，若主機遊戲最高亮度為 800 nits，內容值約 571 nits，滑桿 100 時沒有削波；若為 1000 nits，約 714 nits，會產生削波。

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
  gamescope.py               讀取 gamescope 環境，設定與移除 xprop 屬性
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
  analysis-tools.tsx         分析工具
  info-page.tsx              Plugin Info 頁面
  status.ts                  後端狀態與事件
  view.ts                    依狀態決定面板顯示內容
  safe-toast.ts              安全模式通知
  missed-toast.ts            未套用通知
  ready-toast.ts             就緒通知
  locales/                   文案（以 en.ts 為基準，ko.ts、ja.ts、zh-CN.ts、zh-TW.ts）
backend/                     注入函式庫原始碼（src/sdl_hdr_shim.c）與建置設定
preview/                     瀏覽器模擬頁面（使用模仿 Steam UI 的 mock_steam.css）
scripts/                     package.sh（發行 zip）、install.sh（終端機安裝）、install-dev.sh（安裝到裝置）
tests/                       後端單元測試
docs/                        疑難排解與開發資訊文件
```

外掛程式在裝置上建立下列檔案。

| 路徑 | 內容 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | 包裝指令稿（原始檔案為 `streaming_client.real`） |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 注入函式庫 |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming 旗標（存在即開啟） |
| `~/.local/share/decky-stream-hdr/safe_mode` | 安全模式旗標（存在即為安全模式） |
| `~/.local/share/decky-stream-hdr/lsfg` | 畫格生成旗標（存在即開啟；LSFG-VK 版本與已檢查檔案的狀態） |
| `~/.local/share/decky-stream-hdr/host_gamut` | 注入函式庫記錄的主機影像色域 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness 值 |
| `~/.local/share/decky-stream-hdr/stream_event` | 包裝指令稿記錄的串流開始事件 |
| `~/.local/share/decky-stream-hdr/upscale` | 解析度調整旗標（存在時包裝指令稿在 `:1` 執行用戶端） |
| `~/.local/share/decky-stream-hdr/stream_screen` | 包裝指令稿用來告知目前串流在 `:1` 執行的檔案 |
| `~/.local/share/decky-stream-hdr/luts/` | 色彩調整 LUT 檔案 |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | 選項值與個別遊戲設定檔 |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK 的設定檔案（外掛程式只加入 `StreamHDR` 設定檔） |

## 開發指令

以下列指令安裝、檢查、測試與建置前端。

```bash
yarn install
yarn typecheck    # 型別檢查
yarn test         # 後端單元測試（unittest）
yarn build        # 前端建置（dist/）
yarn serve        # 瀏覽器模擬頁面：http://localhost:5173/（以 Language 選取或 ?lang=en, ko, ja, zh-CN, zh-TW）
```

模擬頁面是對 Decky 與 Steam UI 的仿製，間距與字型僅為近似。最終外觀需在裝置上確認。

注入函式庫只能在 Linux 上建置，因此發行 zip 在 Linux 機器上製作。

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

發行時將 `release/` 中的三個檔案上傳到 GitHub Releases：`decky-stream-hdr-<version>.zip`、其總和檢查碼檔案 `decky-stream-hdr-<version>.zip.sha256`，以及終端機安裝指令稿 `install.sh`。`install.sh` 下載最新發行版的 zip 並核對總和檢查碼，再請 Decky Loader 的本機 API 安裝，因此不需要 Decky 的開發人員模式。若已安裝，則更新至最新版本。

開發期間可在裝置上拉取儲存庫，一次完成建置並安裝到 Decky。過程中會要求輸入 `sudo` 密碼。

```bash
git pull
sh scripts/install-dev.sh
```

## 手動復原

若無法移除外掛程式，或 Steam 更新畫面反覆出現、遊戲模式無法開機，請透過 SSH 或 TTY 連線，依序執行下列指令。

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

若第二個指令顯示檔案不存在，表示已還原為原始檔案，略過即可。

## 多語言支援

UI 與資訊頁面支援英文、韓文、日文、簡體中文與繁體中文，README 與文件也以這五種語言提供。文案位於 `src/locales/` 的 `en.ts`（基準語言）、`ko.ts`、`ja.ts`、`zh-CN.ts`、`zh-TW.ts`。顯示語言依 Steam 的語言設定，不支援的語言以英文顯示。Steam 使用的用語沿用各語言 Steam 介面的寫法，OLED、HDR 等通用的英文技術術語以英文書寫。日文與中文的說明文字由 `src/word-breaks.ts` 依詞換行；若某個用語被拆成兩行，請將其加入該檔案的清單。要新增語言，請建立 `src/locales/<語言>.ts` 並在 `src/locales/index.ts` 中註冊。資訊頁面的內容與 [README](../README.zh-TW.md) 的介紹段落，以及從「使用方式」到「已知問題」的部分保持一致（資訊頁面不含安裝方式）。[疑難排解](TROUBLESHOOTING.zh-TW.md) 不放入資訊頁面，而是指向 GitHub 上的文件。
