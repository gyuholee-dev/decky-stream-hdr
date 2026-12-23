# 개발 정보

[README](../README.ko.md) · [English](DEVELOPMENT.md) · [日本語](DEVELOPMENT.ja.md) · [简体中文](DEVELOPMENT.zh-CN.md) · [繁體中文](DEVELOPMENT.zh-TW.md)

## 개발 환경

Node.js, yarn(1.x), Python 3이 필요하고, 주입 라이브러리를 빌드하려면 Linux에서 `make`와 `gcc`가 필요합니다.

## 테스트 환경

- 클라이언트 기기: Lenovo Legion Go 2 OLED
- 클라이언트 OS: SteamOS 3.10.1, CachyOS(2026년 12월 8일 기준: gamescope 3.17.0, 커널 7.3.7, mesa 26.3.1). 모두 게임 모드로 실행
- 호스트: AMD Ryzen 9 9950X3D, NVIDIA RTX 5090, Windows 11 Pro 26H2, GeForce Game Ready Driver 621.47
- 외장 디스플레이: LG 45GX950A (USB-C), Samsung G80SD (HDMI 2.1)
- 네트워크: 2.5GbE 유선 연결, 5GHz Wi-Fi 연결, MLO를 끈 6GHz Wi-Fi 연결
- 이외의 기기와 OS 환경에서는 플러그인이 동작하지 않거나 동작이 불안정할 수 있습니다.

## 설계 원칙

- **수정하는 시스템 파일은 `streaming_client` 하나뿐입니다.** 원본은 항상 같은 폴더에 `streaming_client.real`로 보관하고, 플러그인을 제거하거나 Steam이 종료될 때 원래대로 되돌립니다.
- **Steam의 파일 검사에 맞춰 설치와 복원 시점을 정합니다.** Steam은 시작할 때마다 `streaming_client`의 크기를 검사하고, 다르면 업데이트로 복원한 뒤 스스로 다시 시작합니다. 이때 플러그인이 곧바로 래퍼를 다시 씌우면 Steam이 같은 절차를 되풀이하는 순환(래퍼 복원 루프)이 생겨 게임 모드가 부팅되지 않을 수 있습니다. 그래서 Steam이 종료되면 원본을 먼저 복원하고, Steam이 시작된 뒤 일정 시간이 지나야 래퍼를 설치합니다.
- **폴링 대신 이벤트로 동작합니다.** 파일 변경은 `inotify`로, 프로세스 종료는 `pidfd`로 감지하고 타이머로 주기 점검을 하지 않습니다. Steam이 실행되지 않는 동안에만 점검 간격을 늘려 가며 다시 확인합니다.
- **모든 기능은 스트리밍 전용입니다.** 래퍼는 `streaming_client`에만 영향을 주고, 색 조정은 스트리밍이 시작될 때 적용했다가 끝나면 제거합니다. 로컬 게임에는 영향을 주지 않습니다.
- **옵션 정의는 한 곳에 둡니다.** 범위, 단계, 기본값, 스트리밍 중 고정 여부를 `py_modules/streamhdr/options.json` 하나에 두고 프런트엔드, 백엔드, 브라우저 목업이 함께 읽습니다.

## 동작 방식

1. **래퍼 설치:** `streaming_client`를 `streaming_client.real`로 보관하고 같은 이름으로 쉘 스크립트(래퍼)를 둡니다. 래퍼는 `sdl_hdr_shim.so`가 있으면 항상 `LD_PRELOAD`를 겁니다. HDR Streaming 플래그(`enabled`)가 없으면 `STREAMHDR_NO_HDR`을 설정해 HDR 동작을 하지 않게 합니다. `stream_event` 파일에 `start <pid> <appid>`(`appid`는 `--appid` 인자가 있을 때만)를 기록한 뒤 원본을 `exec`합니다. 래퍼는 설정과 상관없이 설치되며, 켜짐 여부는 플래그 파일이 정합니다.
2. **HDR 요청:** 리눅스용 Steam은 X11 위의 SDL에서 디스플레이의 HDR 여부를 물었을 때 항상 "없음"으로 답을 받아 호스트에 SDR을 요청합니다. 주입 라이브러리(`backend/src/sdl_hdr_shim.c`)가 `SDL.display.HDR_enabled` 질의에 `true`를 답해서 Steam이 HDR로 요청하게 만듭니다. 스트리밍 중에 설정이 바뀌면 클라이언트는 창의 `SDL.window.HDR_enabled`를 묻는데, 여기에도 `true`를 답해 렌더러가 SDR로 바뀌지 않게 합니다.
3. **Content Brightness:** X11의 SDL 렌더러는 SDR 흰색 기준을 80 nits로 잡아 스트림이 어둡게 보입니다. 주입 라이브러리가 렌더러를 만들기 직전에 창 속성 `SDL.window.SDR_white_level`을 `Content Brightness ÷ 80`으로 설정합니다. 이 값은 스트림의 첫 렌더러를 만들 때 정해져 이후 렌더러에도 그대로 쓰입니다. 스트리밍 중의 변경은 렌더러가 아니라 색 조정의 LUT에 게인(`현재 값 ÷ 스트림이 시작될 때의 값`)으로 적용합니다. 렌더러의 색 게인(`SDL_SetRenderColorScale`)은 외장 모니터 등에서 화면에 반영되지 않기 때문입니다.
4. **해상도 조정(FSR Upscaling):** 클라이언트는 스트림을 디스플레이 크기로 직접 확대하거나 축소해서 그리기 때문에 gamescope의 스케일러(FSR, 퀵 메뉴의 비율 모드와 스케일링 필터)가 쓰이지 않습니다. HDR Streaming과 FSR Upscaling이 켜져 있으면 다음과 같이 로컬 게임처럼 gamescope가 확대하거나 축소하도록 만듭니다.
    - **게임용 X 화면에서 실행:** 스트리밍 창은 본래 Steam UI와 같은 X 화면(`:0`)에 뜨므로, 이 화면의 크기를 바꾸면 퀵 메뉴도 함께 영향을 받아 잘립니다. 그래서 플러그인이 `upscale` 플래그 파일을 두고, 래퍼가 클라이언트를 게임이 실행되는 두 번째 X 화면(`:1`)에서 실행한 뒤 `stream_screen` 파일로 알립니다. Steam의 컨테이너 안에는 `:1`의 소켓 파일이 없으므로 추상 소켓(`/proc/net/unix`)으로 확인합니다. 게임 모드가 아니거나 `:1`이 없으면 `:0`에서 실행하고 해상도를 바꾸지 않습니다.
    - **해상도 지정:** Steam의 해상도 제한(`localconfig.vdf`의 `ClientConfig`, 필드 2와 3)이 디스플레이 해상도와 다르면, 스트림이 시작될 때 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 속성으로 `:1`의 해상도를 그 값으로 지정하고 스트리밍이 끝나면 되돌립니다. 속성의 마지막 값을 `1`로 두어야 디스플레이보다 큰 해상도가 적용됩니다. `0`이면 gamescope가 디스플레이 크기로 잘라냅니다.
    - **비율 모드:** 해상도 제한이 디스플레이보다 작으면 비율 모드에 따라 확대합니다. 디스플레이보다 큰 16:9 스트림을 16:10 화면에 축소할 때는 자동, 가운데, 맞춤이 모두 위아래에 검은 띠가 있는 같은 화면이 됩니다.
5. **Controller Overlay:** Steam은 게임 모드에서 이 설정을 숨기고 스트리밍 클라이언트를 `--controller-overlay-hotkey none`으로 실행합니다. Legion Go 2는 가상 키보드 때문에 기본값이 ESC로 잡혀 스트리밍 메뉴를 열 수 없었습니다. 플러그인은 Remote Play 클라이언트 설정(프로토콜 버퍼의 필드 16)을 `SteamClient.RemotePlay`로 읽고 써서 값을 Steam에 저장합니다. 퀵 액세스 패널에는 `SteamClient.RemotePlay`가 없어 패널을 연 메인 페이지(`window.opener`)에서 가져옵니다. 래퍼(v5)는 `--settingsdata`에 담긴 저장값으로 `--controller-overlay-hotkey none`을 바꿔 실행하며, 자동이거나 값이 없으면 Steam이 준 인자를 그대로 둡니다. 클라이언트가 시작할 때 한 번만 읽는 값이라 스트리밍 중에는 변경할 수 없습니다.
6. **프레임 생성:** LSFG-VK 2(Decky LSFG-VK 0.15, DLL은 `lsfg-vk.dll`)와 LSFG-VK 1(0.12, `Lossless.dll`)을 지원하며, 설정 파일(`~/.config/lsfg-vk/conf.toml`)의 `version`으로 구분합니다. 두 버전 모두 Lossless Scaling의 `lsfg-vk` 브랜치가 필요합니다. 판정과 프로필 처리는 `py_modules/streamhdr/lsfg.py`에 있습니다.
    - **전용 프로필:** LSFG-VK 2는 프로필 목록을 이 기기에 설치된 게임 기준으로 만들기 때문에 호스트에만 설치된 게임에는 프로필이 없습니다. 그래서 플러그인이 `StreamHDR` 프로필(`multiplier = 2`, `flow_scale = 0.8`)을 추가해 모든 스트리밍에 씁니다. LSFG-VK의 목록에는 `active_in`에 숫자 ID가 하나 있는 프로필이 나타나므로, 이 기기의 게임이 아닌 non-Steam 범위의 ID(`4058817317`)를 넣습니다. 이미 있는 프로필의 설정은 덮어쓰지 않고 `active_in`이 없을 때만 채우며, 파일의 나머지는 건드리지 않습니다. 플러그인을 제거하면 이 프로필만 삭제합니다. LSFG-VK 1은 LSFG-VK가 선택해 둔 `current_profile`을 그대로 씁니다.
    - **가능 여부 판정:** 동작하지 않는 DLL을 만난 LSFG-VK는 프로그램을 종료시키고, 스트리밍 클라이언트가 이렇게 끝나면 시스템 전체가 멈춥니다. 그래서 모든 조건이 확인될 때만 켜고, 하나라도 어긋나면 스위치와 관계없이 끈 뒤 패널에 사유를 표시합니다.

        | 사유 | 조건 |
        |---|---|
        | `lsfg_missing` | LSFG-VK의 Vulkan 레이어 목록 파일이나 라이브러리가 없음 |
        | `config_missing` | 설정 파일이나 `version`이 없음 (LSFG-VK 1은 `current_profile`이 없는 경우 포함) |
        | `engine_mismatch` | 설정의 버전과 설치된 LSFG-VK의 버전이 다름 |
        | `ls_missing` | Lossless Scaling이 없음 |
        | `ls_updating` | `appmanifest`의 `StateFlags`가 `4`(설치 완료)가 아님 |
        | `ls_branch` | `BetaKey`가 `lsfg-vk`가 아님 |
        | `dll_missing` | DLL 파일이 없음 (설정의 `dll` 경로, 없으면 Lossless Scaling 폴더) |
        | `probe_failed` | LSFG-VK 1 전용. `vulkaninfo`로 확인했을 때 셰이더 추출에 실패함 |
        | `steam_restart` | 실행 중인 Steam의 실행 환경에 LSFG-VK의 레이어가 없음. Steam은 시작할 때 설치되어 있던 Vulkan 레이어만 제공하므로, 그 뒤에 설치한 LSFG-VK는 Steam을 재시작해야 스트리밍에 적용됨 |

        판정은 플러그인이 로드될 때, 패널을 열 때, Frame Generation을 바꿀 때, 감시 파일이 바뀔 때, 스트리밍 클라이언트가 실행될 때 다시 합니다. 스트리밍 중에는 하지 않습니다.
    - **플래그와 재확인:** 켤 수 있으면 `lsfg` 플래그의 첫 줄에 버전(`v1` 또는 `v2`), 이어지는 줄에 확인한 라이브러리와 DLL의 `경로|크기|수정 시각`을 씁니다. 래퍼는 스트리밍 시작 직전에 이 값을 다시 비교해 하나라도 다르면 프레임 생성 없이 시작합니다. 래퍼는 Steam의 실행 환경 안에서 실행되므로 그 안의 레이어 목록(`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`)도 확인합니다. 백엔드는 `steamrt64/steam` 프로세스의 `/proc/<pid>/root`를 통해 같은 목록을 읽으며, 읽을 수 없으면 이 조건으로는 끄지 않습니다.
    - **적용:** 래퍼는 LSFG-VK 2에는 `LSFGVK_PROFILE=StreamHDR`, LSFG-VK 1에는 `LSFG_PROCESS=<current_profile>`을 지정하고 `STREAMHDR_LSFG=1`을 설정합니다. 프레임 생성을 켜지 않는 스트리밍에는 `DISABLE_LSFGVK=1`을 지정합니다. LSFG-VK 2는 모든 Vulkan 프로그램에 적용되는 레이어이기 때문입니다.
    - **스트리밍 중 설정 변경:** LSFG-VK는 설정이 바뀌면 앱이 swapchain을 다시 만들어야 새 값을 읽는데 스트리밍 클라이언트는 다시 만들지 않습니다. `STREAMHDR_LSFG`가 있으면 주입 라이브러리가 설정 파일(`LSFGVK_CONFIG`, `LSFG_CONFIG` 또는 기본 경로)의 변경을 보고 수직 동기를 잠깐 전환해 다시 만들게 합니다.
7. **색역 기록:** 주입 라이브러리가 클라이언트가 만드는 영상(YCbCr) 텍스처의 색역과 전달 함수를 `host_gamut` 파일에 기록합니다.
8. **설치 시점:** 래퍼는 Steam이 실행 중일 때만 설치합니다. 원본이 깨끗하게 있었다면(플러그인이 로드될 때 원본이었거나 Steam 종료 때 복원했다면) Steam이 시작된 지 15초 뒤에 설치합니다. 래퍼가 남은 채 Steam이 시작됐을 수 있는 경우(강제 전원 차단 등)에는 Steam이 파일을 복원하고 다시 시작하는 시간을 고려해 30초를 기다립니다. 이 시간 안에 패널에서 설정을 바꿔도 바로 설치하지 않고 설정만 저장합니다. 래퍼와 주입 라이브러리가 설치되어 오류와 안전 모드가 아닌 상태를 "준비됨"으로 봅니다.
9. **Steam 종료 시 복원:** `steamrt64/steam` 프로세스를 `pidfd`로 지켜보다가 Steam 최상위 클라이언트가 끝나면 즉시 원본을 복원합니다. 이미 실행 중인 Steam 클라이언트가 띄운 하위 프로세스(게임을 종료할 때 끝나는 프로세스 등)는 부모가 살아 있으므로 Steam 종료로 보지 않습니다. 이 경우에 복원하면 Steam이 계속 실행 중인데도 래퍼가 빠져, 다시 설치되는 15초 동안 플러그인이 준비되지 않고 그사이 시작한 스트리밍에는 적용되지 않기 때문입니다. 프로세스가 끝날 때마다 그 프로세스의 부모와 명령줄 앞부분을 로그에 남깁니다.
10. **스트리밍 감지:** 래퍼가 쓰는 `stream_event`를 읽어 스트림의 시작을 알고, 그 프로세스의 종료는 `pidfd`로 받습니다. 시작과 종료는 `status` 이벤트로 패널에 전달되어 알림 박스와 옵션 잠금에 쓰입니다. 래퍼가 설치되기 전에 시작한 스트림은 `inotify`로 `streaming_client` 파일을 여는 것을 감지하고 1초 뒤 실행 중인 클라이언트의 라이브러리 목록에 주입 라이브러리가 있는지 확인해 찾습니다. 없으면 `status`의 `stream`을 "적용 안 됨"(`missed`)으로 알리고, 그 프로세스의 종료도 `pidfd`로 받습니다.
11. **색 조정:** Contrast, Gamma, Saturation과 Content Brightness의 변경분(게인)으로 17×17×17 3D LUT(`.cube`)를 만들어 gamescope의 `GAMESCOPE_COLOR_LOOK_PQ` 속성에 `xprop`으로 지정합니다. 설정 조합마다 `look_pq_s###_c###_g###_p###.cube` 파일을 쓰고 나머지는 정리하며, 세 값이 모두 기본값이고 게인이 1이면 속성을 제거합니다. `xprop`이 필요하며(SteamOS에는 기본 포함) 없으면 색 조정과 스트리밍 중의 Content Brightness 변경을 적용하지 못하고 오류 박스를 띄웁니다. HDR 스트리밍 자체와 스트림이 시작될 때의 Content Brightness는 `xprop`을 쓰지 않습니다.
12. **분석 도구:** HDR 디버그 시각화는 gamescope의 `GAMESCOPE_DEBUG_HDR_HEATMAP`, `GAMESCOPE_RESHADE_EFFECT`(`lilium__hdr_analysis.fx`) 속성으로 켜고 끄며, 스트리밍이 시작될 때 적용해 끝나면 제거합니다. 스트림 정보는 클라이언트 로그(`/tmp/streaming_client.log`)와 Steam의 `console-linux.txt`, `host_gamut` 파일에서 읽습니다.
13. **반복 복원 방지:** Steam이 원본을 10분 안에 3번 복원하면 재설치를 멈추고 오류 박스를 띄웁니다. HDR Streaming을 바꾸거나 플러그인을 다시 로드하면 다시 시도합니다.
14. **안전 모드:** 플러그인 로드나 Steam 종료부터 래퍼를 설치하기 전까지(길어도 5분) 볼륨 + 키가 있는 입력 장치(`/dev/input/event*`)를 지켜봅니다. 3초 이상 눌리면 `safe_mode` 파일을 만들고 원본을 복원한 뒤 이벤트 감시를 멈춥니다. 다른 프로그램이 장치를 독점해도 알 수 있도록 감시하는 동안에는 1초마다 키 상태를 확인합니다. 해제하면 파일을 지우고 평소처럼 설치 대기를 시작합니다.
15. **토스트:** 플러그인이 띄우는 토스트는 세 가지입니다. 안전 모드와 준비 완료 토스트는 Steam 화면이 뜬 뒤에 띄웁니다(Steam의 서비스 준비 신호 `App.WaitForServicesInitialized`의 5초 뒤, 신호가 없으면 20초 뒤). 이 대기는 플러그인이 로드될 때 한 번만 시작합니다.
    - **안전 모드:** 안전 모드로 시작하면 한 번 띄웁니다.
    - **적용 안 됨:** 래퍼가 설치되기 전에 스트리밍을 시작한 것을 감지하는 즉시 띄웁니다. 화면 대기 없이 띄우며, 패널이 닫혀 있어도 띄웁니다. 안전 모드에서는 띄우지 않습니다.
    - **준비 완료:** Steam이 시작된 뒤 플러그인이 처음 준비되면 한 번 띄웁니다. Steam 창에 표시를 남기므로 플러그인을 다시 로드해도 반복되지 않고, Steam을 재시작하면 다시 띄웁니다. 스트리밍 중에는 띄우지 않고, 스트리밍이 끝난 뒤 2초가 지나면 띄웁니다. 준비 전에 시작한 스트리밍이 준비되기 전에 끝났다면 준비되는 즉시 띄웁니다. 띄우기 직전에 상태를 다시 조회해 스트리밍 중이거나 준비 상태가 아니면 띄우지 않고 다음 상태 변경 때 다시 판정합니다.
16. **게임별 프로필:** 게임마다 Content Brightness, Contrast, Gamma, Saturation을 따로 저장합니다. 다른 옵션은 항상 Global 값입니다.
    - **게임 구분:** 래퍼가 `stream_event`에 적어 보낸 `--appid`를 씁니다. 프로세스의 명령줄은 `exec` 직후에 읽으면 아직 없을 수 있기 때문입니다. 플러그인이 로드되기 전부터 실행 중인 스트림은 `/proc/<pid>/cmdline`에서 읽습니다. 게임을 알 수 없으면 프로필 메뉴를 표시하지 않습니다. 게임 이름은 Steam 라이브러리(`appStore`)에서 읽습니다.
    - **저장:** `settings.json`의 `games`에 appid별로 네 값을 둡니다. 스위치를 켜면 현재 Global 값을 복사해 만들고, 끄면 삭제합니다. 스위치는 스트리밍 중에만 표시되며 안전 모드에서는 동작하지 않습니다.
    - **적용:** 스트리밍이 시작될 때 그 게임의 프로필이 있으면 프로필의 값을 읽고 쓰며, 끝나면 Global 값을 다시 사용합니다. `paper_white` 파일에는 항상 Global 값을 씁니다. 주입 라이브러리는 이 값을 렌더러를 만들 때 읽으므로, 게임의 Content Brightness는 LUT의 게인(`게임 값 ÷ 스트림이 시작될 때의 Global 값`)으로 적용합니다.
    - **초기화:** 프로필을 사용 중이면 Reset All Settings는 그 게임의 프로필만 기본값으로 되돌립니다. 그 외에는 Global 설정만 되돌리고 게임 프로필은 남깁니다.
    - **슬라이더:** Steam의 슬라이더는 마지막으로 알린 값을 다시 알리지 않습니다. 스위치나 초기화처럼 슬라이더 조작이 아닌 방법으로 값이 바뀌면 입력이 무시되므로 슬라이더를 새로 만듭니다(`option-fields.tsx`).
17. **메뉴에서 스트리밍 얼리기:** 켜져 있으면 Steam 메뉴나 퀵 메뉴가 열려 있는 동안 스트리밍 중인 게임의 `streaming_client`(`--appid`가 일치하는 프로세스)를 `SIGSTOP`으로 멈추고, 닫히면 `SIGCONT`로 다시 실행합니다. 메뉴의 상태는 Steam UI의 `MenuStore.m_eOpenSideMenu`를 관찰하므로 Steam 업데이트로 동작하지 않게 될 수 있습니다. Input Extender도 같은 프로세스를 멈추므로 `/run/user/<uid>/`의 `stream-freeze`(이 플러그인, 내용은 PID)와 `hix-freeze`(Input Extender, 읽기만 함)를 `stream-freeze.lock`의 `flock`을 건 상태에서 다루며, 상대가 멈추고 있으면 `SIGCONT`를 보내지 않습니다.

## 옵션

| 옵션 | 기본값 | 범위 | 비고 |
|---|---|---|---|
| HDR Streaming | 켬 | 켬 / 끔 | 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| FSR Upscaling | 켬 | 켬 / 끔 | 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| Frame Generation | 끔 | 켬 / 끔 | LSFG-VK와 Lossless Scaling 필요, 조건이 맞지 않으면 끔, 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| Controller Overlay | 자동 | 자동 / Start / Back / Guide / Y / 사용 안 함 | Steam의 Remote Play 클라이언트 설정에 저장(플러그인 설정 파일에 저장하지 않음), 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| Content Brightness | 200 nits | 80 ~ 480 nits, 10 nits 단위 | 스트리밍 중 변경 가능 |
| Contrast | 100% | 0 ~ 200%, 5 단위 | 스트리밍 중 변경 가능 |
| Gamma | 1.00 | 0.50 ~ 2.00, 0.05 단위 | 스트리밍 중 변경 가능 |
| Saturation | 100% | 0 ~ 200%, 5 단위 | 스트리밍 중 변경 가능 |

Content Brightness, Contrast, Gamma, Saturation은 게임별 프로필에 따로 저장할 수 있습니다. Reset All Settings는 플러그인의 옵션을 기본값으로 되돌리며(게임별 프로필을 사용 중이면 그 프로필만), 스트리밍 중에는 변경할 수 없는 옵션(HDR Streaming, FSR Upscaling, Frame Generation)은 그대로 둡니다. Controller Overlay와 HDR 디버그 시각화는 초기화 대상이 아닙니다.

## 밝기 계산

Windows 호스트와 SteamOS 3.10.1에서 테스트한 내용입니다. 스트림의 밝기는 다음 순서로 정해집니다.

1. 호스트 게임이 HDR 콘텐츠의 휘도를 정합니다(게임 설정의 최대 밝기 등).
2. 호스트 Windows의 SDR 콘텐츠 밝기(슬라이더 값 s)가 스트림의 기준 흰색을 `80 + 4 × s` nits로 정합니다. 슬라이더 50이면 280 nits입니다.
3. 클라이언트는 이 기준 흰색을 Content Brightness로 다시 그립니다. 콘텐츠 휘도가 `Content Brightness ÷ 호스트 기준 흰색`배가 되며, 이 비를 PW 보정이라고 부릅니다. 호스트의 SDR 콘텐츠 밝기가 50이고 Content Brightness가 기본값 200 nits이면 PW 보정은 200 nits ÷ 280 nits ≈ 0.71입니다. 호스트의 SDR 콘텐츠 밝기를 낮추면 PW 보정이 커져 밝아지고, 높이면 어두워집니다.
4. gamescope가 밝기 슬라이더의 게인을 곱해 그립니다.

게임의 최대 밝기와 페이퍼 화이트는 호스트의 콘텐츠만 바꿀 뿐 PW 보정은 바꾸지 않습니다.

### 렌더링 제한값

렌더링 제한값은 실제 디스플레이에 몇 휘도로 표시되는지와는 상관없이, HDR 콘텐츠가 가질 수 있는 최대 휘도값의 제한입니다. 이 값을 넘는 콘텐츠 휘도는 모두 같은 흰색으로 그려져 클리핑이 생깁니다. 렌더링 제한값은 밝기 슬라이더의 게인에 반비례해 `약 1850 nits ÷ 게인`이며, 측정 오차는 약 ±5%입니다.

| 밝기 슬라이더 | 게인 | 렌더링 제한값 |
|---|---|---|
| 100 | 3.0 | 약 617 nits |
| 88 | 2.395 | 약 772 nits |
| 80 | 1.945 | 약 951 nits |
| 76 | 1.753 | 약 1055 nits |

호스트 콘텐츠 휘도에 PW 보정을 곱한 값이 렌더링 제한값을 넘으면 클리핑이 생깁니다. 호스트의 SDR 콘텐츠 밝기 50, Content Brightness 200 nits에서 호스트 게임의 최대 밝기가 800 nits이면 콘텐츠 값이 약 571 nits라 슬라이더 100에서 클리핑이 없고, 1000 nits이면 약 714 nits라 클리핑이 생깁니다.

## 파일 구조

```
plugin.json, package.json    플러그인 정보와 빌드 설정 (version의 기준은 package.json)
main.py                      백엔드 진입점 (모듈에 위임)
py_modules/streamhdr/        백엔드
  options.json               옵션 정의의 단일 출처
  options.py                 옵션 읽기와 값 검증
  controller.py              설정, 래퍼, gamescope를 묶어 상태와 옵션 변경을 처리
  wrapper.py                 래퍼 설치, 점검, 복원
  streaming_client.sh.tmpl   래퍼 스크립트 템플릿
  clientconfig.py            Steam의 Remote Play 클라이언트 설정(localconfig.vdf)에서 해상도 제한 읽기
  events.py                  inotify와 pidfd 이벤트 (파일 변경, 스트리밍과 Steam의 시작·종료)
  safemode.py                안전 모드 진입 키 감지
  look.py                    대비·감마·채도 LUT 생성
  gamescope.py               gamescope 환경 읽기, xprop 속성 설정과 제거
  paperwhite.py              Content Brightness 값 파일
  lsfg.py                    프레임 생성 가능 여부 판정과 LSFG-VK 전용 프로필
  streaminfo.py              분석 도구의 스트림 정보 읽기
  paths.py, settings.py, errors.py
src/                         프런트엔드 (React, Decky UI)
  index.tsx                  패널
  header.tsx                 메뉴 헤더
  collapsible.tsx            접고 펴는 그룹 (Color Adjustment, Analysis Tools)
  option-fields.tsx          옵션 항목 (스위치, 슬라이더)
  game-profile.tsx           게임별 프로필 표시와 스위치
  value-row.tsx              이름과 값을 한 줄로 표시하는 항목
  keep-all.tsx, word-breaks.ts  설명문의 단어 단위 줄바꿈
  overlay-hotkey.ts          Controller Overlay: Remote Play 설정 읽고 쓰기
  overlay-hotkey-field.tsx   Controller Overlay 드롭다운
  analysis-tools.tsx         분석 도구
  info-page.tsx              Plugin Info 페이지
  status.ts                  백엔드 상태와 이벤트
  view.ts                    상태에 따라 패널에 표시할 내용을 결정
  safe-toast.ts              안전 모드 토스트
  missed-toast.ts            적용 안 됨 토스트
  ready-toast.ts             준비 완료 토스트
  locales/                   문구 (en.ts가 기준, ko.ts, ja.ts, zh-CN.ts, zh-TW.ts)
backend/                     주입 라이브러리 소스(src/sdl_hdr_shim.c)와 빌드 설정
preview/                     브라우저 목업 (Steam UI를 흉내 낸 mock_steam.css 사용)
scripts/                     package.sh (릴리스 zip), install.sh (터미널 설치), install-dev.sh (기기 설치)
tests/                       백엔드 단위 테스트
docs/                        트러블슈팅, 개발 정보 문서
```

플러그인이 기기에 만드는 파일은 다음과 같습니다.

| 경로 | 내용 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | 래퍼 스크립트 (원본은 `streaming_client.real`) |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 주입 라이브러리 |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming 플래그 (있으면 켬) |
| `~/.local/share/decky-stream-hdr/safe_mode` | 안전 모드 플래그 (있으면 안전 모드) |
| `~/.local/share/decky-stream-hdr/lsfg` | 프레임 생성 플래그 (있으면 켬, LSFG-VK 버전과 확인한 파일 상태) |
| `~/.local/share/decky-stream-hdr/host_gamut` | 주입 라이브러리가 기록하는 호스트 영상의 색역 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness 값 |
| `~/.local/share/decky-stream-hdr/stream_event` | 래퍼가 기록하는 스트리밍 시작 이벤트 |
| `~/.local/share/decky-stream-hdr/upscale` | 해상도 조정 플래그 (있으면 래퍼가 클라이언트를 `:1`에서 실행) |
| `~/.local/share/decky-stream-hdr/stream_screen` | 현재 스트림을 `:1`에서 실행했음을 래퍼가 알리는 파일 |
| `~/.local/share/decky-stream-hdr/luts/` | 색 조정 LUT 파일 |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | 옵션 값과 게임별 프로필 |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK의 설정 파일 (플러그인은 `StreamHDR` 프로필만 추가) |

## 개발 명령어

프런트엔드는 다음 명령으로 설치하고 검사, 테스트, 빌드합니다.

```bash
yarn install
yarn typecheck    # 타입 검사
yarn test         # 백엔드 단위 테스트 (unittest)
yarn build        # 프런트엔드 빌드 (dist/)
yarn serve        # 브라우저 목업: http://localhost:5173/ (Language 선택 또는 ?lang=en, ko, ja, zh-CN, zh-TW)
```

목업은 Decky와 Steam UI의 모의 구현이라 간격과 글꼴이 근사치입니다. 최종 모양은 기기에서 확인해야 합니다.

주입 라이브러리는 Linux에서만 빌드할 수 있으므로 릴리스 zip은 Linux 기기에서 만듭니다.

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

릴리스할 때는 `release/`의 세 파일을 GitHub Releases에 올립니다. `decky-stream-hdr-<version>.zip`과 체크섬 파일 `decky-stream-hdr-<version>.zip.sha256`, 터미널 설치 스크립트 `install.sh`입니다. `install.sh`는 최신 릴리스의 zip을 다운로드해 체크섬을 확인한 뒤 Decky Loader의 로컬 API로 설치를 요청하므로, Decky의 개발자 모드가 필요하지 않습니다. 이미 설치되어 있으면 최신 버전으로 업데이트합니다.

개발 중에는 기기에서 저장소를 받아 한 번에 빌드하고 Decky에 설치할 수 있습니다. `sudo` 비밀번호를 묻습니다.

```bash
git pull
sh scripts/install-dev.sh
```

## 수동 복구

플러그인을 제거할 수 없거나 Steam 업데이트 표시가 반복되고 게임 모드가 부팅되지 않을 때는 SSH나 TTY로 접속해서 다음을 순서대로 실행하십시오.

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

두 번째 명령이 "없는 파일"이라고 하면 이미 원본으로 복원된 상태이니 건너뛰십시오.

## 다국어 지원

UI와 정보 페이지는 영어, 한국어, 일본어, 중국어 간체, 중국어 번체를 지원하며, README와 문서도 같은 5개 언어로 제공합니다. 문구는 `src/locales/`의 `en.ts`(기준 언어), `ko.ts`, `ja.ts`, `zh-CN.ts`, `zh-TW.ts`에 있습니다. 표시 언어는 Steam의 언어 설정을 따르며, 지원하지 않는 언어는 영어로 표시합니다. Steam에서 쓰는 용어는 해당 언어의 Steam 화면 표기를 따르고, OLED와 HDR처럼 영어로 통용되는 기술 용어는 영어로 씁니다. 일본어와 중국어 설명문은 `src/word-breaks.ts`가 단어 단위로 줄바꿈합니다. 한 용어가 둘로 나뉘어 줄바꿈되면 그 파일의 목록에 추가하십시오. 새 언어를 추가하려면 `src/locales/<언어>.ts`를 만들고 `src/locales/index.ts`에 등록하십시오. 정보 페이지의 문구는 [README](../README.ko.md)의 소개 문단과 "사용 방법"부터 "알려진 문제"까지와 같은 내용으로 유지합니다(설치 방법은 정보 페이지에 없습니다). [트러블슈팅](TROUBLESHOOTING.ko.md)은 정보 페이지에 넣지 않고 GitHub 문서를 안내합니다.
