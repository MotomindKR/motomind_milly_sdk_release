# Linux ARM64 설치

Ubuntu 22.04의 64비트 ARM 환경(JetPack 6 Jetson 포함)에서 Python SDK를 설치하고 MILLY를 찾습니다.
`uname -m` 출력이 `aarch64`인지 확인하세요.
ROS 2만 사용한다면 SDK를 따로 설치할 필요 없이 [ROS 2 Humble](#ros-2-humble)로 이동하세요.

| 순서 | 할 일 | 필수 |
| --- | --- | --- |
| 1 | [SDK 받기](#sdk-받기) | 필수 |
| 2 | [Python SDK 설치](#python-sdk) | 필수 |
| 3 | [CAN 연결](#can-연결) | 필수 |
| 4 | [로봇 찾기](#로봇-찾기) | 필수 |
| - | [교시장치](#교시장치) · [USB 카메라](#usb-카메라) · [가상환경](#가상환경-사용-선택) · [ROS 2 Humble](#ros-2-humble) | 선택 |

## SDK 받기

USB-CAN 어댑터를 사용한다면 지금 Jetson에 연결하세요. 설치할 때 드라이버를 함께 확인합니다.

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

[GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)에서 `motomind-milly-sdk-<버전>.tar.gz`를 내려받아 압축을 풀고, 최상위 폴더에서 다음 단계를 진행하세요.

## Python SDK

Ubuntu 22.04 기본 Python 3.10의 사용자 경로에 설치합니다.

```bash
sudo apt update
sudo apt install -y python3-pip iproute2 usbutils libusb-1.0-0 libgomp1
python3 scripts/ci/install_wheels.py --user
```

같은 명령으로 재설치할 수 있습니다. 교시장치 SDK도 [같은 릴리스의 버전](../README.md#sdk-버전-조합)으로 함께 설치됩니다.
예제의 모터 상태 창(`--gui=true`)에 필요한 `tkinter`가 없으면 함께 설치하며, 이때 `sudo` 암호를 물을 수 있습니다.
CPython 3.11~3.14를 따로 설치해 사용한다면 `python3`을 그 실행 명령으로 바꾸세요. 이후 예제도 같은 Python으로 실행합니다.

```bash
python3 -c "import motomind_milly as mm; import motomind_robot_model as model; print(mm.__version__, model.__version__)"
```

### USB-CAN 드라이버 (JetPack 6)

지원 USB-CAN 어댑터(`1d50:606f`)가 연결돼 있으면 설치 중에 `gs_usb` 드라이버를 확인합니다.
드라이버가 없을 때만 현재 커널에 맞춰 빌드해 설치하며, 이때 인터넷과 `sudo` 권한이 필요합니다. 내장 CAN만 쓰면 필요하지 않습니다.
설치한 뒤에 어댑터를 연결했다면 아래 명령으로 다시 확인하세요.

```bash
bash scripts/setup_gs_usb.sh
```

빌드 도구가 없다는 메시지가 나오면 `sudo apt install build-essential kmod`를 실행하세요.
커널 헤더가 없거나 버전이 다르면 `uname -r`과 같은 버전의 Jetson 커널 헤더를 준비한 뒤 다시 실행하세요.

## CAN 연결

Jetson에는 내장 CAN도 있습니다. 먼저 인터페이스 목록을 확인하세요.

```bash
python3 scripts/list_can_interfaces.py
ip -br link show type can
```

어느 것이 어댑터인지 모르겠다면 어댑터를 뽑은 상태에서 아래 명령을 실행하고 다시 꽂으세요. 새로 생긴 인터페이스가 `+`로 표시됩니다. Ctrl+C로 종료합니다.

```bash
python3 scripts/list_can_interfaces.py --watch
```

`CAN_IF`를 MILLY가 연결된 인터페이스 이름(예: `can0`)으로 바꿔 실행하세요. 지정한 인터페이스만 1 Mbps로 설정합니다.

```bash
bash scripts/set_can_interface.sh CAN_IF
```

## 로봇 찾기

MILLY 전원을 켜고 실행하세요.

```bash
python3 examples/python/discover_robots.py
```

다른 CAN 장비도 연결돼 있다면 검색할 인터페이스를 지정하세요.

```bash
python3 examples/python/discover_robots.py --interface CAN_IF
```

제품 ID가 출력되면 설치가 끝났습니다. [Python 예제](python_examples.md)로 이동하세요.

## 교시장치

교시장치 USB를 연결하기 전후의 목록을 비교해 포트를 찾으세요. 같은 이름의 장치가 여러 개면 `SER=`로 일련번호를 확인하세요.

```bash
python3 -m serial.tools.list_ports -v
```

교시장치 전원을 켜고, 포트를 쓰는 프로그램을 종료한 뒤 `/dev/ttyACM0`을 실제 포트로 바꿔 실행하세요.
`/dev/ttyUSB0`이나 `/dev/serial/by-id/` 아래 경로도 사용할 수 있습니다.

```bash
python3 -m motomind_teaching.check_port --port /dev/ttyACM0
```

정상 출력 예시

```text
DXL 7/7 OK on /dev/ttyACM0 (IDs: 40, 41, 42, 43, 44, 45, 46)
```

이 검사는 ID 40~46의 모델과 위치만 읽고 포트를 닫습니다. 토크와 모터 설정은 바꾸지 않습니다.
`teaching-check-port --port PORT`도 같은 검사입니다. 명령을 찾지 못하면 위의 `-m` 명령을 사용하세요.
`Permission denied`가 나오면 권한과 그룹을 확인하세요. 포트가 `dialout` 그룹이고 계정이 그 그룹에 없을 때만 마지막 명령을 실행한 뒤 다시 로그인하세요.

```bash
python3 -m motomind_teaching.check_port --access-only --port /dev/ttyACM0
id -nG
sudo usermod -aG dialout "$USER"
```

`--access-only`는 포트를 열지 않고 권한만 확인합니다. 다시 로그인한 뒤 7축 검사를 다시 실행하세요.

교시장치만 사용한다면 SDK 대신 아래 명령으로 교시장치 SDK만 설치할 수 있습니다.

```bash
python3 -m pip install --user dist/teaching/*.whl
```

[교시장치 예제 실행](python_examples.md#교시장치--두-예제)

## USB 카메라

카메라를 연결하고 목록을 확인하세요. OpenCV 없이 동작하며 영상을 촬영하지 않습니다.

```bash
python3 examples/python/camera_preview.py --list
```

`Permission denied`가 나오면 장치 그룹과 계정 그룹을 비교하세요.

```bash
ls -l /dev/video*
id -nG
```

데스크톱에 로그인한 뒤에도 권한이 없거나 SSH에서 카메라를 써야 하고, 장치 그룹이 `video`인데 계정이 그 그룹에 없을 때만 아래 명령을 실행하세요.
같은 그룹의 다른 영상 장치에도 권한이 생깁니다. 교시장치의 `dialout` 권한과는 별개입니다.

```bash
sudo usermod -aG video "$USER"
# 데스크톱은 다시 로그인하고, SSH는 다시 접속하세요.
id -nG
```

영상 창을 보려면 데스크톱 터미널에서 아래 명령을 실행하세요.

```bash
sudo apt install -y libgl1 libglib2.0-0
python3 -m pip install --user 'opencv-python>=4.8,<5'
python3 examples/python/camera_preview.py
```

[카메라 선택 기준·고정 경로·문제 해결](python_examples.md#그리퍼-usb-카메라--실시간-영상)

## 가상환경 사용 (선택)

시스템 Python 대신 가상환경을 쓰려면 배포 폴더에서 실행하세요.

```bash
sudo apt install -y python3-venv
python3 -m venv .venv
source .venv/bin/activate
python3 scripts/ci/install_wheels.py
```

## ROS 2 Humble

[ROS 2 Humble 공식 설치 안내](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html)에 따라 Humble을 먼저 설치하세요.
새 Bash 터미널에서 SDK 폴더로 이동해 실행하면 Python SDK와 교시장치 SDK를 설치하고 Milly ROS 패키지를 빌드합니다.

```bash
bash scripts/setup_ros_humble.sh
source scripts/ros_env.sh
```

새 터미널마다 `source scripts/ros_env.sh`를 실행하세요. [CAN 연결](#can-연결) 후 [ROS 2 가이드](SDK_ROS2_guide.md)를 참고하세요.
