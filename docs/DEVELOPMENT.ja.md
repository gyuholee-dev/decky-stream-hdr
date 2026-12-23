# 開発情報

[README](../README.ja.md) · [English](DEVELOPMENT.md) · [한국어](DEVELOPMENT.ko.md) · [简体中文](DEVELOPMENT.zh-CN.md) · [繁體中文](DEVELOPMENT.zh-TW.md)

## 開発環境

Node.js、yarn(1.x)、Python 3が必要です。注入ライブラリのビルドには、Linux上の`make`と`gcc`が必要です。

## テスト環境

- クライアントデバイス: Lenovo Legion Go 2 OLED
- クライアントOS: SteamOS 3.10.1、CachyOS(2026年12月8日時点: gamescope 3.17.0、カーネル7.3.7、mesa 26.3.1)。いずれもゲームモードで実行
- ホスト: AMD Ryzen 9 9950X3D、NVIDIA RTX 5090、Windows 11 Pro 26H2、GeForce Game Ready Driver 621.47
- 外部ディスプレイ: LG 45GX950A(USB-C)、Samsung G80SD(HDMI 2.1)
- ネットワーク: 2.5GbE有線接続、5GHz Wi-Fi接続、MLOをオフにした6GHz Wi-Fi接続
- 上記以外のデバイスやOS環境では、プラグインが動作しない、または動作が不安定になることがあります。

## 設計原則

- **変更するシステムファイルは`streaming_client`だけです。** 元のファイルは常に同じフォルダに`streaming_client.real`として保管し、プラグインの削除時やSteamの終了時に元に戻します。
- **Steamのファイル検査に合わせて、インストールと復元のタイミングを決めます。** Steamは起動のたびに`streaming_client`のサイズを検査し、異なる場合は更新として復元してから自分で再起動します。このときプラグインがすぐにラッパーをかぶせ直すと、Steamが同じ処理を繰り返す循環(ラッパー復元ループ)が生じ、ゲームモードが起動しなくなることがあります。そのため、Steamが終了したらまず元のファイルを復元し、Steamが起動してから一定時間が経ってからラッパーをインストールします。
- **ポーリングではなくイベントで動作します。** ファイルの変更は`inotify`、プロセスの終了は`pidfd`で検知し、タイマーによる定期チェックはしません。Steamが実行されていない間だけ、間隔を延ばしながら再確認します。
- **すべての機能はストリーミング専用です。** ラッパーは`streaming_client`にだけ影響し、色調整はストリーミングの開始時に適用して終了時に取り除きます。ローカルゲームには影響しません。
- **オプションの定義は1か所にまとめます。** 範囲、刻み、初期値、ストリーミング中に固定するかどうかを`py_modules/streamhdr/options.json`に置き、フロントエンド、バックエンド、ブラウザのモックアップが共通で読みます。

## 仕組み

1. **ラッパーのインストール:** `streaming_client`を`streaming_client.real`として保管し、同じ名前でシェルスクリプト(ラッパー)を置きます。ラッパーは`sdl_hdr_shim.so`があれば常に`LD_PRELOAD`を設定します。HDR Streamingのフラグ(`enabled`)がなければ`STREAMHDR_NO_HDR`を設定して、HDRの動作をしないようにします。`stream_event`ファイルに`start <pid> <appid>`(`appid`は`--appid`引数がある場合のみ)を記録してから、元のファイルを`exec`します。ラッパーは設定に関係なくインストールされ、オンかどうかはフラグファイルで決まります。
2. **HDRの要求:** Linux版SteamはX11上のSDLにディスプレイがHDRかを問い合わせると常に「いいえ」という答えを受け取るため、ホストにSDRを要求します。注入ライブラリ(`backend/src/sdl_hdr_shim.c`)が`SDL.display.HDR_enabled`の問い合わせに`true`を返し、SteamがHDRを要求するようにします。ストリーミング中に設定が変わると、クライアントはウィンドウの`SDL.window.HDR_enabled`を問い合わせます。ここにも`true`を返し、レンダラーがSDRに切り替わらないようにします。
3. **Content Brightness:** X11のSDLレンダラーはSDRの白を80 nitsとするため、ストリームが暗く見えます。注入ライブラリはレンダラーを作る直前に、ウィンドウのプロパティ`SDL.window.SDR_white_level`を`Content Brightness ÷ 80`に設定します。この値はストリームの最初のレンダラーを作るときに決まり、以降のレンダラーにもそのまま使われます。ストリーミング中の変更は、レンダラーではなく色調整のLUTにゲイン(`現在の値 ÷ ストリーム開始時の値`)として適用します。レンダラーのカラースケール(`SDL_SetRenderColorScale`)は、外部モニターなどでは画面に反映されないためです。
4. **解像度の調整(FSR Upscaling):** クライアントはストリームをディスプレイのサイズに自分で拡大・縮小して描画するため、gamescopeのスケーラー(FSR、クイックアクセスメニューのスケーリングモードとスケーリングフィルター)が使われません。HDR StreamingとFSR Upscalingがオンの場合、次のようにして、ローカルゲームと同じくgamescopeに拡大・縮小させます。
    - **ゲーム用のX画面で実行:** ストリーミングのウィンドウは本来Steam UIと同じX画面(`:0`)に表示されるため、この画面のサイズを変えるとクイックアクセスメニューも影響を受けて切れてしまいます。そこでプラグインは`upscale`フラグファイルを置き、ラッパーはゲームが実行される2つ目のX画面(`:1`)でクライアントを実行して、`stream_screen`ファイルで通知します。Steamのコンテナ内には`:1`のソケットファイルがないため、抽象ソケット(`/proc/net/unix`)で確認します。ゲームモードでない場合や`:1`がない場合は`:0`で実行し、解像度は変更しません。
    - **解像度の指定:** Steamの解像度制限(`localconfig.vdf`の`ClientConfig`、フィールド2と3)がディスプレイの解像度と異なる場合、ストリーム開始時に`GAMESCOPE_XWAYLAND_MODE_CONTROL`プロパティで`:1`をそのサイズに設定し、終了時に元に戻します。ディスプレイより大きいサイズを適用するには、プロパティの最後の値を`1`にする必要があります。`0`だとgamescopeがディスプレイのサイズに切り詰めます。
    - **スケーリングモード:** ディスプレイより小さい解像度制限は、スケーリングモードに従って拡大されます。ディスプレイより大きい16:9のストリームを16:10の画面に縮小する場合、自動、中央、画面に合わせるはいずれも上下に黒帯がある同じ画面になります。
5. **コントローラーオーバーレイ:** ゲームモードではSteamがこの設定を隠し、ストリーミングクライアントを`--controller-overlay-hotkey none`で実行します。Legion Go 2では仮想キーボードのために初期値がESCになり、ストリーミングメニューを開けませんでした。プラグインはリモートプレイのクライアント設定(プロトコルバッファのフィールド16)を`SteamClient.RemotePlay`で読み書きして、値をSteamに保存します。クイックアクセスのパネルには`SteamClient.RemotePlay`がないため、パネルを開いたメインページ(`window.opener`)から取得します。ラッパー(v5)は`--settingsdata`に含まれる保存値で`--controller-overlay-hotkey none`を置き換えて実行し、自動または値がない場合はSteamが渡した引数をそのまま使います。クライアントは起動時に一度だけ読むため、ストリーミング中は変更できません。
6. **フレーム生成:** LSFG-VK 2(Decky LSFG-VK 0.15、DLLは`lsfg-vk.dll`)とLSFG-VK 1(0.12、`Lossless.dll`)に対応し、設定ファイル(`~/.config/lsfg-vk/conf.toml`)の`version`で区別します。どちらもLossless Scalingの`lsfg-vk`ブランチが必要です。判定とプロファイルの処理は`py_modules/streamhdr/lsfg.py`にあります。
    - **専用プロファイル:** LSFG-VK 2はこのデバイスにインストールされたゲームを基にプロファイル一覧を作るため、ホストにしかないゲームにはプロファイルがありません。そこでプラグインが`StreamHDR`プロファイル(`multiplier = 2`、`flow_scale = 0.8`)を追加し、すべてのストリーミングで使います。LSFG-VKの一覧には`active_in`に数値IDが1つあるプロファイルが表示されるため、このデバイスのゲームではないnon-Steam範囲のID(`4058817317`)を入れます。既存のプロファイルの設定は上書きせず、`active_in`がない場合にのみ追加し、ファイルの他の部分には触れません。プラグインを削除すると、このプロファイルだけを削除します。LSFG-VK 1では、LSFG-VKで選択されている`current_profile`を使います。
    - **利用可否の判定:** 動作しないDLLに当たったLSFG-VKはプログラムを終了させ、ストリーミングクライアントがこうして終了するとシステム全体が停止します。そのため、すべての条件が確認できた場合にだけオンにし、1つでも満たさなければスイッチに関係なくオフにして、パネルに理由を表示します。

        | 理由 | 条件 |
        |---|---|
        | `lsfg_missing` | LSFG-VKのVulkanレイヤーのマニフェストまたはライブラリがない |
        | `config_missing` | 設定ファイルまたは`version`がない(LSFG-VK 1は`current_profile`がない場合も含む) |
        | `engine_mismatch` | 設定のバージョンがインストール済みのLSFG-VKと異なる |
        | `ls_missing` | Lossless Scalingがない |
        | `ls_updating` | `appmanifest`の`StateFlags`が`4`(インストール完了)ではない |
        | `ls_branch` | `BetaKey`が`lsfg-vk`ではない |
        | `dll_missing` | DLLファイルがない(設定の`dll`パス、なければLossless Scalingのフォルダ) |
        | `probe_failed` | LSFG-VK 1のみ。`vulkaninfo`で確認したところシェーダーの抽出に失敗した |
        | `steam_restart` | 実行中のSteamの実行環境にLSFG-VKのレイヤーがない。Steamは起動時にインストールされていたVulkanレイヤーだけを提供するため、後からインストールしたLSFG-VKはSteamを再起動するまでストリーミングに適用されない |

        判定は、プラグインの読み込み時、パネルを開いたとき、Frame Generationを変更したとき、監視ファイルが変わったとき、ストリーミングクライアントの起動時に行います。ストリーミング中は行いません。
    - **フラグと再確認:** オンにできる場合は、`lsfg`フラグの1行目にバージョン(`v1`または`v2`)、続く行に確認したライブラリとDLLの`パス|サイズ|更新時刻`を書きます。ラッパーはストリーミング開始の直前にこれを再び比較し、1つでも異なればフレーム生成なしで開始します。ラッパーはSteamの実行環境内で動くため、その中のレイヤー一覧(`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`)も確認します。バックエンドは`steamrt64/steam`プロセスの`/proc/<pid>/root`を通じて同じ一覧を読み、読めない場合はこの条件ではオフにしません。
    - **適用:** ラッパーはLSFG-VK 2には`LSFGVK_PROFILE=StreamHDR`、LSFG-VK 1には`LSFG_PROCESS=<current_profile>`を指定し、`STREAMHDR_LSFG=1`を設定します。フレーム生成を使わないストリーミングには`DISABLE_LSFGVK=1`を指定します。LSFG-VK 2はすべてのVulkanプログラムに適用されるレイヤーだからです。
    - **ストリーミング中の設定変更:** LSFG-VKは、アプリがswapchainを作り直さないと新しい値を読みませんが、ストリーミングクライアントは作り直しません。`STREAMHDR_LSFG`がある場合、注入ライブラリは設定ファイル(`LSFGVK_CONFIG`、`LSFG_CONFIG`または既定のパス)の変更を監視し、垂直同期を一瞬切り替えて作り直させます。
7. **色域の記録:** 注入ライブラリは、クライアントが作る映像(YCbCr)テクスチャの色域と伝達関数を`host_gamut`ファイルに記録します。
8. **インストールのタイミング:** ラッパーはSteamの実行中にのみインストールします。元のファイルが正常な状態だった場合(プラグインの読み込み時に元のファイルだった、またはSteam終了時に復元した)は、Steamの起動から15秒後にインストールします。ラッパーが残ったままSteamが起動した可能性がある場合(強制電源オフなど)は、Steamがファイルを復元して再起動する時間を考慮して30秒待ちます。この間にパネルで設定を変えても、すぐにはインストールせず設定だけを保存します。ラッパーと注入ライブラリがインストールされ、エラーでもセーフモードでもない状態を「準備完了」とみなします。
9. **Steam終了時の復元:** `steamrt64/steam`プロセスを`pidfd`で監視し、Steamの最上位クライアントが終了したらすぐに元のファイルを復元します。実行中のSteamクライアントが起動した子プロセス(ゲーム終了時に終わるプロセスなど)は親が生きているため、Steamの終了とはみなしません。ここで復元すると、Steamが実行中のままラッパーが外れ、再インストールまでの15秒間プラグインの準備ができず、その間に始めたストリーミングには適用されないためです。プロセスが終了するたびに、その親とコマンドラインの先頭をログに残します。
10. **ストリーミングの検知:** ラッパーが書く`stream_event`を読んで開始を把握し、そのプロセスの終了は`pidfd`で受け取ります。開始と終了は`status`イベントでパネルに伝え、通知ボックスとオプションのロックに使います。ラッパーのインストール前に始まったストリームは、`inotify`で`streaming_client`ファイルが開かれたことを検知し、1秒後に実行中のクライアントのライブラリ一覧に注入ライブラリがあるかを確認して見つけます。なければ`status`の`stream`を「未適用」(`missed`)にし、そのプロセスの終了も`pidfd`で受け取ります。
11. **色調整:** Contrast、Gamma、SaturationとContent Brightnessの変化分(ゲイン)から17×17×17の3D LUT(`.cube`)を作り、gamescopeの`GAMESCOPE_COLOR_LOOK_PQ`プロパティに`xprop`で指定します。設定の組み合わせごとに`look_pq_s###_c###_g###_p###.cube`ファイルを作って他は整理し、3つの値がすべて初期値でゲインが1ならプロパティを削除します。`xprop`が必要で(SteamOSには標準で含まれます)、ない場合は色調整とストリーミング中のContent Brightnessの変更が適用できず、エラーボックスを表示します。HDRストリーミング自体と開始時のContent Brightnessは`xprop`を使いません。
12. **分析ツール:** HDRデバッグの可視化はgamescopeの`GAMESCOPE_DEBUG_HDR_HEATMAP`と`GAMESCOPE_RESHADE_EFFECT`(`lilium__hdr_analysis.fx`)プロパティで切り替え、ストリーミング開始時に適用して終了時に削除します。ストリーム情報はクライアントのログ(`/tmp/streaming_client.log`)、Steamの`console-linux.txt`、`host_gamut`ファイルから読みます。
13. **復元の繰り返しの防止:** Steamが10分以内に3回元のファイルを復元すると、再インストールをやめてエラーボックスを表示します。HDR Streamingを切り替えるか、プラグインを再読み込みすると再試行します。
14. **セーフモード:** プラグインの読み込みやSteamの終了からラッパーのインストールまで(最長5分)、音量+キーのある入力デバイス(`/dev/input/event*`)を監視します。3秒以上押されると`safe_mode`ファイルを作り、元のファイルを復元してイベント監視を停止します。他のプログラムがデバイスを占有していても分かるように、監視中は1秒ごとにキーの状態も確認します。解除するとファイルを削除し、通常どおりインストールの待機を始めます。
15. **トースト:** プラグインが表示するトーストは3種類です。セーフモードと準備完了のトーストはSteamの画面が表示されてから出します(Steamのサービス準備完了の信号`App.WaitForServicesInitialized`の5秒後、信号がなければ20秒後)。この待機はプラグインの読み込み時に一度だけ始めます。
    - **セーフモード:** セーフモードで起動すると一度表示します。
    - **未適用:** ラッパーのインストール前に始まったストリーミングを検知するとすぐに表示します。画面の準備を待たず、パネルが閉じていても表示します。セーフモードでは表示しません。
    - **準備完了:** Steamの起動後、プラグインが最初に準備できたときに一度表示します。Steamのウィンドウに印を残すため、プラグインを再読み込みしても繰り返さず、Steamを再起動すると再び表示します。ストリーミング中は表示せず、終了から2秒後に表示します。準備前に始まったストリーミングが準備前に終わった場合は、準備でき次第表示します。表示の直前に状態を再確認し、ストリーミング中か準備できていなければ表示せず、次の状態変化で判定し直します。
16. **ゲームごとのプロファイル:** Content Brightness、Contrast、Gamma、Saturationをゲームごとに保存します。他のオプションは常にGlobalの値です。
    - **ゲームの識別:** ラッパーが`stream_event`に書く`--appid`を使います。プロセスのコマンドラインは`exec`直後にはまだないことがあるためです。プラグインの読み込み前から実行中のストリームは`/proc/<pid>/cmdline`から読みます。ゲームが分からない場合はプロファイルのメニューを表示しません。ゲーム名はSteamライブラリ(`appStore`)から読みます。
    - **保存:** `settings.json`の`games`にappidごとに4つの値を置きます。スイッチをオンにすると現在のGlobalの値をコピーして作り、オフにすると削除します。スイッチはストリーミング中のみ表示され、セーフモードでは動作しません。
    - **適用:** ストリーミング開始時にそのゲームのプロファイルがあればその値を読み書きし、終了するとGlobalの値に戻ります。`paper_white`ファイルには常にGlobalの値を書きます。注入ライブラリはレンダラー作成時にこれを読むため、ゲームのContent BrightnessはLUTのゲイン(`ゲームの値 ÷ ストリーム開始時のGlobalの値`)として適用します。
    - **初期化:** プロファイル使用中のReset All Settingsは、そのゲームのプロファイルだけを初期値に戻します。それ以外はGlobal設定だけを戻し、ゲームのプロファイルは残します。
    - **スライダー:** Steamのスライダーは最後に通知した値を再び通知しません。スイッチや初期化のようにスライダー以外で値が変わると入力が無視されるため、スライダーを作り直します(`option-fields.tsx`)。
17. **メニュー表示中のストリーミング停止:** オンの場合、Steamメニューやクイックアクセスメニューを開いている間、ストリーミング中のゲームの`streaming_client`(`--appid`が一致するプロセス)を`SIGSTOP`で停止し、閉じると`SIGCONT`で再開します。メニューの状態はSteam UIの`MenuStore.m_eOpenSideMenu`を監視するため、Steamの更新で動作しなくなることがあります。Input Extenderも同じプロセスを停止するため、`/run/user/<uid>/`の`stream-freeze`(このプラグイン、内容はPID)と`hix-freeze`(Input Extender、読み取りのみ)を`stream-freeze.lock`の`flock`をかけた状態で扱い、相手が停止させている間は`SIGCONT`を送りません。

## オプション

| オプション | 初期値 | 範囲 | 備考 |
|---|---|---|---|
| HDR Streaming | オン | オン / オフ | ストリーミング中は変更不可、次の接続から適用 |
| FSR Upscaling | オン | オン / オフ | ストリーミング中は変更不可、次の接続から適用 |
| Frame Generation | オフ | オン / オフ | LSFG-VKとLossless Scalingが必要、条件を満たさなければオフ、ストリーミング中は変更不可、次の接続から適用 |
| コントローラーオーバーレイ | 自動 | 自動 / Start / Back / Guide / Y / 使用しない | Steamのリモートプレイのクライアント設定に保存(プラグインの設定ファイルには保存しない)、ストリーミング中は変更不可、次の接続から適用 |
| Content Brightness | 200 nits | 80～480 nits、10 nits刻み | ストリーミング中に変更可能 |
| Contrast | 100% | 0～200%、5刻み | ストリーミング中に変更可能 |
| Gamma | 1.00 | 0.50～2.00、0.05刻み | ストリーミング中に変更可能 |
| Saturation | 100% | 0～200%、5刻み | ストリーミング中に変更可能 |

Content Brightness、Contrast、Gamma、Saturationはゲームごとのプロファイルにも保存できます。Reset All Settingsはプラグインのオプションを初期値に戻し(プロファイル使用中はそのプロファイルのみ)、ストリーミング中に変更できないオプション(HDR Streaming、FSR Upscaling、Frame Generation)はそのままにします。コントローラーオーバーレイとHDRデバッグの可視化は初期化の対象ではありません。

## 明るさの計算

WindowsホストとSteamOS 3.10.1でテストした内容です。ストリームの明るさは次の順で決まります。

1. ホストのゲームがHDRコンテンツの輝度を決めます(ゲーム設定の最大輝度など)。
2. ホストのWindowsのSDRコンテンツの明るさ(スライダー値s)が、ストリームの基準白を`80 + 4 × s` nitsに定めます。スライダーが50なら280 nitsです。
3. クライアントはこの基準白をContent Brightnessとして描き直します。コンテンツの輝度は`Content Brightness ÷ ホストの基準白`倍になり、この比をPW補正と呼びます。ホストのSDRコンテンツの明るさが50で、Content Brightnessが初期値の200 nitsなら、PW補正は200 nits ÷ 280 nits ≈ 0.71です。ホストのSDRコンテンツの明るさを下げると補正が大きくなって明るくなり、上げると暗くなります。
4. gamescopeが明るさスライダーのゲインを掛けて描画します。

ゲームの最大輝度とペーパーホワイトはホストのコンテンツを変えるだけで、PW補正は変えません。

### レンダリング上限

レンダリング上限は、実際のディスプレイに何nitsで表示されるかに関係なく、HDRコンテンツが持てる最大輝度の上限です。これを超えるコンテンツの輝度はすべて同じ白で描かれ、クリッピングが生じます。上限は明るさスライダーのゲインに反比例し、`約1850 nits ÷ ゲイン`です。測定誤差は約±5%です。

| 明るさスライダー | ゲイン | レンダリング上限 |
|---|---|---|
| 100 | 3.0 | 約617 nits |
| 88 | 2.395 | 約772 nits |
| 80 | 1.945 | 約951 nits |
| 76 | 1.753 | 約1055 nits |

ホストのコンテンツの輝度にPW補正を掛けた値がレンダリング上限を超えるとクリッピングが生じます。ホストのSDRコンテンツの明るさ50、Content Brightness 200 nitsの場合、ホストのゲームの最大輝度が800 nitsならコンテンツの値は約571 nitsで、スライダー100ではクリッピングは起きません。1000 nitsなら約714 nitsとなり、クリッピングが生じます。

## ファイル構成

```
plugin.json, package.json    プラグイン情報とビルド設定(バージョンの基準はpackage.json)
main.py                      バックエンドの入口(モジュールに委譲)
py_modules/streamhdr/        バックエンド
  options.json               オプション定義の唯一の情報源
  options.py                 オプションの読み込みと値の検証
  controller.py              設定、ラッパー、gamescopeをまとめ、状態とオプション変更を処理
  wrapper.py                 ラッパーのインストール、確認、復元
  streaming_client.sh.tmpl   ラッパースクリプトのテンプレート
  clientconfig.py            Steamのリモートプレイ設定(localconfig.vdf)から解像度制限を読む
  events.py                  inotifyとpidfdのイベント(ファイル変更、ストリーミングとSteamの開始・終了)
  safemode.py                セーフモードのキー検知
  look.py                    コントラスト・ガンマ・彩度のLUT生成
  gamescope.py               gamescope環境の読み込み、xpropプロパティの設定と削除
  paperwhite.py              Content Brightnessの値ファイル
  lsfg.py                    フレーム生成の利用可否判定とLSFG-VK専用プロファイル
  streaminfo.py              分析ツール用のストリーム情報の読み込み
  paths.py, settings.py, errors.py
src/                         フロントエンド(React、Decky UI)
  index.tsx                  パネル
  header.tsx                 メニューヘッダー
  collapsible.tsx            開閉するグループ(Color Adjustment、Analysis Tools)
  option-fields.tsx          オプション項目(スイッチ、スライダー)
  game-profile.tsx           ゲームごとのプロファイルの表示とスイッチ
  value-row.tsx              名前と値を1行で表示する項目
  keep-all.tsx, word-breaks.ts  説明文の単語単位の改行
  overlay-hotkey.ts          コントローラーオーバーレイ: リモートプレイ設定の読み書き
  overlay-hotkey-field.tsx   コントローラーオーバーレイのドロップダウン
  analysis-tools.tsx         分析ツール
  info-page.tsx              Plugin Infoページ
  status.ts                  バックエンドの状態とイベント
  view.ts                    状態に応じてパネルの表示内容を決定
  safe-toast.ts              セーフモードのトースト
  missed-toast.ts            未適用のトースト
  ready-toast.ts             準備完了のトースト
  locales/                   文言(en.tsが基準、ko.ts、ja.ts、zh-CN.ts、zh-TW.ts)
backend/                     注入ライブラリのソース(src/sdl_hdr_shim.c)とビルド設定
preview/                     ブラウザのモックアップ(Steam UIを模したmock_steam.cssを使用)
scripts/                     package.sh(リリースzip)、install.sh(ターミナルからのインストール)、install-dev.sh(デバイスへのインストール)
tests/                       バックエンドの単体テスト
docs/                        トラブルシューティングと開発情報の文書
```

プラグインがデバイスに作るファイルは次のとおりです。

| パス | 内容 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | ラッパースクリプト(元のファイルは`streaming_client.real`) |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 注入ライブラリ |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streamingフラグ(あればオン) |
| `~/.local/share/decky-stream-hdr/safe_mode` | セーフモードフラグ(あればセーフモード) |
| `~/.local/share/decky-stream-hdr/lsfg` | フレーム生成フラグ(あればオン。LSFG-VKのバージョンと確認したファイルの状態) |
| `~/.local/share/decky-stream-hdr/host_gamut` | 注入ライブラリが記録するホスト映像の色域 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightnessの値 |
| `~/.local/share/decky-stream-hdr/stream_event` | ラッパーが記録するストリーミング開始イベント |
| `~/.local/share/decky-stream-hdr/upscale` | 解像度調整フラグ(あればラッパーがクライアントを`:1`で実行) |
| `~/.local/share/decky-stream-hdr/stream_screen` | 現在のストリームを`:1`で実行したことをラッパーが知らせるファイル |
| `~/.local/share/decky-stream-hdr/luts/` | 色調整のLUTファイル |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | オプションの値とゲームごとのプロファイル |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VKの設定ファイル(プラグインは`StreamHDR`プロファイルのみ追加) |

## 開発コマンド

フロントエンドは次のコマンドでインストール、検査、テスト、ビルドします。

```bash
yarn install
yarn typecheck    # 型チェック
yarn test         # バックエンドの単体テスト(unittest)
yarn build        # フロントエンドのビルド(dist/)
yarn serve        # ブラウザのモックアップ: http://localhost:5173/ (Languageの選択または?lang=en, ko, ja, zh-CN, zh-TW)
```

モックアップはDeckyとSteam UIの模擬実装のため、間隔やフォントは近似値です。最終的な見た目はデバイスで確認してください。

注入ライブラリはLinuxでのみビルドできるため、リリースzipはLinuxマシンで作成します。

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

リリース時は`release/`の3つのファイルをGitHub Releasesにアップロードします。`decky-stream-hdr-<version>.zip`、そのチェックサムファイル`decky-stream-hdr-<version>.zip.sha256`、ターミナル用インストールスクリプト`install.sh`です。`install.sh`は最新リリースのzipをダウンロードしてチェックサムを確認してから、Decky LoaderのローカルAPIにインストールを依頼するため、Deckyの開発者モードは不要です。すでにインストールされている場合は最新バージョンに更新します。

開発中は、デバイスでリポジトリを取得し、ビルドからDeckyへのインストールまでを一度に行えます。`sudo`のパスワードを求められます。

```bash
git pull
sh scripts/install-dev.sh
```

## 手動復旧

プラグインを削除できない場合や、Steamの更新画面が繰り返し表示されてゲームモードが起動しない場合は、SSHまたはTTYで接続して次を順に実行してください。

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

2つ目のコマンドでファイルがないと表示された場合は、すでに元のファイルに復元されているので、飛ばしてください。

## 多言語対応

UIと情報ページは英語、韓国語、日本語、簡体字中国語、繁体字中国語に対応し、READMEと文書も同じ5言語で提供します。文言は`src/locales/`の`en.ts`(基準言語)、`ko.ts`、`ja.ts`、`zh-CN.ts`、`zh-TW.ts`にあります。表示言語はSteamの言語設定に従い、対応していない言語は英語で表示します。Steamで使われる用語は各言語のSteam画面の表記に従い、OLEDやHDRのように英語で通用する技術用語は英語で書きます。日本語と中国語の説明文は`src/word-breaks.ts`が単語単位で改行します。1つの用語が2行に分かれる場合は、そのファイルの一覧に追加してください。言語を追加するには`src/locales/<言語>.ts`を作成し、`src/locales/index.ts`に登録してください。情報ページの内容は[README](../README.ja.md)の紹介段落と「使い方」から「既知の問題」までと同じに保ちます(インストール方法は情報ページにありません)。[トラブルシューティング](TROUBLESHOOTING.ja.md)は情報ページには載せず、GitHubの文書を案内します。
