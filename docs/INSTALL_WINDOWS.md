# Windows 설치

Windows 11 x64의 CPython 3.10~3.14 x64에서 Python SDK를 설치하고 MILLY를 찾습니다.
명령은 SDK 폴더의 CMD, PowerShell, VS Code 터미널에서 실행합니다. Milly ROS 2 인터페이스는 Linux 전용입니다.

| 순서 | 할 일 | 필수 |
| --- | --- | --- |
| 1 | [SDK 받기](#sdk-받기) | 필수 |
| 2 | [Python SDK 설치](#python-sdk) | 필수 |
| 3 | [CAN 연결](#can-연결) | 필수 |
| 4 | [로봇 찾기](#로봇-찾기) | 필수 |
| - | [교시장치](#교시장치) · [USB 카메라](#usb-카메라) | 선택 |

## SDK 받기

### 옵션 1. Git으로 받기

Git이 설치되어 있지 않으면 먼저 설치하고 터미널을 다시 여세요.

```cmd
winget install --id Git.Git -e --source winget
```

```cmd
git lfs install
git clone https://github.com/MotomindKR/motomind_milly_sdk_release.git
cd motomind_milly_sdk_release
git lfs pull
```

### 옵션 2. 배포 압축 파일 받기

[GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)에서 `motomind-milly-sdk-<버전>.tar.gz`를 내려받아 압축을 풀고, 최상위 폴더에서 다음 단계를 진행하세요.

## Python SDK

Python이 없다면 [Python Windows 다운로드](https://www.python.org/downloads/windows/)에서 **Windows installer (64-bit)**를 받아 설치하고, 설치 화면에서 Python을 PATH에 추가하세요.
현재 터미널의 Python을 확인하세요.

```cmd
python -c "import sys, sysconfig; print(sys.version.split()[0], sysconfig.get_platform())"
```

버전이 `3.10.x`~`3.14.x`이고 플랫폼이 `win-amd64`이면 설치하세요.

```cmd
python scripts/ci/install_wheels.py --user
python -m pip check
python -c "import motomind_milly as mm; print(mm.__version__)"
```

마지막 줄에 SDK 버전이 출력되면 설치된 것입니다. 같은 명령으로 재설치할 수 있습니다.
교시장치 SDK도 [같은 릴리스의 버전](../README.md#sdk-버전-조합)으로 함께 설치됩니다.

## CAN 연결

USB-CAN 어댑터를 PC에 직접 연결하고, 장치 관리자에서 어댑터가 WinUSB로 연결됐는지 확인하세요.
SDK가 인식한 USB-CAN 포트를 확인합니다.

```cmd
python -c "from motomind_milly.identity import list_can_interfaces; print(list_can_interfaces())"
```

포트 한 개를 인식하면 `['can0']`이 표시됩니다. `[]` 또는 `no gs_usb channel named can0`이 나오면 USB 연결과 WinUSB 드라이버를 확인하세요.
USB 허브를 쓰고 있다면 어댑터를 PC에 직접 연결해 결과를 비교하세요.

## 로봇 찾기

MILLY 전원을 켜고, 제어 프로그램을 모두 종료한 뒤 실행하세요.

```cmd
python examples/python/discover_robots.py
```

조회하는 동안 SDK가 USB-CAN 채널을 **1 Mbps**로 열고, 끝나면 닫습니다. `can0`은 SDK가 첫 USB-CAN 포트에 붙인 이름입니다.
포트가 여러 개면 `--interface can1`처럼 지정하세요.
제품 ID가 출력되면 설치가 끝났습니다. [Python 예제](python_examples.md)로 이동하세요.

## 교시장치

교시장치 USB를 연결하기 전후의 목록을 비교해 포트를 찾으세요. 같은 이름의 장치가 여러 개면 `SER=`로 일련번호를 확인하세요.
**장치 관리자 → 포트(COM 및 LPT)**에서도 확인할 수 있습니다.

```cmd
python -m serial.tools.list_ports -v
```

교시장치 전원을 켜고, 포트를 쓰는 프로그램을 종료한 뒤 `COM1`을 실제 COM 번호로 바꿔 실행하세요.

```cmd
python -m motomind_teaching.check_port --port COM1
```

정상 출력 예시

```text
DXL 7/7 OK on COM1 (IDs: 40, 41, 42, 43, 44, 45, 46)
```

이 검사는 ID 40~46의 모델과 위치만 읽고 포트를 닫습니다. 토크와 모터 설정은 바꾸지 않습니다.
`teaching-check-port --port PORT`도 같은 검사입니다. 명령을 찾지 못하면 위의 `-m` 명령을 사용하세요.

교시장치만 사용한다면 SDK 대신 교시장치 SDK만 설치할 수 있습니다.

```cmd
python -m pip install --user dist/teaching/motomind_teaching_sdk-0.1.4-py3-none-any.whl
```

[교시장치 예제 실행](python_examples.md#교시장치--두-예제)

## USB 카메라

카메라 예제에 필요한 패키지를 설치하세요.

```cmd
python -m pip install --user "opencv-python>=4.13.0.92,<5" "cv2-enumerate-cameras>=1.4,<2"
```

카메라 USB를 연결하고 [카메라 예제](python_examples.md#그리퍼-usb-카메라--실시간-영상)를 실행하세요.
