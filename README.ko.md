# StreamHDR

[English](README.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

![Steam Remote Play 화면에서 연 StreamHDR 패널](docs/images/screenshot.png)

### 플러그인 소개

StreamHDR은 SteamOS의 Remote Play에 네이티브 HDR 스트리밍을 지원하는 Decky 플러그인입니다. Remote Play에서 동작하는 HDR 스트리밍, FSR 업스케일링, 프레임 생성, 색상 조정, HDR 분석 도구 기능을 제공합니다.

### 핵심 기능

StreamHDR은 스트리밍 클라이언트(`streaming_client`)의 동작을 수정하여 Remote Play에 다음 기능을 더합니다.

- **네이티브 HDR 스트리밍:** 호스트에 BT.2020 HDR 영상을 요청합니다. Valve의 HDR 호환성 정보와 상관없이 동작합니다.
- **FSR 업스케일링:** SteamOS의 내장 FSR을 스트리밍에 적용합니다. 외장 모니터나 TV를 통해 출력할 때 낮은 대역폭으로도 4K HDR 화면을 얻을 수 있습니다.
- **밝기 보정:** HDR 화면이 올바른 밝기로 렌더링되도록 기준 밝기를 맞춥니다. 사용자의 선호에 따라 실시간으로 조정할 수 있습니다.
- **색상 조정:** 플러그인에 설정된 대비, 감마, 채도를 스트리밍에 적용합니다. 사용자의 선호에 따라 실시간으로 조정할 수 있습니다.
- **프레임 생성:** LSFG-VK의 StreamHDR 전용 프로필을 스트리밍에 적용합니다. 배수 등의 설정은 실시간으로 조정할 수 있습니다.
- **HDR 분석 도구:** HDR 시각화와 스트림 정보를 확인할 수 있습니다.

## 설치 방법

스트리밍을 실행하는 기기에 [Decky Loader](https://decky.xyz/)가 먼저 설치되어 있어야 합니다.

### 터미널을 통해 자동 설치

데스크톱 모드에서 터미널(Konsole)을 열고 다음 명령을 실행하여 최신 버전을 설치합니다. 이미 설치되어 있을 경우 최신 버전으로 업데이트됩니다.

```bash
curl -fsSL https://github.com/gyuholee-dev/decky-stream-hdr/releases/latest/download/install.sh | sh
```

### Decky Loader를 통해 압축 파일로 설치

1. [GitHub Releases](https://github.com/gyuholee-dev/decky-stream-hdr/releases)에서 StreamHDR 최신 버전의 zip 파일을 다운로드합니다.
2. Decky 설정에서 "개발자 모드"를 켭니다.
3. Decky 설정의 개발자 메뉴에서 "ZIP 파일에서 플러그인 설치"를 실행하고 다운로드한 파일을 선택하여 설치합니다.

## 사용 방법

1. 플러그인 메뉴에서 HDR Streaming을 켠 뒤 Remote Play를 실행하십시오. 이미 실행 중이라면 스트리밍을 종료한 뒤 다시 실행해야 적용됩니다.
2. FSR Upscaling을 켜면 스트리밍에 SteamOS의 내장 FSR이 적용됩니다. 외장 모니터나 TV에서 4K HDR로 출력하고자 할 경우 아래 [4K HDR 출력](#4k-hdr-출력)을 참고하십시오.
3. Frame Generation을 켜면 스트리밍에 LSFG-VK를 통한 프레임 생성이 적용됩니다. 아래 [프레임 생성](#프레임-생성)을 참고하십시오.
4. Content Brightness, Contrast, Gamma, Saturation으로 HDR 화면을 사용자의 선호에 맞게 조정할 수 있습니다. 아래 [색상 조정](#색상-조정)을 참고하십시오.
5. Analysis Tools를 통해 현재 HDR 스트리밍이 올바르게 동작하고 있는지 확인할 수 있습니다. 아래 [분석 도구](#분석-도구)를 참고하십시오.
6. 플러그인 메뉴의 Controller Overlay에서 스트리밍 메뉴를 여는 컨트롤러 버튼을 지정할 수 있습니다.
7. Remote Play 설정을 변경하고자 할 경우, 헤더의 Remote Play 설정 버튼을 통해 Remote Play 설정 메뉴를 열 수 있습니다.

### 4K HDR 출력

- 4K HDR 출력이 가능한 모니터나 TV 등 외부 디스플레이에 기기를 연결하고, 디스플레이 설정에서 디스플레이 해상도와 최대 게임 해상도를 3840×2160으로 설정하십시오.
- Remote Play > 고급 클라이언트 설정에서 해상도 제한을 2560×1440(2K)으로 설정하십시오.
- 퀵 메뉴 > 성능 메뉴에서 비율 모드를 맞춤으로, 스케일링 필터를 선명도 필터로, 선명도를 1~2로 설정하십시오.
- 게임 내 메뉴에서 프레임 제한을 설정하십시오. 고주사율 디스플레이일 경우 120을 권장하며, 프레임 생성을 사용할 경우 60을 권장합니다.

### 프레임 생성

- [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk) 0.15.0 이상 버전과 [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/) 3.3.0 이상 버전의 설치가 필요합니다.
- LSFG-VK는 비공식 커뮤니티 플러그인 [Decky LSFG-VK](https://github.com/xXJSONDeruloXx/decky-lsfg-vk)를 설치하십시오. [Lossless Scaling](https://store.steampowered.com/app/993090/Lossless_Scaling/)은 설치 후 반드시 lsfg-vk 브랜치를 선택하십시오. 데키 스토어의 LSFG-VK 플러그인이나 Lossless Scaling의 다른 브랜치는 프레임 생성이 동작하지 않을 수 있습니다.
- 프레임 생성에는 LSFG-VK의 "StreamHDR" 프로필 설정이 적용됩니다. 이 프로필은 플러그인이 추가하며, 배수 등의 설정을 바꾸려면 LSFG-VK의 프로필 목록에서 "StreamHDR"을 선택하십시오.
- 퀵 메뉴 > 성능 메뉴에서 프레임 속도 제한을 최대로 설정하거나 프레임 속도 제한을 해제하십시오. VRR 지원 디스플레이일 경우 VRR 활성화를 켜 주십시오.
- 게임 내 메뉴에서 프레임 제한을 60으로 맞추고, 프레임 생성(DLSS FG, 부드러운 모션 등)은 끄기를 권장합니다.

### 색상 조정

- Content Brightness: HDR 출력의 밝기를 조정합니다. 1000 nits 디스플레이 기준 200~230을 권장합니다.
- Contrast: HDR 출력의 대비를 조정합니다. OLED 디스플레이에서는 기본값을 권장합니다.
- Gamma: HDR 출력의 감마를 조정합니다. OLED 디스플레이에서는 0.85~1.00을 권장합니다.
- Saturation: HDR 출력의 채도를 조정합니다. OLED 디스플레이에서는 125~135%를 권장합니다.
- 모든 값은 스트리밍 중에도 변경할 수 있으며 변경 즉시 적용됩니다.
- 스트리밍 중에 "이 게임의 프로필 저장"을 켜면 위의 네 값을 해당 게임의 설정으로 따로 저장합니다. 끄면 그 게임의 프로필을 삭제하고 Global 설정을 사용합니다.

### 분석 도구

- HDR 디버그 시각화: 파형 및 색상 영역, 히트맵을 표시합니다.
- 출력 최대 휘도: 스트림의 최대 휘도에 Content Brightness를 반영하여 계산된 출력 최대 휘도값입니다.
- 호스트 색역: 호스트가 보내는 영상의 색역과 HDR 여부입니다.
- 클라이언트 색역: 클라이언트가 출력하는 화면의 색역과 HDR 여부입니다.
- 스트림 해상도: 호스트가 보내는 영상의 해상도입니다.
- 코덱: 호스트가 인코딩에 사용하는 코덱입니다.

## HDR 스트리밍 요구사양

- 게임: HDR을 지원하는 게임이 필요합니다. HDR 미지원 게임일 경우 Windows 자동 HDR이나 RTX HDR은 HDR 스트리밍이 불가능하니 [RenoDX](https://github.com/clshortfuse/renodx)를 설치 및 설정하길 권장합니다.
- 호스트(게임을 실행하는 PC): HDR 게임을 원활하게 실행 가능한 사양의 PC에서 Steam을 실행하여 Remote Play 페어링을 설정해야 합니다.
- 클라이언트(스트리밍을 실행하는 기기): HDR 디스플레이가 내장되거나 또는 외장으로 연결된 기기에서 SteamOS를 게임 모드로 실행해야 합니다.
- 네트워크: 고대역폭 저지연 네트워크 환경을 권장합니다. 거치 기기일 경우 1GbE 이상 속도의 유선 연결을 권장하며, 핸드헬드 기기일 경우 Wi-Fi 절전을 끄고 Wi-Fi 의 BSSID를 고정하길 권장합니다.
- 프레임 생성(선택 사항): 클라이언트에 Decky LSFG-VK와 Lossless Scaling이 설치되어 있어야 합니다.
- Lenovo Legion Go 2 등 OLED 내장 디스플레이가 탑재된 기기에서 HDR 스트리밍을 할 경우, 콘텐츠 휘도 제한 완화가 확인된 SteamOS 3.10.1 이상 버전을 권장합니다.
- Steam에 2026년 10월부터 추가된 PyroWave 동영상 옵션을 필수로 사용해야 합니다. PyroWave는 Steam의 일반 대역폭 제한이 적용되지 않고 전송량이 1Gbps 이상으로 매우 큽니다(YUV 4:4:4 켬, 품질 조정 2에서 1080p 기준 최대 1.2Gbps, 6GHz Wi-Fi 연결에서 테스트). 스트리밍 플레이 중 프레임레이트 저하나 스터터링이 나타날 경우 YUV 4:4:4를 끄고 품질 조정을 1 이하로 낮추십시오 (1080p 기준 약 620~730Mbps).

## 호스트 권장 설정

- 호스트의 Steam 설정 > Remote Play > 고급 호스트 설정
- 고급 호스트 옵션 사용: 켬
- 스트리밍 시 기본 디스플레이: HDR 디스플레이
- 스트리밍 디스플레이 HDR: 기본 또는 맞춤 설정 (HDR 사용: 켬)
- NVIDIA GPU에서 NVFBC 캡처 사용: 끔
- 하드웨어 인코딩 사용: 켬
- 네트워크 트래픽 우선순위 조정: 켬
- Windows 설정 > 시스템 > 디스플레이 > HDR: HDR 사용 켬, SDR 콘텐츠 밝기 50
- Windows HDR 색 프로필: Windows HDR Calibration을 통해 최대 밝기 1000 nits 프로필을 생성하여 적용
- 게임 설정: HDR 켬, 최대 밝기 1000 nits, 프레임레이트 제한 60~120
- 클라이언트에서 프레임 생성을 사용할 경우, 호스트의 프레임 생성(DLSS FG, 부드러운 모션 등): 끔

## 클라이언트 권장 설정

- 클라이언트의 Steam 설정 > Remote Play > 고급 클라이언트 설정
- 고급 클라이언트 옵션 사용: 켬
- 동영상: 품질 우선
- 해상도 제한: 스트리밍을 실행하는 기기의 해상도 (4K 출력 시 2560×1440 권장)
- 프레임 속도 제한: 스트리밍을 실행하는 기기의 주사율
- HDR: 사용
- 하드웨어 디코딩: 켬
- HEVC 동영상: 켬
- AV1 동영상: 끔
- PyroWave 동영상: 켬 (YUV 4:4:4 끔, 자동 비트 전송률 켬, 품질 조정 1)
- 낮은 지연 시간 네트워크: 켬
- 퀵 메뉴 > 성능: 프레임 속도 제한 최대, VRR 활성화 켜기, 비율 모드 맞춤, 스케일링 필터 선명도 필터, 선명도 2
- 설정 > 인터넷: Wi-Fi 전원 관리 사용 끔
- 설정 > 개발자: HDR 호환성 테스트 켬
- 무선 스트리밍일 경우, [WiFi Locker](https://github.com/felipejfc/decky-wifi-locker)를 통한 Wi-Fi 의 BSSID 고정

## 알려진 문제

- 플러그인의 오류, 스트리밍 문제, 프레임 생성 문제의 해결은 [트러블슈팅](docs/TROUBLESHOOTING.ko.md#플러그인-오류-해결) 문서를 참고해 주십시오.
- Steam이 시작된 직후 약 15초 동안은 플러그인이 적용되지 않습니다(비정상 종료 뒤에는 약 30초). 이때 시작한 스트리밍은 HDR로 표시되지 않으며, 플러그인이 준비된 뒤 스트리밍을 다시 시작하면 적용됩니다.
- LSFG-VK를 설치한 직후 Remote Play를 실행하면 프레임 생성이 동작하지 않습니다. 이 경우 Steam 을 재시작하거나 기기를 재부팅 한 뒤 Remote Play를 실행해 주십시오.
- 핸드헬드 기기의 내장 디스플레이에서 HDR 피크 휘도 영역에 클리핑이 생길 수 있습니다. SteamOS는 내장 디스플레이에서 HDR 콘텐츠의 최대 휘도를 밝기 슬라이더 100 기준 약 617 nits로 제한하며, 이 값을 넘는 휘도의 픽셀은 백색으로 표현됩니다. 게임 화면에서 하늘의 태양처럼 아주 밝은 곳이 백색으로 타는 것처럼 보일 경우, 호스트 게임의 최대 밝기를 800 nits 이하로 낮추거나 Content Brightness를 낮추는 방법으로 문제를 완화할 수 있습니다.
- 호스트의 "스트리밍 디스플레이 HDR" 옵션을 "클라이언트와 일치"로 설정할 경우 스트리밍 시작 직후 인코딩이 SDR로 되돌아가는 문제가 있습니다. 옵션을 반드시 "기본" 또는 "맞춤 설정"으로 두십시오.
- 호스트에서 "NVFBC 캡처" 옵션을 켤 경우 캡처된 데이터가 HDR 색역으로 인코딩되지 않습니다. 이 옵션은 반드시 끄십시오.
- Steam 업데이트로 streaming_client가 변경될 경우 플러그인이 동작하지 않을 수 있습니다. 플러그인을 업데이트할 수 없을 경우, 플러그인을 비활성화하거나 제거하고 Steam을 재시작하면 원래 상태로 복구할 수 있습니다.

## 문서

- [트러블슈팅](docs/TROUBLESHOOTING.ko.md): 플러그인 오류 해결, HDR 스트리밍 문제 해결, 프레임 생성 문제 해결
- [개발 정보](docs/DEVELOPMENT.ko.md): 개발 환경, 동작 방식, 옵션, 파일 구조, 빌드, 수동 복구

## 라이선스

[GPL-3.0](LICENSE) 라이선스입니다. 이 프로젝트가 사용하는 서드파티 소프트웨어의 고지는 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)에 있습니다.
