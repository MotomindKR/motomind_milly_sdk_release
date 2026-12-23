# Milly SDK 1.4.0

Ubuntu 22.04에서 Linux ARM64용 Python SDK를 사용할 수 있습니다.
CPython 3.10~3.14에서 같은 설치 명령을 사용하며, 설치 프로그램이 CPU에 맞는 SDK와 로봇 모델을 선택합니다.
macOS 14 이상 Apple Silicon도 이번 버전부터 정식으로 지원합니다. [macOS 설치 안내](docs/INSTALL_MACOS.md)

[ARM64 설치 안내](docs/INSTALL_LINUX_ARM64.md)에서 설치 명령과 USB-CAN 확인 절차를 참고하세요.
Jetson에서는 내장 CAN과 USB 어댑터의 인터페이스가 다를 수 있습니다.
JetPack 6에서 지원 USB-CAN 어댑터를 연결하면 설치 시 `gs_usb`를 확인하고 모듈이 없을 때만 설치합니다.
ROS 2 Humble은 Ubuntu 22.04의 x86_64와 ARM64에서, Jazzy는 Ubuntu 24.04의 x86_64에서 지원합니다.

Teaching SDK 0.1.4는 Linux, macOS, Windows에서 [교시장치 7축 연결 확인](docs/python_examples.md#교시장치--두-예제)을 지원합니다. `teaching-check-port --port PORT`는 지정한 포트에 DXL 조회 요청을 보냅니다. Linux와 macOS에서 포트를 열지 않고 권한만 확인하려면 `--access-only`를 추가하세요.

교시장치 예제는 시작 전에 축별 각도를 표시합니다. [각도가 실제 자세와 같은지 확인](docs/python_examples.md#시작-전-각도-확인)한 뒤 Enter를 누르세요. 팔 축의 각도가 Milly의 safety 범위 밖이면 시작을 막습니다.
