# Motomind Milly SDK

[GitBook 문서](https://motomind.gitbook.io/motomind-dev)

[Notion 문서](https://app.notion.com/p/MILLY-HW-SDK-41c8d189251b80178424e9e47a27821c?source=copy_link)

Milly 6축 팔과 그리퍼를 Python 또는 ROS2로 제어합니다.

## 지원 환경

| | Ubuntu 22.04 | Ubuntu 24.04 | Windows 11 | macOS 14 이상 |
| --- | :---: | :---: | :---: | :---: |
| **CPU별 설치** | [x86_64](docs/INSTALL_LINUX_AMD64.md) · [ARM64](docs/INSTALL_LINUX_ARM64.md) | [x86_64](docs/INSTALL_LINUX_AMD64.md) | [x64](docs/INSTALL_WINDOWS.md) | [Apple Silicon](docs/INSTALL_MACOS.md) |
| **Python SDK** | ✅ | ✅ | ✅ | ✅ |
| **ROS 2** | Humble | Jazzy | – | – |

내 컴퓨터의 CPU를 누르면 설치 안내로 이동합니다.
Python 3.10~3.14를 지원합니다. ROS 2는 Ubuntu 기본 Python(22.04는 3.10, 24.04는 3.12)을 사용합니다.

## 시작하기

| 원하는 작업 | 안내 |
| --- | --- |
| Python 예제 실행 | [공통 실행 명령](docs/python_examples.md) |
| Python 코드 작성 | [함수별 사용법](docs/SDK_python_guide.md) |
| ROS 드라이버 실행·제어 | [ROS 명령어](docs/SDK_ROS2_guide.md) |
| RViz로 관절 확인 | [모델 확인](docs/SDK_ROS2_guide.md) |
| 제품별 게인·속도 변경 | [프로파일](docs/profiles.md) |
| 버전별 변경 사항 | [변경 이력](CHANGELOG.md) |
| 교시장치·Python teleop | [DXL-only / Milly teleop 예제](docs/python_examples.md) |

같은 로봇에는 제어 프로그램 하나만 실행하세요.
**같은 로봇에 Python SDK 드라이버와 ROS2 SDK 드라이버를 동시에 실행하지 마세요.**

## SDK 버전 조합

Milly SDK와 교시장치 SDK(Teaching SDK)는 버전 번호를 독립적으로 관리합니다.
두 SDK를 함께 사용할 때는 같은 릴리스에 포함된 wheel 조합을 권장합니다.

| Milly SDK 릴리스 | Teaching SDK |
| --- | --- |
| 1.4.0 | 0.1.4 |
| 1.1.1~1.3.1 | 0.1.3 |
| 1.0.3~1.1.0 | 0.1.2 |
| 1.0.2 | 0.1.1 |

Windows 지원은 1.2.0 베타 1과 1.3.0 베타를 거쳐 1.3.1부터 정식으로 시작했습니다.
macOS 지원은 1.3.0 베타를 거쳐 1.4.0부터 정식으로 시작했습니다.

Python과 ROS 2에서 같은 교시장치를 사용한다면 두 환경의 Teaching SDK 버전을 맞추세요.
`install_wheels.py`를 다시 실행하면 Teaching SDK도 해당 릴리스에 포함된 버전으로 설치됩니다.
교시장치만 사용할 때는 Teaching SDK만 설치하면 됩니다.
