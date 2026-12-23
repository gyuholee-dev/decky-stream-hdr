# StreamHDR

[English](README.md) · [한국어](README.ko.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

![在 Steam 遠端暢玩串流畫面上開啟的 StreamHDR 面板](docs/images/screenshot.png)

### 外掛程式介紹

StreamHDR 是一款為 SteamOS 的遠端暢玩加入原生 HDR 串流的 Decky 外掛程式。它提供可在遠端暢玩中使用的 HDR 串流、FSR 升頻、畫格生成、色彩調整與 HDR 分析工具。

### 主要功能

StreamHDR 透過修改串流用戶端（`streaming_client`）的行為，為遠端暢玩加入下列功能。

- **原生 HDR 串流：** 向主機要求 BT.2020 HDR 影像。無論 Valve 的 HDR 相容性資訊為何都能運作。
- **FSR 升頻：** 將 SteamOS 內建的 FSR 套用到串流。輸出到外接螢幕或電視時，即使頻寬較低也能獲得 4K HDR 畫面。
- **亮度校正：** 設定基準亮度，讓 HDR 畫面以正確的亮度算繪。可依個人喜好即時調整。
- **色彩調整：** 將外掛程式中設定的對比、Gamma 與飽和度套用到串流。可依個人喜好即時調整。
- **畫格生成：** 將 LSFG-VK 中 StreamHDR 專用的設定檔套用到串流。倍率等設定可即時調整。
- **HDR 分析工具：** 可查看 HDR 視覺化與串流資訊。

## 安裝方式

執行串流的裝置上必須先安裝 [Decky Loader](https://decky.xyz/)。

### 透過終端機自動安裝

在桌面模式開啟終端機（Konsole），執行下列指令即可安裝最新版本。若已安裝，則會更新至最新版本。

```bash
curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/latest/download/install.sh | sh
```

### 透過 Decky Loader 安裝 ZIP 檔案

1. 從 [GitHub Releases](https://github.com/gyuholee-dev/decky-stream-hdr/releases) 下載 StreamHDR 最新版本的 zip 檔案。
2. 在 Decky 設定中開啟「開發人員模式」。
3. 在 Decky 設定的開發人員選單中選擇「從 ZIP 檔案安裝外掛程式」，選取下載的檔案進行安裝。

## 使用方式

1. 在外掛程式選單中開啟 HDR Streaming，然後啟動遠端暢玩。如果正在串流，需結束後重新開始才會套用。
2. 開啟 FSR Upscaling 後，SteamOS 內建的 FSR 會套用到串流。如需向外接螢幕或電視輸出 4K HDR，請參閱下方「[4K HDR 輸出](#4k-hdr-輸出)」。
3. 開啟 Frame Generation 後，透過 LSFG-VK 的畫格生成會套用到串流。請參閱下方「[畫格生成](#畫格生成)」。
4. 可用 Content Brightness、Contrast、Gamma、Saturation 依個人喜好調整 HDR 畫面。請參閱下方「[色彩調整](#色彩調整)」。
5. 可透過 Analysis Tools 檢查目前的 HDR 串流是否正常運作。請參閱下方「[分析工具](#分析工具)」。
6. 在外掛程式選單的控制器內嵌介面中，可指定開啟串流選單的控制器按鈕。
7. 如需變更遠端暢玩設定，請使用標題列的遠端暢玩設定按鈕開啟設定選單。

### 4K HDR 輸出

- 將裝置連接到支援 4K HDR 輸出的螢幕或電視等外接顯示器，並在顯示設定中將解析度與遊戲最高解析度設為 3840×2160。
- 在遠端暢玩 > 進階用戶端設定中，將解析度限制設為 2560×1440（2K）。
- 在快速存取選單 > 效能中，將縮放模式設為符合、縮放濾鏡設為銳利、銳利度設為 1～2。
- 在遊戲內選單中設定畫格速率上限。高更新率螢幕建議設為 120，使用畫格生成時建議設為 60。

### 畫格生成

- 需要安裝 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 以上版本，以及 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) 3.3.0 以上版本。
- LSFG-VK 請安裝非官方社群外掛程式 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk)。安裝 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) 後，請務必選擇 lsfg-vk 分支。使用 Decky 商店的 LSFG-VK 外掛程式或 Lossless Scaling 的其他分支時，畫格生成可能無法運作。
- 畫格生成會套用 LSFG-VK 中「StreamHDR」設定檔的設定。此設定檔由外掛程式加入；要變更倍率等設定，請在 LSFG-VK 的設定檔清單中選擇「StreamHDR」。
- 在快速存取選單 > 效能中，將畫格速率上限設為最高或解除限制。若螢幕支援 VRR，請啟用可變更新率（VRR）。
- 在遊戲內選單中將畫格速率上限設為 60，並建議關閉遊戲本身的畫格生成（DLSS FG、Smooth Motion 等）。

### 色彩調整

- Content Brightness：調整 HDR 輸出的亮度。1000 nits 螢幕建議 200～230。
- Contrast：調整 HDR 輸出的對比。OLED 螢幕建議維持預設值。
- Gamma：調整 HDR 輸出的 Gamma 值。OLED 螢幕建議設為 0.85～1.00。
- Saturation：調整 HDR 輸出的飽和度。OLED 螢幕建議設為 125～135%。
- 所有數值都可以在串流中變更，並立即生效。
- 串流時開啟「使用個別遊戲設定檔」，上述四個數值會另外儲存為該遊戲的設定。關閉後會刪除該遊戲的設定檔，並使用 Global 設定。

### 分析工具

- HDR 調整可視化：顯示波形與色域、熱度圖。
- 輸出峰值亮度：將 Content Brightness 計入串流峰值亮度後算出的輸出峰值亮度。
- 主機色域：主機傳送影像的色域以及是否為 HDR。
- 用戶端色域：用戶端輸出畫面的色域以及是否為 HDR。
- 串流解析度：主機傳送影像的解析度。
- 編解碼器：主機編碼所用的編解碼器。

## HDR 串流需求

- 遊戲：需要支援 HDR 的遊戲。對於不支援 HDR 的遊戲，Windows 自動 HDR 與 RTX HDR 無法用於 HDR 串流，建議安裝並設定 [RenoDX](https://github.com/clshortfuse/renodx)。
- 主機（執行遊戲的電腦）：需在效能足以順暢執行 HDR 遊戲的電腦上執行 Steam，並完成遠端暢玩配對。
- 用戶端（執行串流的裝置）：需在內建或外接 HDR 螢幕的裝置上，以遊戲模式執行 SteamOS。
- 網路：建議使用高頻寬、低延遲的網路環境。固定式裝置建議使用 1GbE 以上的有線連線；掌上型裝置建議關閉 Wi-Fi 省電並固定 Wi-Fi 的 BSSID。
- 畫格生成（選用）：用戶端需安裝 Decky LSFG-VK 與 Lossless Scaling。
- 在 Lenovo Legion Go 2 等內建 OLED 螢幕的裝置上進行 HDR 串流時，建議使用已確認放寬內容亮度限制的 SteamOS 3.10.1 以上版本。
- 必須使用 Steam 於 2026 年 10 月加入的 PyroWave 影片選項。PyroWave 不受 Steam 一般頻寬限制，傳輸量超過 1Gbps，非常龐大（開啟 YUV 4:4:4、品質調整 2 時，1080p 最高 1.2Gbps，於 6GHz Wi-Fi 連線測試）。如果串流時出現畫格速率下降或卡頓，請關閉 YUV 4:4:4 並將品質調整降到 1 以下（1080p 約 620～730Mbps）。

## 主機建議設定

- 主機的 Steam 設定 > 遠端暢玩 > 進階主機設定
- 啟用進階主機設定：開
- 串流時的主要顯示器：HDR 螢幕
- 串流顯示器 HDR：預設或自訂（啟用 HDR：開）
- 使用 NVIDIA GPU 的 NVFBC 擷取功能：關
- 啟用硬體編碼：開
- 網路流量控制：開
- Windows 設定 > 系統 > 顯示器 > HDR：使用 HDR 開，SDR 內容亮度 50
- Windows HDR 色彩設定檔：以 Windows HDR Calibration 建立最高亮度 1000 nits 的設定檔並套用
- 遊戲設定：HDR 開，最高亮度 1000 nits，畫格速率上限 60～120
- 在用戶端使用畫格生成時，主機端的畫格生成（DLSS FG、Smooth Motion 等）：關

## 用戶端建議設定

- 用戶端的 Steam 設定 > 遠端暢玩 > 進階用戶端設定
- 啟用進階用戶端設定：開
- 影片：精美
- 解析度限制：執行串流裝置的解析度（4K 輸出時建議 2560×1440）
- 畫格速率上限：執行串流裝置的更新率
- HDR：開
- 啟用硬體解碼：開
- HEVC 影像：開
- AV1 影片：關
- PyroWave 影片：開（YUV 4:4:4 關，自動位元率開，品質調整 1）
- 低延遲網路：開
- 快速存取選單 > 效能：畫格速率上限最高，啟用可變更新率（VRR），縮放模式符合，縮放濾鏡銳利，銳利度 2
- 設定 > 網路：關閉 Wi-Fi 電源管理
- 設定 > 開發者：開啟 HDR 相容性測試
- 無線串流時，使用 [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker) 固定 Wi-Fi 的 BSSID

## 已知問題

- 外掛程式錯誤、串流問題與畫格生成問題的解決方法，請參閱 GitHub 上的[疑難排解](docs/TROUBLESHOOTING.zh-TW.md)文件。
- Steam 啟動後約 15 秒內外掛程式不會套用（異常關閉後約 30 秒）。在此期間開始的串流不會以 HDR 顯示，請在外掛程式就緒後重新開始串流。
- 安裝 LSFG-VK 後立即執行遠端暢玩時，畫格生成無法運作。此時請重新啟動 Steam 或重新開機，再執行遠端暢玩。
- 掌上型裝置的內建螢幕在 HDR 峰值亮度區域可能出現削波。SteamOS 將內建螢幕上 HDR 內容的最高亮度限制為約 617 nits（亮度滑桿為 100 時），超過此值的像素會顯示為白色。如果天空中的太陽等非常亮的區域看起來過曝泛白，可將主機遊戲的最高亮度降到 800 nits 以下，或降低 Content Brightness 來緩解。
- 主機的「串流顯示器 HDR」選項設為「與用戶端相符」時，串流開始後編碼會立即退回 SDR。請務必設為「預設」或「自訂」。
- 主機開啟「NVFBC 擷取」選項時，擷取的資料不會以 HDR 色域編碼。請務必關閉此選項。
- Steam 更新使 streaming_client 改變時，外掛程式可能無法運作。如果無法更新外掛程式，停用或移除外掛程式並重新啟動 Steam 即可恢復原狀。

## 文件

- [疑難排解](docs/TROUBLESHOOTING.zh-TW.md): 解決外掛程式錯誤、HDR 串流問題與畫格生成問題
- [開發資訊](docs/DEVELOPMENT.zh-TW.md): 開發環境、運作方式、選項、檔案結構、建置、手動復原

## 授權

本專案以 [GPL-3.0](LICENSE) 授權發布。所使用的第三方軟體聲明請見 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)。
