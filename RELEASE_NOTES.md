# Milly SDK 1.3.1

Windows 11 x64에서 Milly Python SDK와 USB-CAN 연결을 정식 지원합니다. 이번 핫픽스의 동작 변경은 Windows에 적용됩니다. 모든 배포 플랫폼의 Milly SDK 버전은 1.3.1입니다.

- 1.3.0 Windows wheel에서 `_core`를 불러올 때 MSVC 디버그 런타임 DLL이 필요하던 문제를 수정했습니다. CPython 3.10~3.14 x64를 지원합니다. [Windows 설치 안내](docs/INSTALL_WINDOWS.md)
- 100 Hz 목표의 CAN 프레임 송신 지연을 줄이기 위해 C++ CAN 제어 루프의 실행 기간에만 1 ms 타이머 해상도를 요청합니다. 실제 송신 간격은 Windows 스케줄링과 USB-CAN 통신 상태에 따라 달라집니다.
