# 개발 정보

[README](../README.ko.md) · [English](DEVELOPMENT.md) · [日本語](DEVELOPMENT.ja.md) · [简体中文](DEVELOPMENT.zh-CN.md) · [繁體中文](DEVELOPMENT.zh-TW.md)

## 개발 환경

이 프로젝트의 개발에는 Node.js, yarn(1.x), Python 3이 필요합니다. 주입 라이브러리를 빌드할 경우에는 Linux의 `make`와 `gcc`가 더 필요합니다.

## 테스트 환경

- 클라이언트 기기: Lenovo Legion Go 2 OLED
- 클라이언트 OS: SteamOS 3.10.1, CachyOS(2026년 12월 8일 기준: gamescope 3.17.0, 커널 7.3.7, mesa 26.3.1). 두 OS 모두 게임 모드에서 테스트
- 호스트: AMD Ryzen 9 9950X3D, NVIDIA RTX 5090, Windows 11 Pro 26H2, GeForce Game Ready Driver 621.47
- 외장 디스플레이: LG 45GX950A (USB-C), Samsung G80SD (HDMI 2.1)
- 네트워크: 2.5GbE 유선 연결, 5GHz Wi-Fi 연결, MLO를 끈 6GHz Wi-Fi 연결
- 이 밖의 기기와 OS 환경에서는 플러그인이 동작하지 않거나 불안정하게 동작할 수 있습니다.

## 설계 원칙

- **플러그인이 수정하는 시스템 파일은 `streaming_client` 하나뿐입니다.** 플러그인은 원본 `streaming_client`를 항상 같은 폴더에 `streaming_client.real`이라는 이름으로 보관합니다. 사용자가 플러그인을 제거하거나 Steam이 종료될 경우, 플러그인은 원본 파일을 원래 이름으로 복원합니다.
- **플러그인은 Steam의 파일 검사를 고려해 `streaming_client` 자리에 두는 쉘 스크립트(래퍼)의 설치 시점과, 원본 `streaming_client`의 복원 시점을 정합니다.** Steam은 시작할 때마다 `streaming_client`의 크기를 검사합니다. 파일의 크기가 Steam이 기록해 둔 원본의 크기와 다를 경우, Steam은 업데이트를 실행해 `streaming_client`를 원본으로 복원한 뒤 스스로 재시작합니다. 이때 플러그인이 곧바로 래퍼를 재설치할 경우, Steam이 같은 절차를 되풀이하는 순환(래퍼 복원 루프)이 생기고, 게임 모드가 부팅되지 않을 수 있습니다. 그래서 플러그인은 Steam이 종료될 때 원본 `streaming_client`를 먼저 복원하고, Steam이 시작된 뒤 일정 시간이 지나야 래퍼를 설치합니다.
- **백엔드는 폴링 대신 이벤트 기반으로 동작합니다.** 백엔드는 파일 변경을 `inotify`로, 프로세스 종료를 `pidfd`로 감지하며, 타이머를 이용한 폴링은 하지 않습니다. 다만 Steam이 실행 중이 아닐 때에는 백엔드가 지수 백오프(exponential backoff)로 Steam의 실행 여부를 재확인합니다.
- **플러그인의 모든 기능은 스트리밍 전용입니다.** 래퍼는 `streaming_client`의 실행에만 관여합니다. 플러그인은 스트리밍이 시작될 때 색 조정을 적용하고 스트리밍이 종료될 때 제거합니다. 따라서 플러그인의 기능은 로컬 게임에 영향을 주지 않습니다. 스트림이 남아 있는 채로 다른 게임이 앞에 오는 경우(Steam에서 "무시하고 실행"을 택한 경우)에도 백엔드가 색 조정을 해제합니다.
- **플러그인은 게임 모드에서만 동작합니다.** Steam이 gamescope 없이 실행되는 데스크톱 모드(빅 픽처 포함)에서는 플러그인이 래퍼를 설치하지 않으며, 래퍼가 남아 있을 경우 원본 `streaming_client`를 복원합니다. 이 모드에서 플러그인은 색 조정, LSFG-VK 설정 변경, 안전 모드 키 감지, 옵션 변경, 토스트 표시를 하지 않고, 패널에는 안내 문구만 표시합니다. 백엔드는 Steam 프로세스의 환경에 `GAMESCOPE_WAYLAND_DISPLAY`가 없을 경우 데스크톱 모드로 판정합니다.
- **플러그인은 옵션 정의를 한 곳에 둡니다.** 플러그인 옵션의 범위, 단계, 기본값, 스트리밍 중 고정 여부는 `py_modules/streamhdr/options.json`에만 적혀 있고, 프런트엔드, 백엔드, 브라우저 목업이 이 파일을 함께 읽습니다.

## 동작 방식

1. **래퍼 설치:** 플러그인은 원본 `streaming_client`를 `streaming_client.real`로 보관하고, `streaming_client`라는 이름의 쉘 스크립트(래퍼)를 그 자리에 둡니다. 게임 모드가 아닐 경우(`GAMESCOPE_WAYLAND_DISPLAY`가 없는 경우), 래퍼는 아무 처리 없이 원본을 `exec`합니다. 게임 모드에서 주입 라이브러리(`sdl_hdr_shim.so`)가 있을 경우 래퍼는 항상 이 라이브러리를 `LD_PRELOAD`에 지정합니다. HDR Streaming 플래그(`enabled`)가 없을 경우 래퍼는 `STREAMHDR_NO_HDR`을 설정해 주입 라이브러리가 HDR 동작을 하지 않게 합니다. 그다음 래퍼는 `stream_event` 파일에 `start <pid> <appid>`(`appid`는 `--appid` 인자가 있을 때만)를 기록하고 원본을 `exec`합니다. 플러그인은 옵션 설정과 상관없이 래퍼를 설치하며, 래퍼는 실행될 때마다 플래그 파일을 보고 HDR, 해상도 조정, 프레임 생성을 켤지 정합니다.
2. **HDR 요청:** 리눅스용 Steam은 X11 위의 SDL에 디스플레이의 HDR 여부를 묻는데, 항상 `false`를 반환받아 호스트에 SDR을 요청합니다. 그래서 주입 라이브러리(`backend/src/sdl_hdr_shim.c`)는 `SDL.display.HDR_enabled` 질의에 `true`를 반환해 Steam이 호스트에 HDR을 요청하게 만듭니다. 사용자가 스트리밍 중에 성능 오버레이 같은 스트림 설정을 변경할 경우, 스트리밍 클라이언트는 창의 `SDL.window.HDR_enabled`를 조회합니다. 주입 라이브러리는 이 질의에도 `true`를 반환해 렌더러가 SDR로 바뀌지 않게 합니다.
3. **Content Brightness:** X11의 SDL 렌더러는 SDR 흰색 기준을 80 nits로 잡기 때문에 스트림 화면이 어둡게 보입니다. 주입 라이브러리는 스트리밍 클라이언트가 렌더러를 만들기 직전에 창 속성 `SDL.window.SDR_white_level`을 `Content Brightness ÷ 80`으로 설정합니다. 이 속성의 값은 스트림의 첫 렌더러를 만들 때 정해지고, 이후에 만드는 렌더러도 같은 값을 씁니다. 따라서 사용자가 스트리밍 중에 Content Brightness를 변경할 경우, 백엔드는 렌더러를 건드리지 않고 색 조정 LUT에 게인(`현재 값 ÷ 스트림이 시작될 때의 값`)을 곱해 변경을 반영합니다. 렌더러의 색 게인(`SDL_SetRenderColorScale`)은 외장 모니터 등에서 화면에 반영되지 않기 때문에 쓰지 않습니다. 백엔드는 스트림이 시작될 때의 Content Brightness를 스트리밍 클라이언트의 PID와 함께 `stream_white` 파일에 저장합니다. 그래서 사용자가 스트리밍 중에 Decky를 재시작해도 백엔드는 같은 기준으로 게인을 계산합니다.
4. **해상도 조정(FSR Upscaling):** 스트리밍 클라이언트는 스트림을 디스플레이 크기로 직접 업스케일하거나 다운스케일해 렌더링하기 때문에, gamescope의 스케일러(FSR, 퀵 메뉴의 비율 모드와 스케일링 필터)가 스트림에 적용되지 않습니다. 사용자가 HDR Streaming과 FSR Upscaling을 켠 경우, 플러그인은 아래와 같은 방법으로 로컬 게임처럼 gamescope가 스트림 화면을 업스케일하거나 다운스케일하게 만듭니다.
    - **게임용 X 화면에서 실행:** 스트리밍 창은 원래 Steam UI와 같은 X 화면(`:0`)에 뜹니다. 플러그인이 이 화면의 크기를 변경할 경우 퀵 메뉴도 영향을 받아 잘립니다. 그래서 플러그인은 `upscale` 플래그 파일을 만듭니다. 래퍼는 이 플래그가 있을 경우 스트리밍 클라이언트를 게임이 실행되는 두 번째 X 화면(`:1`)에서 실행하고, `stream_screen` 파일을 써서 이 사실을 플러그인에 알립니다. Steam의 컨테이너 안에는 `:1`의 소켓 파일이 없으므로 래퍼는 추상 소켓 목록(`/proc/net/unix`)에서 `:1`이 있는지 확인합니다. `:1`이 없을 경우 래퍼는 스트리밍 클라이언트를 `:0`에서 실행하고, 플러그인은 해상도를 바꾸지 않습니다.
    - **해상도 지정:** Steam의 해상도 제한(`localconfig.vdf`의 `ClientConfig`, 필드 2와 3)이 디스플레이 해상도와 다를 경우, 백엔드는 스트림이 시작될 때 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 속성으로 `:1`의 해상도를 제한값으로 지정합니다. 스트리밍이 종료될 때 백엔드는 `:1`의 해상도를 종료 시점의 화면 크기로 복원합니다. 그래서 사용자가 스트리밍 중에 모니터를 연결하거나 분리해도 `:1`은 현재 화면에 맞는 해상도로 복원됩니다. 백엔드는 `GAMESCOPE_XWAYLAND_MODE_CONTROL` 속성의 마지막 값을 `1`로 지정합니다. 마지막 값이 `0`일 경우 gamescope가 해상도를 디스플레이 크기로 클램프해, 디스플레이보다 큰 해상도가 적용되지 않기 때문입니다.
    - **영상 크기 맞춤:** 해상도 제한은 영상 크기의 상한이므로, 호스트 화면의 비율이 제한값의 비율과 다를 경우 호스트는 제한값보다 작은 영상을 보냅니다(예: 제한값이 3840x2160일 때 16:10 호스트의 영상은 2560x1600). 백엔드가 `:1`의 해상도를 제한값으로 둘 경우, 스트리밍 클라이언트가 영상의 좌우에 여백을 만들고, gamescope가 그 화면을 16:10 디스플레이에 맞추면서 위아래에 여백을 더합니다. 그래서 백엔드는 스트리밍 중에만 스트리밍 클라이언트 로그를 `inotify`로 감시하고, 로그의 `Video size`가 바뀔 경우 `:1`의 해상도를 영상 크기로 지정합니다. 이 처리는 제한값이 디스플레이 해상도와 달라 백엔드가 `:1`의 해상도를 지정한 스트리밍에만 적용됩니다.
    - **비율 모드:** Steam의 해상도 제한이 디스플레이 해상도보다 작을 경우, gamescope가 퀵 메뉴에서 선택한 비율 모드에 따라 스트림 화면을 업스케일합니다. gamescope가 디스플레이보다 큰 16:9 스트림을 16:10 화면에 맞춰 다운스케일할 때는 자동, 가운데, 맞춤 모드 모두 위아래에 검은 띠가 있는 같은 화면을 만듭니다.
5. **Steam 화면이 덮는 동안의 입력 차단:** 사용자가 스트리밍 중에 Steam 메뉴나 퀵 메뉴를 여는 것은 Steam 화면을 조작하기 위해서입니다. 그런데 스트리밍 클라이언트가 게임용 X 화면(`:1`)에서 실행 중일 경우, 스트리밍 클라이언트는 `:0`에 Steam 메뉴가 열려 있어도 컨트롤러 입력을 호스트로 계속 전송합니다. 그 결과 사용자가 메뉴를 조작한 입력이 호스트의 게임이나 프로그램에도 전달되어, 사용자가 의도하지 않은 동작이 호스트에서 실행됩니다. 로컬 게임의 입력은 Steam이 가상 컨트롤러 단계에서 차단하지만, 스트리밍 클라이언트는 컨트롤러를 직접 읽기 때문에 Steam의 차단이 적용되지 않습니다. 그래서 플러그인은 Steam 화면이 스트림을 덮는 동안 스트리밍 클라이언트의 입력을 차단합니다.
    - **감지:** 프런트엔드(`overlay-input.ts`)는 Steam의 화면 상태(`CompositionStateStore.m_eLatestCompositionState`)를 담은 MobX 관찰 객체를 `observe_`로 구독하며, 이 값을 주기적으로 읽지 않습니다. Steam이 이 저장소를 늦게 만들거나 새로 만들 수 있으므로, 프런트엔드는 게임이 시작되거나 종료될 때와 포커스가 옮겨질 때 구독 대상을 다시 확인합니다. 이 값이 0(덮는 것 없음), 1(알림), 4(화면 키보드)가 아닐 경우, 프런트엔드는 Steam 화면이 스트림을 덮었다고 백엔드에 알립니다. 이때 `:1`에서 실행 중인 스트림이 있을 경우, 백엔드는 `input_block` 파일에 자신의 PID를 씁니다. 주입 라이브러리는 이 파일에 적힌 PID의 프로세스가 살아 있는 동안에만 입력을 차단합니다. 이 저장소는 Steam의 공개 인터페이스가 아니므로, 프런트엔드가 저장소를 찾지 못할 경우에는 입력이 차단되지 않습니다. Steam 메뉴의 셀렉트가 닫힐 때는 메뉴가 열려 있어도 이 값이 약 12ms 동안 0이 됩니다. 그 순간 차단을 풀면 누르고 있던 버튼이 호스트에 전달되므로, 프런트엔드는 덮지 않는 상태가 0.15초 넘게 이어질 때만 차단 해제를 알립니다. 차단을 거는 알림은 바로 보냅니다.
    - **내장 컨트롤러:** 스트리밍 클라이언트는 내장 컨트롤러의 상태 보고(Steam Deck 형식)를 `SDL_hid_read_timeout`으로 읽습니다. 주입 라이브러리는 이 보고에서 버튼, 터치패드, 회전 속도, 트리거, 스틱, 패드 압력의 값을 0으로 마스킹해 스트리밍 클라이언트에 전달합니다. 그래서 사용자가 Steam 메뉴를 열 때 누르고 있던 입력도 호스트에서 해제됩니다. 주입 라이브러리는 입력을 차단하는 동안 다른 형식의 보고를 스트리밍 클라이언트에 전달하지 않습니다.
    - **메뉴를 닫는 버튼:** 사용자가 B 버튼 같은 버튼으로 Steam 화면을 닫을 경우, 차단이 해제된 직후에도 그 버튼이 눌려 있어 호스트가 새 입력으로 받습니다. 그래서 주입 라이브러리는 차단하는 동안 새로 눌린 A, B, X, Y를 사용자가 손을 뗄 때까지 전달하지 않습니다. 차단이 시작되기 전부터 계속 누르고 있던 A, B, X, Y와 그 밖의 모든 입력은 차단이 해제되면 바로 전달합니다. Steam이 로컬 게임에서 A, B, X, Y만 거르는 것과 같은 동작입니다. 이 처리는 내장 컨트롤러의 상태 보고에 적용됩니다.
    - **Steam의 버튼 반복 해제:** 사용자가 방향키를 누른 채 화면을 터치해 Steam 화면을 닫을 경우, 스트리밍에서는 Steam 화면이 버튼을 뗐다는 신호를 받지 못해 방향 반복과 효과음이 계속됩니다. 그래서 프런트엔드는 Steam 화면이 닫힐 때 `FocusNavController`의 입력 장치마다 버튼 반복 타이머를 해제합니다.
    - **SDL 이벤트:** 스트리밍 클라이언트는 `SDL_PollEvent`와 `SDL_AddEventWatch`의 콜백으로 SDL 이벤트를 받으므로, 주입 라이브러리는 두 경로의 이벤트를 모두 필터링합니다. 외부 컨트롤러의 입력은 감시 콜백으로 들어옵니다. 입력을 차단하는 동안 주입 라이브러리는 누름과 이동 이벤트를 버리고, 스틱과 트리거 이벤트의 값을 0으로 바꾸며, 버튼과 키를 떼는 이벤트는 그대로 전달합니다. 다만 사용자가 외부 컨트롤러의 버튼을 누른 채 메뉴를 열 경우, 주입 라이브러리는 그 버튼을 떼는 이벤트를 대신 생성하지 않습니다.
6. **Controller Overlay:** Steam은 게임 모드에서 컨트롤러 오버레이 단축키 설정을 화면에 보여 주지 않고, 스트리밍 클라이언트를 `--controller-overlay-hotkey none`으로 실행합니다. Legion Go 2에서는 가상 키보드 때문에 오버레이 단축키의 기본값이 ESC로 잡혀, 사용자가 스트리밍 메뉴를 열 수 없었습니다. 플러그인은 `SteamClient.RemotePlay`로 Remote Play 클라이언트 설정(프로토콜 버퍼의 필드 16)을 읽고 써서, 사용자가 고른 단축키를 Steam에 저장합니다. 퀵 액세스 패널에는 `SteamClient.RemotePlay`가 없으므로, 플러그인은 패널을 연 메인 페이지(`window.opener`)에서 이 객체를 가져옵니다. 래퍼(v5)는 Steam이 `--settingsdata` 인자에 담아 넘기는 저장된 단축키로 `--controller-overlay-hotkey none` 인자를 바꿔 원본을 실행합니다. 저장된 단축키가 자동이거나 없을 경우 래퍼는 Steam이 준 인자를 바꾸지 않습니다. 스트리밍 클라이언트는 단축키를 시작할 때 한 번만 읽으므로, 사용자는 스트리밍 중에 단축키를 바꿀 수 없습니다. 플러그인은 사용자가 고른 단축키를 `settings.json`에도 저장합니다. 플러그인이 시작될 때 Steam의 값이 저장한 값과 다를 경우, 플러그인은 저장한 값을 Steam에 재적용합니다. 그 뒤에 Steam의 값이 변경될 경우, 플러그인은 바뀐 값을 저장합니다(`overlay-keep.ts`).
7. **프레임 생성:** 플러그인은 프레임 생성에 LSFG-VK 2(Decky LSFG-VK 0.15, DLL은 `lsfg-vk.dll`)와 LSFG-VK 1(0.12, `Lossless.dll`)을 지원하며, 설정 파일(`~/.config/lsfg-vk/conf.toml`)의 `version`으로 두 버전을 구분합니다. 두 버전 모두 Lossless Scaling의 `lsfg-vk` 브랜치가 있어야 동작합니다. 프레임 생성 가능 여부를 판정하고 프로필을 처리하는 코드는 `py_modules/streamhdr/lsfg.py`에 있습니다.
    - **전용 프로필:** LSFG-VK 2는 이 기기에 설치된 게임을 기준으로 프로필 목록을 만들기 때문에, 호스트에만 설치된 게임에는 프로필이 없습니다. 그래서 플러그인은 `StreamHDR` 프로필(`multiplier = 2`, `flow_scale = 0.8`)을 추가해 모든 스트리밍에 이 프로필을 씁니다. LSFG-VK는 `active_in`에 숫자 ID가 하나 있는 프로필을 목록에 보여 주므로, 플러그인은 이 기기의 게임과 겹치지 않는 non-Steam 범위의 ID(`4058817317`)를 `active_in`에 넣습니다. `StreamHDR` 프로필이 이미 있을 경우, 플러그인은 그 설정값을 덮어쓰지 않고, `active_in`이 없는 경우에만 채웁니다. 플러그인은 설정 파일의 나머지 부분을 수정하지 않습니다. 또한 사용자가 조정한 값이 남도록, 플러그인을 업데이트하거나 제거할 때도 이 프로필을 삭제하지 않습니다. LSFG-VK 1에서는 플러그인이 프로필을 만들지 않고, LSFG-VK가 선택해 둔 `current_profile`을 씁니다.
    - **가능 여부 판정:** LSFG-VK는 동작하지 않는 DLL을 로드할 경우 프로그램을 종료시키며, 스트리밍 클라이언트가 이렇게 종료될 경우 시스템 전체가 멈춥니다. 그래서 플러그인은 아래 표의 조건 중 어느 것에도 해당하지 않을 때만 프레임 생성을 켭니다. 조건에 하나라도 해당할 경우, 플러그인은 Frame Generation 스위치의 상태와 관계없이 프레임 생성을 끄고, 패널에 해당 조건의 안내 문구를 표시합니다.

        | 코드 | 조건 |
        |---|---|
        | `lsfg_missing` | LSFG-VK의 Vulkan 레이어 목록 파일이나 라이브러리가 없음 |
        | `config_missing` | 설정 파일이나 `version`이 없음 (LSFG-VK 1은 `current_profile`이 없는 경우 포함) |
        | `engine_mismatch` | LSFG-VK 설정 파일의 `version`과 설치된 LSFG-VK의 버전이 다름 |
        | `ls_missing` | Lossless Scaling이 없음 |
        | `ls_updating` | `appmanifest`의 `StateFlags`가 `4`(설치 완료)가 아님. `32`(파일 누락)가 더해진 값은 허용합니다. `lsfg-vk` 브랜치에는 실행 파일이 없어, 게임을 실행하려 하면 Steam이 이 표시를 남기기 때문입니다. |
        | `ls_branch` | `BetaKey`가 `lsfg-vk`가 아님 |
        | `dll_missing` | DLL 파일이 없음 (설정의 `dll` 경로, 경로 지정이 없는 경우 Lossless Scaling 폴더) |
        | `probe_failed` | LSFG-VK 1 전용. `vulkaninfo`로 확인했을 때 셰이더 추출에 실패함 |
        | `steam_restart` | 실행 중인 Steam의 실행 환경에 LSFG-VK의 레이어가 없음. Steam은 시작할 때 설치되어 있던 Vulkan 레이어만 제공하므로, 사용자가 그 뒤에 LSFG-VK를 설치한 경우에는 Steam을 재시작해야 스트리밍에 적용됨 |

        백엔드는 플러그인이 로드될 때, 사용자가 패널을 열거나 Frame Generation을 바꿀 때, 감시하는 파일이 바뀔 때, 스트리밍 클라이언트가 실행될 때 프레임 생성의 가능 여부를 재판정합니다. 백엔드는 스트리밍 중에는 판정하지 않습니다.
    - **플래그와 재확인:** 프레임 생성을 켤 수 있는 경우, 백엔드는 `lsfg` 플래그 파일을 씁니다. 첫 줄에는 LSFG-VK 버전(`v1` 또는 `v2`)을, 이어지는 줄에는 확인한 라이브러리와 DLL의 `경로|크기|수정 시각`을 적습니다. 래퍼는 스트리밍을 시작하기 직전에 이 정보를 실제 파일과 재대조하고, 하나라도 다를 경우 프레임 생성 없이 스트리밍 클라이언트를 시작합니다. 래퍼는 Steam의 런타임 환경 안에서 실행되므로, 그 환경의 레이어 목록(`/usr/lib/pressure-vessel/overrides/share/vulkan/implicit_layer.d`)도 확인합니다. 백엔드는 `steamrt64/steam` 프로세스의 `/proc/<pid>/root`를 통해 같은 목록을 읽습니다. 백엔드가 이 목록을 읽을 수 없는 경우에는 목록 조건을 이유로 프레임 생성을 끄지는 않습니다.
    - **적용:** 프레임 생성을 켜는 스트리밍에서 래퍼는 환경 변수를 지정합니다. LSFG-VK 2를 사용할 경우 `LSFGVK_PROFILE=StreamHDR`을, LSFG-VK 1을 사용할 경우 `LSFG_PROCESS=<current_profile>`을 지정하고, 두 경우 모두 `STREAMHDR_LSFG=1`을 설정합니다. 프레임 생성을 켜지 않는 스트리밍에는 래퍼가 `DISABLE_LSFGVK=1`을 지정합니다. LSFG-VK 2는 모든 Vulkan 프로그램에 적용되는 레이어이기 때문입니다.
    - **스트리밍 중 설정 변경:** LSFG-VK는 자신의 설정 파일이 바뀐 뒤 앱이 swapchain을 재생성해야 새 값을 읽는데, 스트리밍 클라이언트는 swapchain을 재생성하지 않습니다. 그래서 `STREAMHDR_LSFG`가 설정되어 있을 경우, 주입 라이브러리가 LSFG-VK 설정 파일(`LSFGVK_CONFIG`, `LSFG_CONFIG` 또는 기본 경로)의 변경을 감시하다가, VSync를 일시적으로 토글해 스트리밍 클라이언트의 swapchain 재생성을 유도합니다.
8. **색역 기록:** 주입 라이브러리는 스트리밍 클라이언트가 만드는 영상(YCbCr) 텍스처의 색역과 전달 함수를 `host_gamut` 파일에 기록합니다.
9. **설치 시점:** 플러그인은 Steam이 실행 중일 때만 래퍼를 설치합니다. `streaming_client`가 원본 상태였던 것이 확실한 경우(플러그인이 로드될 때 원본이었거나 Steam 종료 때 플러그인이 복원한 경우), 플러그인은 Steam이 시작되고 15초 뒤에 래퍼를 설치합니다. 강제 전원 차단처럼 래퍼가 남은 채 Steam이 시작됐을 수 있는 경우에는, 플러그인은 Steam이 `streaming_client`를 복원하고 재시작할 시간을 고려해 30초를 기다립니다. 사용자가 이 대기 시간 안에 패널에서 옵션을 바꿔도, 플러그인은 래퍼를 바로 설치하지 않고 설정만 저장합니다. 플러그인은 래퍼와 주입 라이브러리가 설치되어 있고 오류와 안전 모드가 없을 경우 "준비됨"으로 판정합니다.
10. **Steam 종료 시 복원:** 백엔드는 `steamrt64/steam` 프로세스를 `pidfd`로 감시하다가, Steam의 최상위 클라이언트가 종료될 때 즉시 원본 `streaming_client`를 복원합니다. 게임을 종료할 때 함께 종료되는 프로세스처럼, 실행 중인 Steam 클라이언트가 띄운 하위 프로세스는 부모가 살아 있으므로 백엔드는 그 종료를 Steam 종료로 보지 않습니다. 백엔드가 하위 프로세스의 종료를 보고 원본을 복원할 경우, Steam이 계속 실행 중인데도 래퍼가 사라지기 때문입니다. 이 경우 플러그인은 래퍼를 재설치하기까지 15초 동안 준비되지 않고, 그사이에 시작한 스트리밍에는 플러그인의 기능이 적용되지 않습니다. 백엔드는 감시하던 프로세스가 종료될 때마다 그 프로세스의 부모와 명령줄 앞부분을 로그에 기록합니다. 백엔드는 Steam이 종료될 때마다 래퍼 설치 확인도 예약합니다. 데스크톱 모드처럼 원본 `streaming_client`가 이미 제자리에 있는 상태에서 Steam이 종료될 경우에는 파일이 바뀌지 않으므로, 예약하지 않으면 다음에 실행되는 게임 모드의 Steam에 래퍼가 설치되지 않기 때문입니다.
11. **스트리밍 감지:** 백엔드는 래퍼가 `stream_event` 파일에 쓴 내용을 읽어 스트림의 시작을 알고, 스트리밍 클라이언트 프로세스의 종료는 `pidfd`로 감지합니다. 백엔드는 스트림의 시작과 종료를 `status` 이벤트로 패널에 전달하고, 패널은 이 정보로 알림 박스를 표시하고 옵션을 잠급니다. 래퍼가 설치되기 전에 시작한 스트림을 찾기 위해, 백엔드는 `inotify`로 `streaming_client` 파일이 열리는 것을 감지합니다. 파일이 열릴 경우, 백엔드는 1초 뒤에, 실행 중인 스트리밍 클라이언트의 라이브러리 목록에 주입 라이브러리가 있는지 확인합니다. 주입 라이브러리가 없을 경우, 백엔드는 `status`의 `stream`을 "적용 안 됨"(`missed`)으로 알리고, 그 프로세스의 종료도 `pidfd`로 감지합니다. 백엔드는 데스크톱 모드에서 실행된 스트리밍 클라이언트를 감지 대상에서 제외합니다.
12. **색 조정:** 백엔드는 Contrast, Gamma, Saturation 값과 Content Brightness의 변경분(게인)으로 17×17×17 3D LUT(`.cube`)를 만들고, `xprop`으로 gamescope의 `GAMESCOPE_COLOR_LOOK_PQ` 속성에 이 LUT를 지정합니다. 백엔드는 설정 조합마다 `look_pq_v5_s###_c###_g###_p###_b###_m#####.cube` 파일을 쓰고, 쓰지 않는 파일은 삭제합니다. Contrast, Gamma, Saturation의 범위는 0~100이며, 50은 아무것도 바꾸지 않는 값입니다. Gamma는 검정과 디스플레이 최대 휘도 사이의 PQ 신호 중간점을 그 구간의 25%에서 75% 사이에서 올리거나(50 초과) 내리고, 거듭제곱 곡선이 이 중간점을 지나도록 만듭니다. Contrast는 Content Brightness의 13%인 중간 밝기를 중심으로 하는 PQ 신호의 S 곡선이며, 눈금 한 칸마다 화면이 같은 양만큼 변하도록 기울기를 정했습니다. 두 곡선은 휘도에만 적용되며, 검정과 디스플레이 최대 휘도의 위치를 바꾸지 않습니다. 백엔드는 디스플레이 최대 휘도를 EDID에서 읽고, 디스플레이가 알려 주지 않을 경우 1000 nits를 사용합니다. Contrast, Gamma, Saturation이 모두 기본값이고 게인이 1일 경우, 백엔드는 이 속성을 제거합니다. 색 조정에는 `xprop`이 필요합니다(SteamOS에는 기본으로 포함). `xprop`이 없을 경우, 플러그인은 색 조정과 스트리밍 중의 Content Brightness 변경을 적용하지 못하고 오류 박스를 표시합니다. 다만 HDR 스트리밍 자체와 스트림이 시작될 때의 Content Brightness 적용에는 `xprop`이 필요하지 않습니다. 백엔드는 스트리밍 중에 `xprop -spy`로 gamescope의 `GAMESCOPE_FOCUSED_APP_GFX`, `GAMESCOPE_FOCUSABLE_WINDOWS` 속성과 `CAPTUREHDR_HDR_VIEW` 속성을 읽습니다. 앞에 있는 게임이 스트리밍 창의 게임(PID가 스트리밍 클라이언트의 PID인 창의 게임)과 다르거나, CaptureHDR 플러그인의 HDR 스크린샷 뷰어가 떠 있을 경우(`CAPTUREHDR_HDR_VIEW = 1`), 백엔드는 색 조정 LUT를 해제하고, 두 조건이 모두 없어지면 다시 적용합니다. Steam 화면이 앞에 있거나 스트리밍 창을 찾지 못할 경우, 백엔드는 색 조정을 유지합니다. 시각화를 표시하는 동안에는 LUT 대신 리쉐이드 효과(`adjust.fxh`)가 같은 계산으로 색을 조정하므로, 시각화는 조정 후의 화면을 보여 줍니다. 백엔드는 조정값을 `gamescope_reshade` 프로토콜로 전달해 효과를 재컴파일하지 않고 반영합니다. LUT와 효과를 동시에 적용하지는 않습니다.
13. **분석 도구:** 플러그인은 `shaders/`에 포함한 리쉐이드 효과를 gamescope의 `GAMESCOPE_RESHADE_EFFECT`, `GAMESCOPE_RESHADE_TECHNIQUE_IDX` 속성으로 실행해 HDR 디버그 시각화를 켜고 끕니다. 파형 및 색상 영역은 `lilium__hdr_analysis.fx`를, 히트맵 3종은 `heatmaps.fx`를 사용합니다. 백엔드는 시각화를 켤 때 셰이더를 `~/.local/share/gamescope/reshade/` 아래의 `Shaders/streamhdr`, `Textures/streamhdr`에 복사하며, 사용자가 플러그인을 제거할 때 삭제합니다. gamescope는 uniform 변수가 없는 효과를 적용하면 비정상 종료하므로, 모든 효과에는 uniform 변수가 하나 이상 있어야 합니다. 백엔드는 시각화를 표시하는 동안 gamescope의 선행 업스케일(`upscale_preemptive`)을 끕니다. 또한 앞에 있는 게임이 스트리밍 창의 게임과 다르거나 CaptureHDR 뷰어가 떠 있는 동안에는 시각화를 해제합니다. 백엔드는 플러그인이 시작될 때와 스트리밍이 시작될 때 선행 업스케일을 다시 켭니다. 시각화는 스트리밍이 끝나면 꺼지고, 다음 스트리밍은 시각화가 꺼진 상태로 시작합니다. 파형 및 색상 영역 화면은 수치 상자, 색역 다이어그램, 파형을 그리며(`analysis_layout.fxh`), 수치 상자의 글자는 `scripts/make-analysis-font.py`로 미리 그린 텍스처를 씁니다. 백엔드는 스트리밍 클라이언트 로그(`/tmp/streaming_client.log`), Steam의 `console-linux.txt`, `host_gamut` 파일에서 스트림 정보를 읽습니다.
14. **반복 복원 방지:** Steam이 10분 안에 `streaming_client`를 원본으로 3번 복원할 경우, 플러그인은 래퍼 재설치를 멈추고 오류 박스를 표시합니다. 사용자가 HDR Streaming을 변경하거나 플러그인을 리로드할 경우, 플러그인은 래퍼 설치를 재시도합니다.
15. **안전 모드:** 백엔드는 플러그인이 로드되거나 Steam이 종료된 때부터 래퍼를 설치하기 전까지(길어도 5분), 볼륨 + 키가 있는 입력 장치(`/dev/input/event*`)를 감시합니다. 사용자가 볼륨 + 키를 3초 이상 누를 경우, 백엔드는 `safe_mode` 파일을 만들고, 원본 `streaming_client`를 복원한 뒤, 이벤트 감시를 멈춥니다. 다른 프로그램이 입력 장치를 grab해도 키 입력을 알 수 있도록, 백엔드는 입력 장치를 감시하는 동안 1초 간격으로 키 상태를 폴링합니다. 사용자가 안전 모드를 해제할 경우, 백엔드는 `safe_mode` 파일을 지우고 평소처럼 래퍼 설치 대기를 시작합니다.
16. **토스트:** 플러그인은 세 가지 토스트를 표시합니다. 플러그인은 안전 모드 토스트와 준비 완료 토스트를 Steam 화면이 표시된 뒤에 표시합니다(Steam의 서비스 준비 신호 `App.WaitForServicesInitialized`를 받고 5초 뒤, 신호가 없는 경우에는 20초 뒤). 플러그인은 이 대기를 로드될 때 한 번만 시작합니다.
    - **안전 모드:** 플러그인이 안전 모드로 시작할 경우, 안전 모드 토스트를 한 번 표시합니다.
    - **적용 안 됨:** 사용자가 래퍼 설치 전에 스트리밍을 시작할 경우, 플러그인은 이를 감지하는 즉시 '적용 안 됨' 토스트를 표시합니다. 플러그인은 이 토스트를 Steam 화면을 기다리지 않고 표시하며, 패널이 닫혀 있어도 표시합니다. 플러그인은 안전 모드에서는 '적용 안 됨' 토스트를 표시하지 않습니다.
    - **준비 완료:** 플러그인은 Steam이 시작된 뒤 처음 준비될 때 준비 완료 토스트를 한 번 표시합니다. 플러그인은 토스트를 표시했다는 마커를 Steam 창에 남기므로, 사용자가 플러그인을 리로드해도 토스트를 반복해 표시하지 않습니다. 사용자가 Steam을 재시작할 경우, 플러그인은 토스트를 재표시합니다. 플러그인은 스트리밍 중에는 토스트를 표시하지 않고, 스트리밍이 종료되고 2초 뒤에 표시합니다. 플러그인이 준비되기 전에 시작한 스트리밍이 준비 전에 종료된 경우, 플러그인은 준비되는 즉시 토스트를 표시합니다. 플러그인은 표시하기 직전에 상태를 재조회해, 스트리밍 중이거나 플러그인이 준비 상태가 아닐 경우 토스트를 표시하지 않고, 다음 상태 변경 때 재판정합니다.
17. **게임별 프로필:** 플러그인은 Content Brightness, Contrast, Gamma, Saturation 값을 게임마다 따로 저장합니다. 다른 옵션은 모든 게임이 Global 값을 함께 씁니다.
    - **게임 구분:** 백엔드는 래퍼가 `stream_event`에 적어 보낸 `--appid`로 게임을 구분합니다. 스트리밍 클라이언트 프로세스의 명령줄은 `exec` 직후에 읽으면 아직 비어 있을 수 있기 때문입니다. 플러그인이 로드되기 전부터 실행 중인 스트림은 백엔드가 `/proc/<pid>/cmdline`에서 `--appid`를 읽습니다. 백엔드가 실행 중인 게임을 식별하지 못할 경우, 패널은 프로필 메뉴를 표시하지 않습니다. 프런트엔드는 게임 이름을 Steam 라이브러리(`appStore`)에서 읽습니다.
    - **저장:** 플러그인은 `settings.json`의 `games` 항목에 appid별로 Content Brightness, Contrast, Gamma, Saturation 값을 저장합니다. 색상 값 세 가지의 키는 `contrast_level`, `gamma_level`, `saturation_level`입니다. 플러그인은 1.3.10 이하에서 저장한 `contrast`, `gamma`, `saturation` 값을 읽을 때 0~100 눈금으로 환산합니다. 사용자가 프로필 스위치를 켤 경우, 플러그인은 현재 Global 값을 복사해 그 게임의 프로필을 만들고, 스위치를 끌 경우 프로필을 삭제합니다. 패널은 이 스위치를 스트리밍 중에만 표시하며, 안전 모드에서는 스위치가 동작하지 않습니다.
    - **적용:** 스트리밍하는 게임에 프로필이 있을 경우, 플러그인은 스트리밍 동안 프로필의 값을 읽고 쓰며, 스트리밍이 종료된 뒤에는 Global 값을 씁니다. 백엔드는 `paper_white` 파일에는 항상 Global 값을 씁니다. 주입 라이브러리는 이 파일의 값을 렌더러를 만들 때 읽으므로, 백엔드는 게임의 Content Brightness를 LUT의 게인(`게임 값 ÷ 스트림이 시작될 때의 Global 값`)으로 적용합니다.
    - **초기화:** 게임별 프로필을 사용 중일 때 사용자가 Reset All Settings를 누를 경우, 플러그인은 그 게임의 프로필만 기본값으로 초기화합니다. 그 밖의 경우에는 플러그인이 Global 설정만 기본값으로 초기화하고 게임 프로필은 남깁니다.
    - **슬라이더:** Steam의 슬라이더는 마지막으로 통지한 값을 재통지하지 않습니다. 그래서 프로필 스위치나 초기화처럼 슬라이더 조작이 아닌 방법으로 값이 변경될 경우, 그 뒤의 슬라이더 입력이 무시될 수 있습니다. 패널은 이 경우에 슬라이더를 재생성합니다(`option-fields.tsx`).

## 옵션

| 옵션 | 기본값 | 범위 | 비고 |
|---|---|---|---|
| HDR Streaming | 켬 | 켬 / 끔 | 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| FSR Upscaling | 켬 | 켬 / 끔 | 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| Frame Generation | 끔 | 켬 / 끔 | LSFG-VK와 Lossless Scaling 필요, 조건이 맞지 않는 경우 끔, 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| Controller Overlay | 자동 | 자동 / Start / Back / Guide / Y / 사용 안 함 | Steam의 Remote Play 클라이언트 설정과 플러그인 설정 파일에 저장, 스트리밍 중 변경 불가, 다음 접속부터 적용 |
| Content Brightness | 200 nits | 80 ~ 480 nits, 10 nits 단위 | 스트리밍 중 변경 가능 |
| Contrast | 50 | 0 ~ 100, 1 단위 | 스트리밍 중 변경 가능 |
| Gamma | 50 | 0 ~ 100, 1 단위 | 스트리밍 중 변경 가능 |
| Saturation | 50 | 0 ~ 100, 1 단위 | 스트리밍 중 변경 가능 |

사용자는 Content Brightness, Contrast, Gamma, Saturation을 게임별 프로필에 따로 저장할 수 있습니다. 사용자가 Reset All Settings를 누를 경우, 플러그인은 옵션을 기본값으로 초기화합니다(게임별 프로필을 사용 중인 경우에는 그 프로필만). 다만 플러그인은 스트리밍 중에 변경할 수 없는 옵션(HDR Streaming, FSR Upscaling, Frame Generation)의 값은 스트리밍 중 초기화에서 바꾸지 않습니다. Controller Overlay와 HDR 디버그 시각화는 Reset All Settings의 대상이 아닙니다. 사용자가 플러그인을 제거해도 설정 파일(`settings.json`)과 `StreamHDR` 프로필은 남습니다.

## 밝기 계산

아래 내용은 Windows 호스트와 SteamOS 3.10.1에서 테스트한 결과입니다. 스트림의 밝기는 다음 순서로 정해집니다.

1. 호스트 게임이 HDR 콘텐츠의 휘도를 정합니다(게임 설정의 최대 밝기 등).
2. 호스트 Windows의 SDR 콘텐츠 밝기(슬라이더 값 s)가 스트림의 기준 흰색을 `80 + 4 × s` nits로 정합니다. 슬라이더가 50일 경우 280 nits입니다.
3. 스트리밍 클라이언트는 호스트의 기준 흰색을 Content Brightness의 밝기로 재렌더링합니다. 그 결과 콘텐츠의 휘도는 `Content Brightness ÷ 호스트 기준 흰색`배가 되며, 이 문서에서는 이 비율을 PW 보정이라고 부릅니다. 호스트의 SDR 콘텐츠 밝기가 50이고 Content Brightness가 기본값 200 nits일 경우, PW 보정은 200 nits ÷ 280 nits ≈ 0.71입니다. 사용자가 호스트의 SDR 콘텐츠 밝기를 낮출 경우 PW 보정이 커져 스트림 화면이 밝아지고, 사용자가 그 밝기를 높일 경우 스트림 화면이 어두워집니다.
4. gamescope는 밝기 슬라이더의 게인을 곱해 화면을 그립니다.

호스트 게임의 최대 밝기와 페이퍼 화이트 설정은 호스트의 콘텐츠만 바꾸며, PW 보정은 바꾸지 않습니다.

### 렌더링 제한값

렌더링 제한값은 HDR 콘텐츠가 가질 수 있는 최대 휘도의 한계입니다. 디스플레이가 실제로 몇 nits를 표시하는지와는 상관없습니다. 이 값을 넘는 콘텐츠 휘도는 모두 같은 흰색으로 그려져 클리핑이 생깁니다. 렌더링 제한값은 밝기 슬라이더의 게인에 반비례하며 `약 1850 nits ÷ 게인`이고, 이 계산식의 측정 오차는 약 ±5%입니다.

| 밝기 슬라이더 | 게인 | 렌더링 제한값 |
|---|---|---|
| 100 | 3.0 | 약 617 nits |
| 88 | 2.395 | 약 772 nits |
| 80 | 1.945 | 약 951 nits |
| 76 | 1.753 | 약 1055 nits |

호스트 콘텐츠의 휘도에 PW 보정을 곱한 값이 렌더링 제한값을 넘을 경우 클리핑이 생깁니다. 예를 들어 호스트의 SDR 콘텐츠 밝기가 50, Content Brightness가 200 nits일 때, 호스트 게임의 최대 밝기가 800 nits일 경우 콘텐츠 값이 약 571 nits이므로 밝기 슬라이더 100에서 클리핑이 없습니다. 최대 밝기가 1000 nits일 경우 콘텐츠 값이 약 714 nits이므로 클리핑이 생깁니다.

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
  gamescope.py               gamescope 환경 읽기, xprop 속성 설정·제거·감시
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
  overlay-keep.ts            Controller Overlay 저장값 복원과 추적
  overlay-input.ts           Steam 화면이 스트림을 덮는지 백엔드에 알림
  analysis-tools.tsx         분석 도구
  info-page.tsx              Plugin Info 페이지
  status.ts                  백엔드 상태와 이벤트
  view.ts                    상태에 따라 패널에 표시할 내용을 결정
  safe-toast.ts              안전 모드 토스트
  missed-toast.ts            적용 안 됨 토스트
  ready-toast.ts             준비 완료 토스트
  locales/                   문구 (en.ts가 기준, ko.ts, ja.ts, zh-CN.ts, zh-TW.ts)
shaders/                     분석 도구의 리쉐이드 효과와 텍스처
backend/                     주입 라이브러리 소스(src/sdl_hdr_shim.c)와 빌드 설정
preview/                     브라우저 목업 (Steam UI를 흉내 낸 mock_steam.css 사용)
scripts/                     package.sh (릴리스 zip), install.sh (터미널 설치), install-dev.sh (기기 설치)
tests/                       백엔드 단위 테스트
docs/                        트러블슈팅, 개발 정보 문서
```

플러그인은 기기에 다음 파일들을 만들거나 수정합니다.

| 경로 | 내용 |
|---|---|
| `~/.local/share/Steam/steamrt64/streaming_client` | 래퍼 스크립트 (원본은 `streaming_client.real`) |
| `~/.local/share/decky-stream-hdr/sdl_hdr_shim.so` | 주입 라이브러리 |
| `~/.local/share/decky-stream-hdr/enabled` | HDR Streaming 플래그 (파일이 있을 경우 켬) |
| `~/.local/share/decky-stream-hdr/safe_mode` | 안전 모드 플래그 (파일이 있을 경우 안전 모드) |
| `~/.local/share/decky-stream-hdr/lsfg` | 프레임 생성 플래그 (파일이 있을 경우 켬, LSFG-VK 버전과 확인한 파일 상태) |
| `~/.local/share/decky-stream-hdr/host_gamut` | 주입 라이브러리가 기록하는 호스트 영상의 색역 |
| `~/.local/share/decky-stream-hdr/paper_white` | Content Brightness 값 |
| `~/.local/share/decky-stream-hdr/stream_event` | 래퍼가 기록하는 스트리밍 시작 이벤트 |
| `~/.local/share/decky-stream-hdr/upscale` | 해상도 조정 플래그 (파일이 있을 경우 래퍼가 스트리밍 클라이언트를 `:1`에서 실행) |
| `~/.local/share/decky-stream-hdr/stream_screen` | 현재 스트림을 `:1`에서 실행했음을 래퍼가 알리는 파일 |
| `~/.local/share/decky-stream-hdr/stream_white` | 현재 스트림이 시작될 때의 Content Brightness |
| `~/.local/share/decky-stream-hdr/input_block` | 스트림의 입력을 차단하는 동안의 백엔드 PID |
| `~/.local/share/decky-stream-hdr/luts/` | 색 조정 LUT 파일 |
| `~/.local/share/gamescope/reshade/{Shaders,Textures}/streamhdr/` | 분석 도구의 리쉐이드 효과와 텍스처 |
| `~/homebrew/settings/decky-stream-hdr/settings.json` | 옵션 값, 게임별 프로필, Controller Overlay 값 |
| `~/.config/lsfg-vk/conf.toml` | LSFG-VK의 설정 파일 (플러그인은 `StreamHDR` 프로필만 추가) |

## 개발 명령어

개발자는 다음 명령으로 프런트엔드 의존성을 설치하고, 타입 검사, 백엔드 단위 테스트, 프런트엔드 빌드를 실행합니다.

```bash
yarn install
yarn typecheck    # 타입 검사
yarn test         # 백엔드 단위 테스트 (unittest)
yarn build        # 프런트엔드 빌드 (dist/)
yarn serve        # 브라우저 목업: http://localhost:5173/ (Language 선택 또는 ?lang=en, ko, ja, zh-CN, zh-TW)
```

브라우저 목업은 Decky와 Steam UI를 흉내 낸 것이라 간격과 글꼴이 실제와 다를 수 있습니다. 개발자는 화면의 최종 모양을 기기에서 확인해야 합니다.

주입 라이브러리는 Linux에서만 빌드할 수 있으므로, 개발자는 릴리스 zip을 Linux 기기에서 만듭니다.

```bash
make -C backend           # backend/out/sdl_hdr_shim.so
sh scripts/package.sh     # release/decky-stream-hdr-<version>.zip
```

개발자는 릴리스할 때 `release/`에 있는 세 파일을 GitHub Releases에 올립니다. 세 파일은 `decky-stream-hdr-<version>.zip`, 그 체크섬 파일 `decky-stream-hdr-<version>.zip.sha256`, 터미널 설치 스크립트 `install.sh`입니다. `install.sh`는 최신 릴리스의 zip을 다운로드해 체크섬을 확인한 뒤 Decky Loader의 로컬 API로 플러그인 설치를 요청하므로, 사용자가 Decky의 개발자 모드를 켤 필요가 없습니다. 플러그인이 이미 설치되어 있을 경우, `install.sh`는 플러그인을 최신 버전으로 업데이트합니다.

개발자는 새 버전을 먼저 프리 릴리스로 게시해 사용해 본 뒤 정식 릴리스로 승격합니다.

1. 개발자는 `gh release create v<version> --prerelease`로 세 파일을 게시합니다. 프리 릴리스는 최신 릴리스로 지정되지 않으므로, README의 설치 명령은 계속 직전 정식 릴리스를 설치합니다.
2. 프리 릴리스를 시험하는 기기에서는 설치할 버전을 지정합니다.

    ```bash
    curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/download/v<version>/install.sh | STREAMHDR_VERSION=<version> sh
    ```

3. 시험에서 오류를 발견할 경우, 개발자는 프리 릴리스와 태그를 삭제하고(`gh release delete v<version> --cleanup-tag`), 오류를 수정한 뒤 새 버전 번호로 다시 게시합니다. 개발자는 게시한 파일을 교체하지 않습니다.
4. 문제가 없을 경우, 개발자는 다시 빌드하지 않고 프리 릴리스를 승격합니다(`gh release edit v<version> --prerelease=false --latest`).

개발 중에는 개발자가 기기에서 저장소를 받아, 아래 명령으로 플러그인을 빌드하고 Decky에 설치할 수 있습니다. 설치 스크립트는 실행 중에 `sudo` 비밀번호를 묻습니다.

```bash
git pull
sh scripts/install-dev.sh
```

## 수동 복구

사용자가 플러그인을 제거할 수 없거나, Steam 업데이트 표시가 반복되며 게임 모드가 부팅되지 않을 때는, SSH나 TTY로 기기에 접속해 다음 명령을 순서대로 실행하십시오.

```bash
sudo systemctl stop plugin_loader
mv -f ~/.local/share/Steam/steamrt64/streaming_client.real ~/.local/share/Steam/steamrt64/streaming_client
sudo rm -rf ~/homebrew/plugins/decky-stream-hdr ~/.local/share/decky-stream-hdr
sudo reboot
```

위의 두 번째 명령(`mv`)이 "없는 파일"이라는 오류를 낼 경우, `streaming_client`가 이미 원본으로 복원된 것이므로, 이 명령은 건너뛰십시오.

## 다국어 지원

플러그인의 UI와 정보 페이지는 영어, 한국어, 일본어, 중국어 간체, 중국어 번체를 지원하며, README와 문서도 같은 5개 언어로 제공합니다. UI와 정보 페이지의 문구는 `src/locales/`의 `en.ts`(기준 언어), `ko.ts`, `ja.ts`, `zh-CN.ts`, `zh-TW.ts`에 있습니다. 플러그인은 Steam의 언어 설정에 따라 표시 언어를 정하고, 지원하지 않는 언어일 경우 영어로 표시합니다. 문구를 번역할 때는 Steam에서 쓰는 용어를 해당 언어의 Steam 화면 표기에 맞추고, OLED와 HDR처럼 영어로 통용되는 기술 용어는 영어로 쓰십시오. UI와 정보 페이지의 일본어·중국어 설명문은 `src/word-breaks.ts`가 단어 단위로 줄바꿈합니다. 한 용어가 둘로 나뉘어 줄바꿈될 경우, 그 용어를 `src/word-breaks.ts`의 목록에 추가하십시오. 새 언어를 추가할 때에는 `src/locales/<언어>.ts`를 만들고 `src/locales/index.ts`에 등록하십시오. 정보 페이지의 문구는 [README](../README.ko.md)의 소개 문단, 그리고 "사용 방법"부터 "알려진 문제"까지의 내용과 같게 유지해야 합니다(정보 페이지에는 설치 방법이 없습니다). 정보 페이지에는 [트러블슈팅](TROUBLESHOOTING.ko.md) 내용을 넣지 않고, GitHub 문서를 안내합니다.
