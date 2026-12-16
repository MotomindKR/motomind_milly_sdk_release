# Linux AMD64 설치

[지원 환경](../README.md#지원-환경)을 확인하고 필요한 설치 경로를 선택하세요.

## SDK 받기

### 옵션 1. Git으로 받기

```bash
sudo apt update
sudo apt install -y git git-lfs
git lfs install
git clone https://github.com/MotomindKR/motomind_milly_sdk_release.git
cd motomind_milly_sdk_release
git lfs pull
```

### 옵션 2. 배포 압축 파일 받기

원하는 버전의 `motomind-milly-sdk-<버전>.tar.gz`를 내려받고 압축을 푼 최상위 폴더에서 아래 설치 명령을 실행하세요. [GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)

## Python SDK

사용 중인 CPython 3.10~3.14의 사용자 경로에 설치합니다. 아래 명령은 Ubuntu 기본 Python
(22.04는 3.10, 24.04는 3.12)을 사용합니다. 다른 지원 버전의 Python과 pip를 별도로 설치했다면
`python3`을 해당 실행 명령으로 바꾸세요.
공통 예제에서도 설치에 사용한 Python을 선택하세요.

```bash
sudo apt update
sudo apt install -y python3-pip libusb-1.0-0 libgomp1
python3 --version
```

```bash
# Ubuntu 22.04
python3 scripts/ci/install_wheels.py --user

# Ubuntu 24.04 기본 Python
PIP_BREAK_SYSTEM_PACKAGES=1 python3 scripts/ci/install_wheels.py --user
```

Ubuntu 24.04 기본 Python에서는 사용자 경로에 설치할 때도 pip에 위 옵션이 필요합니다.
동일 버전 재설치도 같은 명령으로 진행합니다. SDK와 로봇 모델은 각각 CPython 3.10~3.14용 통합 wheel로 배포합니다.

```bash
python3 -c "import motomind_milly as mm; import motomind_robot_model as model; print(mm.__version__, model.__version__)"
```

위 설치 명령은 Teaching SDK도 함께 설치합니다.
교시장치만 사용하면 아래에서 Ubuntu 버전에 맞는 명령 하나만 실행하세요.

```bash
# Ubuntu 22.04
python3 -m pip install --user dist/teaching/*.whl

# Ubuntu 24.04 기본 Python
PIP_BREAK_SYSTEM_PACKAGES=1 python3 -m pip install --user dist/teaching/*.whl
```

[교시장치 포트와 USB 권한](#교시장치)을 확인하세요.

### USB 카메라

Ubuntu 22.04와 24.04에서 카메라를 연결하고 먼저 목록을 확인하세요.
목록 조회는 OpenCV 설치 전에도 가능하며 영상을 촬영하지 않습니다.

```bash
python3 examples/python/camera_preview.py --list
```

`Permission denied`가 나오면 장치의 소유 그룹과 현재 로그인한 계정의 그룹을 확인하세요.

```bash
ls -l /dev/video*
id -nG
```

먼저 Ubuntu 데스크톱에 로그인하고 다시 확인하세요. 여전히 권한이 없거나 SSH에서도
카메라에 접근해야 할 때, 장치 그룹이 `video`이고 계정이 이 그룹에 없다면 아래 명령을 한 번 실행합니다.
이 권한은 같은 그룹의 다른 영상 장치에도 적용됩니다. 교시장치의 `dialout` 권한은 별도입니다.

```bash
sudo usermod -aG video "$USER"
# 데스크톱은 로그아웃 후 다시 로그인하고, SSH는 연결을 끊었다가 다시 접속하세요.
id -nG
```

`video`가 표시되면 SDK 폴더에서 위의 `--list` 명령을 다시 실행하세요.
영상 미리보기는 데스크톱 터미널에서 실행합니다.

그리퍼 USB 카메라의 영상 창을 사용하면 GUI 지원 OpenCV를 별도로 설치합니다.
최소 구성 Ubuntu에서 영상 창에 필요한 시스템 라이브러리는 아래 명령으로 설치할 수 있습니다.

```bash
# Ubuntu 22.04
sudo apt install -y libgl1 libglib2.0-0

# Ubuntu 24.04
sudo apt install -y libgl1 libglib2.0-0t64
```

카메라 패키지는 사용 중인 Ubuntu 버전에 맞는 명령 하나로 설치하세요.

```bash
# Ubuntu 22.04
python3 -m pip install --user 'opencv-python>=4.8,<5'

# Ubuntu 24.04 기본 Python
PIP_BREAK_SYSTEM_PACKAGES=1 python3 -m pip install --user 'opencv-python>=4.8,<5'

# 공통
python3 examples/python/camera_preview.py
```

카메라만 볼 때는 위 명령으로 실행할 수 있습니다.
[납품 카메라 선택 기준·고정 경로·문제 해결](python_examples.md#그리퍼-usb-카메라--실시간-영상)을 확인하세요.

### 가상환경 사용 (선택)

배포 폴더에서 아래 명령을 실행하세요.

```bash
sudo apt install -y python3-venv
python3 -m venv .venv
source .venv/bin/activate

# Ubuntu 22.04 / 24.04 공통
python3 scripts/ci/install_wheels.py
```

### Milly SDK · 교시장치 SDK 버전 조합

같은 release에 포함된 wheel 조합을 권장합니다. 두 SDK의 버전 번호는 독립적으로 관리합니다.

| Release 버전 | Milly SDK | Teaching SDK |
| --- | --- | --- |
| 1.3.1 Release | 1.3.1 | 0.1.3 |
| 1.3.0 Release | 1.3.0 | 0.1.3 |
| 1.2.0 Release | 1.2.0 | 0.1.3 |
| 1.1.4 Release | 1.1.4 | 0.1.3 |
| 1.1.3 Release | 1.1.3 | 0.1.3 |
| 1.1.2 Release | 1.1.2 | 0.1.3 |
| 1.1.1 Release | 1.1.1 | 0.1.3 |
| 1.1.0 Release | 1.1.0 | 0.1.2 |
| 1.0.6 Release | 1.0.6 | 0.1.2 |
| 1.0.5 Release | 1.0.5 | 0.1.2 |
| 1.0.4 Release | 1.0.4 | 0.1.2 |
| 1.0.3 Release | 1.0.3 | 0.1.2 |
| 1.0.2 Release | 1.0.2 | 0.1.1 |

Python용 환경과 ROS용 환경에서 교시장치를 함께 사용하면 Teaching SDK도 같은 버전으로 맞추세요.
재설치하면 별도 업데이트한 패키지도 해당 release에 포함된 버전으로 맞춰집니다.
교시장치만 사용할 때는 Milly SDK 설치가 필요하지 않습니다.

## 교시장치

교시장치 USB를 연결하기 전과 연결한 후에 아래 명령을 실행합니다. 새로 나타난
`/dev/ttyACM0`, `/dev/ttyACM1` 등이 교시장치 포트입니다.

```bash
ls /dev/ttyACM*
```

외장 USB 시리얼 어댑터를 사용하는 경우에는 `ls /dev/ttyUSB*`로 확인합니다.
예제에는 확인한 경로를 그대로 입력합니다. 예를 들어 `--port /dev/ttyACM1`을 사용합니다.

최초 한 번 `dialout` 그룹에 계정을 추가하고 다시 로그인합니다. 터미널이나 VS Code를 다시 연 뒤, 실제 포트로 바꿔 권한을 확인합니다.

```bash
sudo usermod -aG dialout "$USER"
# 로그아웃/로그인
id -nG
ls -l /dev/ttyACM0
teaching-check-port --port /dev/ttyACM0
```

사용자 경로에 설치한 뒤 명령을 찾지 못하면 `~/.local/bin`을 `PATH`에 추가하세요.
`teaching-check-port`는 장치를 열지 않고 권한을 확인합니다. 재로그인 후에도 실패하면 `id`, `id "$USER"`, `ls -l /dev/ttyACM0`을 비교하세요.
현재 세션에서 임시로 포트 권한이 필요하면 `sudo chmod 777 /dev/ttyACM0`을 실행할 수 있습니다. 이 권한은 USB 재연결 시 초기화될 수 있습니다.

[교시장치 예제 실행](python_examples.md#교시장치--두-예제)

## ROS2 Humble · Jazzy

Ubuntu 버전에 맞는 ROS2를 공식 절차로 먼저 설치하세요. Milly 설치 스크립트는 설치된
ROS2 위에 SDK와 Milly ROS 패키지를 구성합니다.

| Ubuntu x86_64 | ROS2 | 시스템 Python | ROS2 공식 설치 안내 |
| --- | --- | --- | --- |
| 22.04 | Humble | 3.10 | [Humble Ubuntu 설치](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) |
| 24.04 | Jazzy | 3.12 | [Jazzy Ubuntu 설치](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html) |

Python SDK용 `.venv`나 Conda를 활성화하지 않은 새 Bash 터미널에서 release 루트로 이동하세요.
배포판에 맞는 설치 명령 한 줄을 실행한 뒤 ROS 환경을 활성화합니다.

```bash
# Ubuntu 22.04 / Humble
bash scripts/setup_ros_humble.sh

# Ubuntu 24.04 / Jazzy
bash scripts/setup_ros_jazzy.sh

# 공통
source scripts/ros_env.sh
```

설치 스크립트가 시스템 Python의 사용자 경로에 SDK를 설치하고 ROS 빌드와 무하드웨어 설치 검사를 진행합니다.
Ubuntu 24.04에는 설치 스크립트가 필요한 pip 옵션을 적용합니다.
재설치도 같은 명령입니다. 실행 중인 드라이버는 먼저 종료하세요.
ROS 빌드 후 남은 구버전 패키지 정보를 정리하고 `teaching_preview` 등 실행 항목도 검사합니다.
새 터미널마다 `source scripts/ros_env.sh`를 실행합니다.

설치가 실패하면 먼저 출력된 오류를 해결하고 설치 명령을 다시 실행하세요.
ROS 빌드가 누락되었다는 안내는 앞선 설치가 완료되지 않았다는 뜻입니다.
`Git LFS model data is missing`는 위의 `git lfs pull`로 해결합니다.
연결 없이 설치 상태를 다시 검사하려면 환경 활성화 후 `python3 scripts/check_ros_install.py`를 실행하세요.

## CAN 연결

제어 프로그램이 **종료된 상태**에서 실행하세요. can0을 재설정합니다.
제품 검색에는 SDK를 설치한 Python을 사용하세요.

```bash
bash scripts/set_can_interface.sh
ip -details link show can0
python3 examples/python/discover_robots.py
```

결과: CAN 1 Mbps, 연결된 제품 ID와 인터페이스 출력.

다음: [Python 예제](python_examples.md) · [ROS 명령어](SDK_ROS2_guide.md)
