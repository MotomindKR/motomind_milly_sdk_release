# macOS 설치

Milly Python SDK 베타는 macOS 14 이상이 설치된 Apple Silicon Mac에서 네이티브 CPython 3.10~3.14를 지원합니다.

## SDK 받기

### 옵션 1. Git으로 받기

Git LFS가 아직 설치되어 있지 않으면 `brew install git-lfs`를 실행합니다.

```sh
git lfs install
git clone https://github.com/MotomindKR/motomind_milly_sdk_release.git
cd motomind_milly_sdk_release
git lfs pull
```

### 옵션 2. 배포 압축 파일 받기

원하는 버전의 `motomind-milly-sdk-<버전>.tar.gz`를 내려받고 압축을 푼 최상위 폴더에서 아래 설치 명령을 실행하세요. [GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)

## Python SDK

배포 폴더에서 현재 터미널의 `python3` 버전과 아키텍처를 확인하세요.

```sh
python3 -c 'import platform; print(platform.python_version(), platform.machine())'
```

CPython `3.10.x`~`3.14.x`이고 `arm64`이면 아래 경로 중 하나로 설치하세요.

### 사용자 경로에 설치

사용자 경로에 pip 설치가 가능한 Python에서는 다음 명령을 실행하세요.

```sh
python3 scripts/ci/install_wheels.py --user
python3 -m pip check
```

### Homebrew Python 또는 가상환경 사용

Homebrew가 관리하는 Python에서 `externally-managed-environment`가 표시되거나 가상환경을 사용하려면 다음 명령을 실행하세요. [Homebrew Python 안내](https://docs.brew.sh/Language-Runtimes-and-Packages#python)

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 scripts/ci/install_wheels.py
python3 -m pip check
```

지원 버전 모두 같은 SDK·모델 wheel을 사용하며 Teaching SDK도 함께 설치합니다. SDK wheel에는 네이티브 USB-CAN 라이브러리가 들어 있으며, Pinocchio와 Python 의존 패키지는 pip가 설치합니다.

## USB-CAN 검색 및 예제

Milly의 지원 어댑터는 gs_usb/candleLight USB-CAN입니다. 어댑터와 Milly를 연결한 뒤 제품 ID와 채널을 확인합니다.

```sh
python3 examples/python/discover_robots.py
```

`create_arm()`은 검색한 제품 ID를 네이티브 연결을 열 때 다시 검증합니다. 여러 채널을 쓰는 경우 각 제품 ID를 확인한 뒤 [공통 Python 예제](python_examples.md)를 실행하세요.

## 교시장치

Teaching SDK를 설치한 Python 환경에서 교시장치 USB를 연결하기 전과 후에 포트 목록을 확인하세요.

```sh
python3 -m serial.tools.list_ports -v
```

설치 전에도 `ls /dev/cu.*`로 포트를 확인할 수 있습니다. 어댑터에 따라 `/dev/cu.wchusbserial…`, `/dev/cu.usbserial-…`, `/dev/cu.usbmodem…`처럼 긴 이름으로 표시됩니다. 출력의 `SER=` 값은 장치 식별에 쓰이며, `--port`에는 새로 나타난 `/dev/cu.*` 전체 경로를 넣으세요.

```sh
python3 examples/python/dxl_only.py --port /dev/cu.wchusbserialXXXXXXXXXXX
```

위 포트는 형식 예시입니다. `milly_teleop.py`에도 같은 `--port` 값을 지정하세요. [교시장치 예제](python_examples.md#교시장치--두-예제)

## USB 카메라

SDK 설치 방식에 맞는 패키지 설치 명령 하나를 실행하세요. macOS의 카메라 권한에서 실행 터미널을 허용한 뒤 번호를 선택합니다.

```sh
# 사용자 경로
python3 -m pip install --user 'opencv-python>=4.13.0.92,<5' 'cv2-enumerate-cameras>=1.4,<2'

# 가상환경
python3 -m pip install 'opencv-python>=4.13.0.92,<5' 'cv2-enumerate-cameras>=1.4,<2'

# 공통
python3 examples/python/camera_preview.py --list
python3 examples/python/camera_preview.py --device 1
```
