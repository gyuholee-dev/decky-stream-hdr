# 疑難排解

[README](../README.zh-TW.md) · [English](TROUBLESHOOTING.md) · [한국어](TROUBLESHOOTING.ko.md) · [日本語](TROUBLESHOOTING.ja.md) · [简体中文](TROUBLESHOOTING.zh-CN.md)

## 解決外掛程式錯誤

### 一般錯誤的解決方法

- **出現「HDR 未套用，請重新開始。」通知時**
  - 結束串流，確認外掛程式已就緒後重新開始串流。
- **面板上顯示錯誤通知時**
  - 結束串流，確認外掛程式已就緒後重新開始串流。
- **重新串流後錯誤仍未解決時**
  - 在 Decky 中停用或移除外掛程式，再重新啟動 Steam。
- **Steam 畫面或遊戲模式出現問題時**
  - 關閉系統，再依下方說明以「安全模式」啟動。進入安全模式後，停用或移除外掛程式。
- **更新 Steam 後外掛程式無法正常運作時**
  - 請在外掛程式儲存庫確認是否有更新。若沒有新版本，請停用或移除外掛程式後重新啟動 Steam。

### 安全模式

當外掛程式的問題造成無法進入 Steam 或難以操作畫面等嚴重錯誤時，可用此功能因應。安全模式下外掛程式停止運作，Steam 的原始系統檔案維持不變，因此可以安全地停用或移除外掛程式。

- 請透過關機或重新啟動讓裝置重新開機。
- 裝置開機時，在開機標誌出現之後開始按住音量＋鍵，直到進入 Steam 畫面為止。
- 若按住音量鍵開機，可能會執行裝置的韌體功能。請務必在開機標誌出現之後再按音量＋鍵。
- 安全模式在重新開機後仍會維持。如需解除，請在外掛程式選單中選擇「離開安全模式」。

---

## HDR 串流問題

- **無法進行 HDR 串流時**
  - 確認外掛程式選單中的 HDR Streaming 已開啟。若是在串流中開啟，請結束串流後重新開始。
  - 用戶端：開啟「設定 > 開發者」中的「HDR 相容性測試」，並在遠端暢玩的進階用戶端設定中開啟 HDR 與 PyroWave 影片。
  - 主機：開啟 Windows 的「使用 HDR」，並將遠端暢玩進階主機設定中的「串流顯示器 HDR」設為「預設」或「自訂」。
  - 遊戲：確認遊戲支援 HDR，且遊戲設定中已開啟 HDR。
- **主機沒有 HDR 螢幕時**
  - 請使用支援 HDR 的虛擬螢幕。Windows 主機建議使用 [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver)。
- **亮部偏弱或輸出峰值亮度顯示偏低時**
  - 主機螢幕回報的最高亮度可能低於實際值（例如 400 nits）。請以 Windows HDR Calibration 建立設定檔並套用到該螢幕，再重新啟動遊戲與串流。
- **主機處於睡眠狀態時**
  - 主機電腦處於睡眠狀態時無法開始串流。請設定 Wake-on-LAN，並在開始串流前以魔術封包喚醒主機。
- **沒有聲音時**
  - 若主機的音效輸出指定為螢幕，當螢幕處於省電狀態時開始串流，用戶端可能沒有聲音。請將音效裝置改為喇叭等。
- **約每 5 分鐘反覆出現嚴重卡頓時**
  - 原因可能是用戶端裝置週期性的 Wi-Fi 掃描（背景掃描）。使用 Decky 外掛程式 [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker) 固定目前連線的 Wi-Fi BSSID 即可解決。移動到其他地點時請解除固定。
- **6GHz Wi-Fi 下延遲偏高或發生封包遺失時**
  - 若路由器開啟了 MLO（Multi-Link Operation），不支援 MLO 的裝置（Wi-Fi 6E 等）在 6GHz 連線下可能延遲增加並發生封包遺失，難以順暢遊玩。請關閉 MLO 或連接 5GHz Wi-Fi。
- **遊戲像慢動作一樣運作時**
  - 當主機的畫格生成（NVIDIA Smooth Motion 等）與串流的畫格速率上限同時套用時，部分遊戲的實際畫格速率可能減半。此時建議關閉主機的畫格生成，改在用戶端使用 [LSFG-VK](https://lsfg-vk.dev/)。
- **外接顯示器輸出不穩定或出現嚴重削波時**
  - 確認外接顯示器的輸出已設為 HDR，並確認連接埠與線材的規格支援 4K HDR。

---

## 畫格生成問題

無法使用畫格生成時，Frame Generation 開關會以關閉狀態顯示，開關下方會說明原因。完成安裝或設定後，請在未串流的狀態下確認開關。

- **未安裝 LSFG-VK 時**
  - 安裝 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 以上版本，再於該外掛程式面板中安裝 LSFG-VK。
- **未安裝 Lossless Scaling 時**
  - 在用戶端安裝 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/)。
- **未變更 Lossless Scaling 的分支時**
  - 在 Steam 中開啟 Lossless Scaling 的內容，於測試版項目選擇 lsfg-vk 分支，並等待更新完成。
- **安裝 LSFG-VK 後未重新啟動 Steam 時**
  - 請重新啟動 Steam。Steam 只會將啟動時已安裝的 LSFG-VK 套用到串流。
- **安裝了 Decky 商店的 LSFG-VK 外掛程式時**
  - 畫格生成可能無法運作。請移除該外掛程式，安裝 Decky LSFG-VK 0.15.0 以上版本後重新啟動 Steam。
- **顯示 LSFG-VK 的設定或安裝狀態有問題時**
  - 重新安裝 Decky LSFG-VK，再重新啟動 Steam。
- **顯示找不到 Lossless Scaling 的 DLL 檔案時**
  - 在 Lossless Scaling 的內容中驗證遊戲檔案的完整性。
