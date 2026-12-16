# Motomind Milly SDK

[GitBook 문서](https://motomind.gitbook.io/motomind-dev)

[Notion 문서](https://app.notion.com/p/MILLY-HW-SDK-41c8d189251b80178424e9e47a27821c?source=copy_link)

Milly 6축 팔과 그리퍼를 Python 또는 ROS2로 제어합니다.

## 지원 환경

| 사용 방식 | OS / CPU | Python | 상태 |
| --- | --- | --- | --- |
| Python SDK | Linux x86_64 · Ubuntu 22.04 / 24.04 | 3.10~3.14 | 지원 |
| Python SDK | Windows 11 · x64 | 3.10~3.14 | 1.3.1부터 지원 |
| Python SDK | macOS 14 이상 · Apple Silicon | 3.10~3.14 | 베타 |
| ROS2 Humble | Ubuntu 22.04 / x86_64 | 3.10 | 지원 |
| ROS2 Jazzy | Ubuntu 24.04 / x86_64 | 3.12 | 1.3.0부터 지원 |

## 시작하기

| 원하는 작업 | 안내 |
| --- | --- |
| Linux 설치·재설치 | [Linux 설치](docs/INSTALL_LINUX_AMD64.md) |
| Windows 설치·재설치 | [Windows 설치](docs/INSTALL_WINDOWS.md) |
| macOS 설치·재설치 | [macOS 설치](docs/INSTALL_MACOS.md) |
| Python 예제 실행 | [공통 실행 명령](docs/python_examples.md) |
| Python 코드 작성 | [함수별 사용법](docs/SDK_python_guide.md) |
| ROS 드라이버 실행·제어 | [ROS 명령어](docs/SDK_ROS2_guide.md) |
| RViz로 관절 확인 | [모델 확인](docs/SDK_ROS2_guide.md) |
| 제품별 게인·속도 변경 | [프로파일](docs/profiles.md) |
| 버전별 변경 사항 | [변경 이력](CHANGELOG.md) |
| 교시장치·Python teleop | [DXL-only / Milly teleop 예제](docs/python_examples.md) |

같은 로봇에는 제어 프로그램 하나만 실행하세요.
**같은 로봇에 Python SDK 드라이버와 ROS2 SDK 드라이버를 동시에 실행하지 마세요.**
