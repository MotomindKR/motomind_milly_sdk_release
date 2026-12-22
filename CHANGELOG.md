# 변경 이력

사용자에게 영향을 주는 변경 사항을 최신 버전부터 기록합니다.

## 1.4.0

- Teaching SDK 0.1.4에서 `teaching-check-port --port PORT`가 7축의 모델과 위치를 확인합니다. Linux와 macOS에서 권한만 확인하려면 `--access-only`를 붙이세요.
- `dxl_only.py`와 `milly_teleop.py`가 시작 전에 교시장치 각도를 축별로 표시합니다. 팔 축의 각도가 Milly의 safety 범위 밖이면 Teaching SDK가 토크를 켜지 않고 시작을 막으며, RViz 미리보기는 빨간색으로 알립니다. [시작 전 각도 확인](docs/python_examples.md#시작-전-각도-확인)
- Ubuntu 22.04 Linux ARM64용 Python SDK를 추가했습니다. SDK와 로봇 모델은 각각 CPython 3.10~3.14 통합 wheel 하나를 사용합니다.
- macOS 14 이상 Apple Silicon에서 Python SDK와 USB-CAN 연결을 정식 지원합니다. [macOS 설치](docs/INSTALL_MACOS.md)
- 설치 명령이 CPU에 맞는 Linux wheel과 공통 교시장치 SDK를 선택합니다. [ARM64 설치와 USB-CAN 확인](docs/INSTALL_LINUX_ARM64.md)
- Ubuntu 22.04 ARM64에 ROS 2 Humble 설치와 재설치 절차를 추가했습니다.
- JetPack 6에서 지원 USB-CAN 어댑터가 연결되면 `gs_usb` 모듈을 확인하고 누락된 경우에만 설치합니다.
- 설치 명령이 예제의 모터 상태 창(`--gui=true`)에 필요한 `tkinter`를 확인하고, Ubuntu 기본 Python과 Homebrew Python에 없으면 함께 설치합니다.

## 1.3.1

- Windows 11 x64에서 Python SDK와 USB-CAN 연결을 정식 지원합니다. 통합 wheel은 CPython 3.10~3.14 x64를 지원합니다.
- Windows wheel을 Release 구성으로 빌드해 `_core`를 불러올 때 MSVC 디버그 런타임 DLL을 요구하던 문제를 수정했습니다.
- 100 Hz 목표의 CAN 프레임 송신 지연을 줄이기 위해 Windows에서 C++ CAN 제어 루프가 동작하는 동안 1 ms 타이머 해상도를 요청합니다. 실제 송신 간격은 OS 스케줄링과 USB-CAN 통신 상태에 따라 달라집니다.

## 1.3.0

- Linux x86_64 SDK와 로봇 모델을 각각 CPython 3.10~3.14용 통합 wheel로 제공합니다.
- Apple Silicon용 Python SDK를 CPython 3.10~3.14 대상으로 추가합니다.
- Ubuntu 24.04 x86_64와 시스템 Python 3.12에서 ROS2 Jazzy를 지원합니다.
- RViz에서 SDK STL과 같은 형상의 색상 DAE를 표시합니다.

## 1.2.0

- Windows 11용 Python SDK와 USB-CAN 연결을 베타로 제공합니다. 통합 wheel은 CPython 3.10~3.14 x64를 지원합니다.
- Windows와 Linux에서 같은 Python 예제를 사용합니다. 설치와 교시장치 포트 확인 방법은 운영체제별 문서에 있습니다.
- 교시장치 단독 예제의 시작 출력에는 DXL ID를 표시합니다.
- Windows에서도 `camera_preview.py`로 USB 카메라를 번호로 선택해 영상을 확인할 수 있습니다.

## 1.1.4

- 메인 README의 중복 안내·관절 범위 표를 정리하고 GitBook 아래에 Notion 문서 링크를 추가했습니다.
- Python 예제의 가상환경 활성화 전에 CAN 설정 명령을 추가했습니다.
- FTDI 교시장치 USB 지연 설정 안내를 개발 전용 문서로 옮겼습니다.

## 1.1.3

- MIT FF 토크의 축별 전송 범위와 safety 설정의 차이, PD+FF 총출력 토크와의 구분을 문서에 명시했습니다.
- 제품별 설정 문서의 링크 이름을 `Milly 모델 및 제어 범위`로 변경했습니다.
- 예제 문서의 교시장치 축·ID 범위가 취소선으로 표시되는 문제를 수정했습니다.

## 1.1.2

- Python·ROS의 `move_j`/`move_p`와 MIT 명령에 `gravity_compensation`을 추가했습니다. 기본 OFF로 기존 호출을 유지하며, 사용자 FF에 자세 기반 중력 FF를 더합니다.
- 배포 예제에 `gravity_compensation=False`를 명시하고, 실시간 ON/OFF 반복 전환 주의사항을 안내합니다. ROS 인터페이스 변경 후 클라이언트도 다시 빌드하세요.
- Joint 5의 기본 motion 게인을 `kp=20`, `kd=2.0`으로 변경했습니다. 제품별 프로파일에 명시한 게인은 우선 적용합니다.
- Git LFS 모델 다운로드 절차와 누락 시 복구 안내를 추가했습니다.
- ROS Humble 환경 로딩이 `set -u`에서 실패하는 문제를 수정하고, 실패 시에도 기존 셸 옵션과 종료 코드를 유지합니다.
- ROS 설치 시 apt 패키지 목록을 갱신하고, root 컨테이너의 설치를 지원합니다. CI에서 동일한 설치 스크립트로 최초 설치·재설치를 검사합니다.
- Teaching SDK 0.1.3을 함께 제공합니다.

## 1.1.1

- 그리퍼 USB 카메라의 영상을 창으로 보는 `examples/python/camera_preview.py`를 추가했습니다. 카메라 목록에서 직접 선택하거나 `--device` 경로로 바로 실행합니다. GUI 지원 OpenCV를 별도로 설치하며 로봇·CAN·ROS 연결은 필요하지 않습니다.
- 제조사·USB ID·시리얼·USB 경로를 표시하고, HBVCAM Camera / `0bdc:8088` 일치 장치에 납품 모델 후보 표시를 추가했습니다. 메타데이터 전용 포트는 제외합니다. 납품 카메라의 시리얼 중복을 확인하여 USB 포트 기준 `by-path`를 기본 경로로 사용하고, 중복된 `by-id` 지정은 거부합니다.
- Teaching SDK 0.1.3을 함께 제공합니다. 교시장치 JSON의 `p_gain` 상한을 팔 6축·그리퍼 모두 150으로 통일했습니다. 기본 설정값과 팔 축 범위 초과 시 5배 복원 게인 정책은 유지합니다.

## 1.1.0

- SDK 정상 운영·경고·오류를 날짜별 `logs/*.txt`에 자동 저장합니다. 파일당 10MB, 전체 200MB 순환 보관과 백그라운드 기록을 적용합니다.
- INFO·WARNING·ERROR를 콘솔에도 기본 출력합니다. `enable_logging()`은 호출할 필요가 없으며 deprecated 호환 함수로 유지합니다.
- enable 실패 시 캐시 기반 모터별 진단을 출력하고, 온도 경고·해소 및 최초 Fault 문맥을 기록합니다. 로그 저장 실패는 매번 알리며 제어 경로로 전파하지 않습니다.
- `move_j` / `move_p` 도중 Fault나 supervisor 중단이 발생하면 예외로 알립니다. 명령 계획 완료와 이동 중단 로그를 구분합니다.
- `logging_status()`와 `flush_logs()`로 로그 저장 상태를 확인하고 제한 시간 내 기록을 기다릴 수 있습니다.

## 1.0.6

- `shutdown()`은 Fault/전자식 정지 후에도 관절별 damping `kd`를 10초 동안 선형으로 0까지 낮추고, 최종 0 명령을 반복 전송한 뒤 CAN 연결을 정리합니다. `kp`, 속도 목표, feedforward 토크는 0으로 유지합니다.
- 종료는 약 10초간 기다립니다. 종료 중 팔을 지지하거나 거치하세요. `kd=0`은 모터 disable과 다르며 중력·외력에 의한 움직임을 막지 않습니다.
- Fault/전자식 정지 자체는 damping latch를 유지하며, 이후 명시적인 `shutdown()`에서 감쇠를 해제합니다. 감쇠 도중 새 Fault가 발생하면 해제를 중단합니다. 감쇠 명령 전송 실패는 성공으로 보고하지 않습니다.
- ROS bringup의 종료 대기 시간을 늘려 10초 감쇠가 끝나기 전에 SIGTERM이 전달되지 않도록 했습니다.

## 1.0.5

- 팔 6축과 그리퍼의 `safe_position` 최솟값을 각각 0.1 rad 낮추고, 최댓값을 각각 0.1 rad 높였습니다. 명령 범위 양끝의 실측 안전 여유는 0.05 rad에서 0.15 rad로 늘어납니다.
- 새 안전 범위를 벗어나면 기존처럼 fault와 damping latch가 동작합니다. `move_j()`의 계획 범위에도 확장된 `safe_position`이 적용되며, 직접 MIT 위치 명령 범위와 교시장치 출력 범위는 유지됩니다.
- README와 Python 가이드에 새 관절 범위를 안내합니다.

## 1.0.4

- 교시장치 설정 예제의 이름을 `teleoperation_tool_setting_example.json`으로 변경했습니다. 좌우 구분 없이 같은 설정 파일을 사용합니다.
- Python 예제의 기본 설정 경로와 Python·ROS2 가이드, README의 실행 명령을 새 파일명으로 맞췄습니다. 교시장치 설정값과 제어 동작은 그대로 유지됩니다.

## 1.0.3

- 교시장치 SDK 0.1.2를 함께 제공합니다. 그리퍼 복원 목표를 2.4 rad, 기본 P gain을 150으로 조정했으며, 반환 위치는 기존처럼 0~2.11 rad로 제한합니다.
- 교시장치 JSON에서 그리퍼 P gain을 0~150 범위로 설정할 수 있습니다. 팔 P gain은 0~100, 전류 상한은 0~800 mA입니다.
- 토크 준비 시 이미 설정된 DXL 동작 모드 5를 유지하도록 개선했습니다.
- Python·ROS2 교시장치 예제의 기본 포트를 `/dev/ttyACM0`으로 통일했습니다. 다른 포트도 직접 지정할 수 있습니다.
- 설치 가이드에 SDK 호환 버전 표를 추가하고, teleop 예제에 추종성을 높이는 선택 KP/KD 값을 안내합니다. 예제 코드의 기본 Milly KP/KD는 유지됩니다.

## 1.0.2

- Python SDK 지원 환경에 Ubuntu 24.04를 추가했습니다.
- Python 3.10·3.11·3.12 가상환경 생성과 venv 패키지 설치 안내를 보완했습니다.
- 교시장치의 ttyUSB / ttyACM 포트를 확인하고 Python·RViz 예제에 지정하도록 안내합니다.
- USB 설정 스크립트에 `--port`를 추가했습니다. FTDI ttyUSB는 재연결 후 지연 값이 1 ms인지 확인하며, ttyACM은 해당 지연 설정을 건너뜁니다.
- 교시장치 SDK 0.1.1의 패키지 설명을 사용자 안내로 정리했습니다.
- ROS 업데이트 후 구버전 패키지 정보가 남아 교시장치 미리보기가 시작되지 않는 문제를 수정했습니다.

## 1.0.1

- Milly·ROS와 독립된 교시장치 Python SDK를 추가했습니다.
- DXL-only / Milly MIT teleop 예제를 추가했습니다. 각 축의 토크, 전류 상한, P gain을 JSON으로 설정할 수 있습니다.
- teleop 시작 시 3초 보간을 수행하고, 교시장치 통신 오류가 발생하면 Milly shutdown을 호출합니다. DXL 통신량을 줄여 추종 응답을 개선했습니다.
- 교시장치 위치로 가상 Milly 자세를 확인하는 RViz 미리보기를 추가했습니다.
- Linux FTDI USB 지연을 1 ms로 설정하는 초기 설정 스크립트를 추가했습니다.

## 1.0.0

- Python SDK와 ROS2 Humble 인터페이스를 제공합니다.
- Linux x86_64 / Python 3.10·3.11·3.12용 SDK wheel을 제공합니다.
- Python·ROS2 설치 및 실행 가이드를 분리했습니다.
- 배포 파일 검증과 Python·ROS2 CI를 구성했습니다.

1.0.0 이전 배포 기록은 [GitHub Releases](https://github.com/MotomindKR/motomind_milly_sdk_release/releases)에서 확인할 수 있습니다.
