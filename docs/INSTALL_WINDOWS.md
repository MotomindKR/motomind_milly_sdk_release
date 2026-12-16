# Windows 설치

Milly Python SDK는 **Windows 11 x64와 CPython 3.10~3.14 x64**를 지원합니다. Python 설치가 필요하면 **Windows installer (64-bit)**를 선택하고 Python을 PATH에 추가하세요. 명령은 release 루트의 CMD, PowerShell, VS Code 터미널에서 실행합니다. [Python Windows 다운로드](https://www.python.org/downloads/windows/)

Milly ROS2 인터페이스는 Linux 전용입니다. Windows에서는 Python SDK를 사용합니다.

## SDK 받기

### 옵션 1. Git으로 받기

Git이 설치되어 있지 않으면 먼저 설치합니다.

```cmd
winget install --id Git.Git -e --source winget
```

Git 설치 후 터미널을 다시 열고 다음 명령을 실행하세요.

```cmd
git lfs install
git clone https://github.com/MotomindKR/motomind_milly_sdk_release.git
cd motomind_milly_sdk_release
git lfs pull
```

### 옵션 2. 배포 압축 파일 받기

원하는 버전의 `motomind-milly-sdk-<버전>.tar.gz`를 내려받고 압축을 푼 최상위 폴더에서 아래 설치 명령을 실행하세요. [GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)

## Python SDK

설치 전에 현재 터미널의 Python을 확인하세요.

```cmd
python -c "import sys, sysconfig; print(sys.version.split()[0], sysconfig.get_platform())"
```

버전이 `3.10.x`부터 `3.14.x` 사이이고 플랫폼이 `win-amd64`이면 아래 명령을 실행하세요.

```cmd
python scripts/ci/install_wheels.py --user
python -m pip check
python -c "import motomind_milly as mm; print(mm.__version__)"
```

마지막 명령으로 설치된 SDK 버전을 확인하세요.

지원하는 Python 버전 모두 같은 SDK·모델·Pinocchio wheel을 사용합니다. 위 명령은 Teaching SDK도 포함해 현재 Python의 사용자 경로에 설치합니다.

교시장치만 사용할 때는 Teaching SDK만 설치할 수 있습니다.

```cmd
python -m pip install --user dist/teaching/motomind_teaching_sdk-0.1.3-py3-none-any.whl
```

### USB 카메라

카메라 예제를 사용할 때 아래 패키지를 설치합니다.

```cmd
python -m pip install --user "opencv-python>=4.13.0.92,<5" "cv2-enumerate-cameras>=1.4,<2"
```

카메라 USB를 연결하고 [공통 카메라 예제](python_examples.md#그리퍼-usb-카메라--실시간-영상)를 실행하세요.

### Milly SDK · 교시장치 SDK 버전 조합

| Release 버전 | Milly SDK | Teaching SDK |
| --- | --- | --- |
| 1.3.1 | 1.3.1 | 0.1.3 |
| 1.3.0 베타 | 1.3.0 | 0.1.3 |
| 1.2.0 베타 1 | 1.2.0 | 0.1.3 |

두 예제에서 같은 release의 wheel 조합을 사용하세요. 교시장치만 쓸 때는 Teaching SDK만 설치합니다.

## 교시장치

```cmd
python -m serial.tools.list_ports -v
```

USB 연결 전후에 포트 목록을 비교하세요. 새로 나타난 COM 번호를 [공통 Python 예제](python_examples.md#교시장치--두-예제)의 `--port`에 넣습니다. 예를 들어 `--port COM3`을 사용합니다. Windows **장치 관리자 → 포트(COM 및 LPT)**에서도 확인할 수 있습니다.

## CAN 연결

제어 프로그램을 종료한 뒤 USB-CAN 어댑터를 연결합니다. 장치 관리자에서 어댑터가 WinUSB로 연결됐는지 확인하세요.

SDK가 인식한 USB-CAN 포트를 확인합니다.

```cmd
python -c "from motomind_milly.identity import list_can_interfaces; print(list_can_interfaces())"
```

포트 한 개를 인식하면 `['can0']`이 표시됩니다. `[]` 또는 `no gs_usb channel named can0`가 나오면 USB 연결과 WinUSB 드라이버를 확인하세요.
USB 허브를 쓰고 있다면 어댑터를 PC에 직접 연결해 인식 결과를 비교하세요.

제품 ID 조회 중 SDK가 USB-CAN 채널을 **1 Mbps**로 설정하고 시작합니다. 조회가 끝나면 채널을 닫으며, 제어 프로그램이 연결할 때 다시 시작합니다.

```cmd
python examples/python/discover_robots.py
```

`can0`는 SDK가 첫 USB-CAN 포트에 붙인 이름입니다. 포트가 여러 개면 `--interface can1`처럼 지정할 수 있습니다. 출력에 표시된 제품 ID를 [Python 예제](python_examples.md)에 사용하세요.
