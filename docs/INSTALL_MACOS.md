# macOS 설치

macOS 14 이상 Apple Silicon Mac의 네이티브 CPython 3.10~3.14에서 Python SDK를 설치하고 MILLY를 찾습니다.
Milly ROS 2 인터페이스는 Linux 전용입니다.

| 순서 | 할 일 | 필수 |
| --- | --- | --- |
| 1 | [SDK 받기](#sdk-받기) | 필수 |
| 2 | [Python SDK 설치](#python-sdk) | 필수 |
| 3 | [CAN 연결](#can-연결) | 필수 |
| 4 | [로봇 찾기](#로봇-찾기) | 필수 |
| - | [교시장치](#교시장치) · [USB 카메라](#usb-카메라) | 선택 |

## SDK 받기

### 옵션 1. Git으로 받기

Git LFS가 없다면 먼저 `brew install git-lfs`를 실행하세요.

```sh
git lfs install
git clone https://github.com/MotomindKR/motomind_milly_sdk_release.git
cd motomind_milly_sdk_release
git lfs pull
```

### 옵션 2. 배포 압축 파일 받기

[GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)에서 `motomind-milly-sdk-<버전>.tar.gz`를 내려받아 압축을 풀고, 최상위 폴더에서 다음 단계를 진행하세요.

## Python SDK

현재 터미널의 `python3` 버전과 아키텍처를 확인하세요.

```sh
python3 -c 'import platform; print(platform.python_version(), platform.machine())'
```

CPython `3.10.x`~`3.14.x`이고 `arm64`이면 아래 두 방법 중 하나로 설치하세요.
어느 쪽이든 교시장치 SDK도 [같은 릴리스의 버전](../README.md#sdk-버전-조합)으로 함께 설치됩니다.

### 사용자 경로에 설치

```sh
python3 scripts/ci/install_wheels.py --user
python3 -m pip check
```

### 가상환경에 설치

Homebrew Python에서 `externally-managed-environment`가 나오거나 가상환경을 쓰려면 이 방법을 사용하세요. [Homebrew Python 안내](https://docs.brew.sh/Language-Runtimes-and-Packages#python)

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 scripts/ci/install_wheels.py
python3 -m pip check
```

같은 명령으로 재설치할 수 있습니다. USB-CAN 라이브러리는 SDK에 들어 있고, 나머지 의존 패키지는 pip이 설치합니다.
Homebrew Python에 예제의 모터 상태 창(`--gui=true`)에 필요한 `tkinter`가 없으면 `brew`로 함께 설치합니다. 이때 Homebrew가 Python의 패치 버전을 올릴 수 있습니다.

## CAN 연결

지원 USB-CAN 어댑터(gs_usb/candleLight)를 Mac에 연결하고 MILLY와 CAN 케이블로 연결하세요.
macOS에는 별도 드라이버나 CAN 설정 명령이 필요하지 않습니다. 검색할 때 SDK가 채널을 1 Mbps로 엽니다.

## 로봇 찾기

MILLY 전원을 켜고, 제어 프로그램을 모두 종료한 뒤 실행하세요.

```sh
python3 examples/python/discover_robots.py
```

제품 ID와 채널이 출력되면 설치가 끝났습니다. `create_arm()`은 연결할 때 제품 ID를 다시 확인합니다.
[Python 예제](python_examples.md)로 이동하세요.

## 교시장치

교시장치 USB를 연결하기 전후의 목록을 비교해 포트를 찾으세요.
어댑터에 따라 `/dev/cu.usbserial-…`, `/dev/cu.wchusbserial…`, `/dev/cu.usbmodem…`처럼 표시됩니다. 같은 이름의 장치가 여러 개면 `SER=`로 일련번호를 확인하세요.

```sh
python3 -m serial.tools.list_ports -v
```

교시장치 전원을 켜고, 포트를 쓰는 프로그램을 종료한 뒤 예시의 포트를 실제 `/dev/cu.*` 전체 경로로 바꿔 실행하세요.

```sh
python3 -m motomind_teaching.check_port --port /dev/cu.usbserial-1234
```

정상 출력 예시

```text
DXL 7/7 OK on /dev/cu.usbserial-1234 (IDs: 40, 41, 42, 43, 44, 45, 46)
```

이 검사는 ID 40~46의 모델과 위치만 읽고 포트를 닫습니다. 토크와 모터 설정은 바꾸지 않습니다.
`teaching-check-port --port PORT`도 같은 검사입니다. 명령을 찾지 못하면 위의 `-m` 명령을 사용하세요.
포트를 열지 않고 권한만 확인하려면 `--access-only`를 붙이세요.

```sh
python3 -m motomind_teaching.check_port --access-only --port /dev/cu.usbserial-1234
```

교시장치 단독 예제는 아래처럼 실행합니다. 표시된 각도가 실제 자세와 같은지 확인하고, 교시장치를 손으로 지지한 뒤 Enter를 누르면 지정한 축의 토크가 켜집니다.

```sh
python3 examples/python/dxl_only.py --port /dev/cu.usbserial-1234
```

[교시장치 예제 실행](python_examples.md#교시장치--두-예제)

## USB 카메라

SDK 설치 방법에 맞는 명령 하나로 패키지를 설치하세요. 시스템 설정의 카메라 권한에서 실행 터미널을 허용한 뒤 번호를 선택합니다.

```sh
# 사용자 경로
python3 -m pip install --user 'opencv-python>=4.13.0.92,<5' 'cv2-enumerate-cameras>=1.4,<2'

# 가상환경
python3 -m pip install 'opencv-python>=4.13.0.92,<5' 'cv2-enumerate-cameras>=1.4,<2'

# 공통
python3 examples/python/camera_preview.py --list
python3 examples/python/camera_preview.py --device 1
```
