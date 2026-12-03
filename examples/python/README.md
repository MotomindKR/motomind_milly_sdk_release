# Python 예제

[Linux 설치 및 CAN 연결](../../INSTALL_LINUX_AMD64.md#can-연결) · [Windows 설치 및 CAN 연결](../../INSTALL_WINDOWS.md#can-연결)

설치와 CAN 연결을 마친 뒤 release 루트에서 같은 Python 예제를 실행합니다.
`MILLY_ABCD`는 실제 제품 ID로 바꾸고, **예제 하나씩** 실행하세요.

## 검색·피드백

```bash
python examples/python/discover_robots.py
python examples/python/motor_state_check.py --product-id MILLY_ABCD --duration 5
```

결과: 제품 ID 검색 / **모터 enable 후** 5초간 피드백 출력.

## 이동 — 원하는 예제 하나 선택

```bash
# 6축 zero 이동 + 그리퍼 닫기
python examples/python/move_j_test.py --product-id MILLY_ABCD --gui=false

# zero 자세의 flange pose로 관절 PTP 이동 + 그리퍼 닫기
python examples/python/move_p_test.py --product-id MILLY_ABCD --gui=false

# 7개 모터를 zero 목표로 3초 MIT ramp
python examples/python/move_mit_test.py --product-id MILLY_ABCD --gui=false
```

중력보상은 기본 `False`(OFF)입니다. `move_j`/`move_p` 예제의 호출 인자를 `True`로
바꾸면 팔 6축 전체에 적용합니다. MIT·teleop 예제는 `--gravity-compensation` 옵션을
사용하면 팔 6축만 켜고 그리퍼는 OFF로 유지합니다. 실시간 루프에서 ON/OFF를 번갈아 사용하지 마세요.

## 중력보상

```bash
python examples/python/gravity_float.py --product-id MILLY_ABCD --gui=false
```

결과: 현재 자세에서 FLOAT. **Ctrl+C → shutdown/damping**.
1축과 그리퍼는 `kp=0, kd=0, t_ff=0`입니다.

## 그리퍼

```bash
python examples/python/gripper_test.py --product-id MILLY_ABCD
```

입력: `o` 열기 · `c` 닫기 · 숫자 위치(rad) · `k` 게인 · `s` 상태 · `q` 종료.

`--gui=true`: ROS2와 같은 버튼 없는 모터 조회 GUI. 위치·속도·토크·온도·fault·수신 상태를 표시합니다.
GUI 창을 닫아도 제어는 유지됩니다. 로봇 종료는 예제 터미널에서 Ctrl+C로 진행합니다.
Enter 입력 전에도 Ctrl+C로 종료할 수 있습니다. `[stop] SDK shutdown completed`와 셸 프롬프트 복귀를 확인한 뒤 다른 예제를 실행하세요. Ctrl+Z는 종료가 아닌 일시 정지입니다.
1.0.6부터 shutdown은 Fault 후에도 약 10초 동안 `kd`를 0으로 낮춘 뒤 CAN을 정리합니다. 완료될 때까지 팔을 지지하거나 거치하세요. Fault/전자식 정지 자체는 shutdown 전까지 damping latch를 유지합니다.
`--help`: 추가 옵션.
검색 외 예제는 실제 모터를 enable합니다. 충돌 검사는 없으며 종료 damping은 자세 고정이 아닙니다.
무구동 표시는 [ROS description](../../SDK_ROS2_guide.md)을 사용하세요.

## 교시장치 — 두 예제

교시장치만 사용할 때는 Teaching SDK만 설치합니다.
Milly teleop은 Milly SDK와 Teaching SDK가 모두 필요합니다.

[Linux 교시장치 설치 및 포트 확인](../../INSTALL_LINUX_AMD64.md#교시장치) · [Windows 교시장치 설치 및 포트 확인](../../INSTALL_WINDOWS.md#교시장치)

포트가 여러 개면 USB 연결 전후의 목록을 비교하세요.

두 예제는 좌우 구분 없이 `configs/teleoperation_tool_setting_example.json`을 같은 폴더에서 읽습니다.
배열은 1–6축, 그리퍼 순서(ID 40–46)이며 사용자 설정은 세 항목입니다.

| JSON 항목 | 범위 |
| --- | --- |
| `torque_enable` | 각 축 `true` / `false` |
| `current_limit` | 정수 0~800 mA |
| `p_gain` | 정수 0~150 (팔 6축·그리퍼 공통, Teaching SDK 0.1.3부터) |

기본 설정은 3·4축과 그리퍼만 토크 ON합니다.
기본 P gain은 `[0, 0, 30, 40, 0, 0, 150]`이며 상한 변경으로 기본값이 높아지지는 않습니다.
팔 축의 출력 범위 초과 시 기존 5배 복원 게인을 적용하므로, 설정값 150에서는 750이 전송됩니다.
`--profile my_teaching.json`으로 수정한 JSON을 지정할 수 있습니다.

**`PORT` 예시** · Windows `COM4` · Linux `/dev/ttyACM0`

아래 세 명령의 `PORT`를 실제 교시장치 포트로 바꿔 실행하세요.

```bash
# 1. DXL만: Enter → 선택 축 토크 ON 및 3초 ramp → 위치 출력 → Ctrl+C로 OFF
python examples/python/dxl_only.py --port PORT

# 2. DXL 토크 ON → Enter → Milly HOLD → 3초 보간 → teleop → Ctrl+C shutdown
python examples/python/milly_teleop.py --product-id MILLY_ABCD --port PORT

# 중력보상 ON: 팔 1~6축만 적용, 그리퍼 OFF
python examples/python/milly_teleop.py --product-id MILLY_ABCD --port PORT --gravity-compensation
```

위치 변환과 관절별 출력 범위는 SDK 내부에서 관리하며 JSON에서 수정하지 않습니다.
Milly는 Python SDK `move_mit()`로 제어합니다. 팔 6축 KP는 `[30,30,30,15,15,5]`,
KD는 `[1.5,1.5,1.5,1.0,1.0,0.5]`, 그리퍼 KP/KD는 `5.0/0.5`입니다.
이는 교시장치 JSON의 `p_gain`과 별개입니다. `motion.max_vel: 0.5`는 계획 이동용이며
MIT teleop의 속도 제한으로 적용되지 않습니다.

추종성을 높이려면 아래 KP/KD를 추천합니다. 반응성도 좋아지므로 주의가 필요합니다.
배열 순서는 **1~6축, 그리퍼**이며 `milly_teleop.py`의 `KP`, `KD`에 적용합니다.
코드 기본값은 위 설정을 유지합니다.

```python
KP = [80, 80, 80, 20, 20, 5,   2]
KD = [ 6,  6,  6,  2,  2, 0.5, 0.2]
```

추종 기본 주기는 30 Hz이며 `--rate-hz 30`으로 지정할 수 있습니다.
시작 보간은 실제 경과시간 3초 기준으로 수렴하고 이후 새 위치를 직접 추종합니다.
통신·OS 지연이 있으면 3초 이후 첫 정상 샘플에서 추종으로 전환합니다.
실행 중 `Teleop: ... Hz; DXL step ... ms`로 실제 주기와 DXL 처리 시간을 확인하세요.
시작 전에 두 장치를 비슷한 자세로 맞추고 지지하세요. 보간에는 충돌 검사가 없습니다.
시작 실측 위치는 SDK 안전 범위 안에서 확인하고 명령 범위 경계로 맞춥니다.
안전 범위 밖이거나 피드백이 누락되면 이동을 시작하지 않습니다.
Enter 대기 중에도 DXL을 계속 읽으며, 통신 실패는 시작 취소 또는 Milly shutdown으로 이어집니다.
종료 시 Milly는 damping, 이 예제가 켠 DXL 축은 OFF합니다. 케이블 단절 시 DXL OFF 전송은 보장할 수 없습니다.

## 그리퍼 USB 카메라 — 실시간 영상

카메라 USB를 연결하고 데스크톱에서 실행합니다. 로봇·CAN·ROS 연결 없이 카메라만 확인할 수 있습니다.
최초 실행 전에 [Linux 설치 안내](../../INSTALL_LINUX_AMD64.md) 또는 [Windows 카메라 설치 안내](../../INSTALL_WINDOWS.md#usb-카메라)를 따르세요.

```text
python examples/python/camera_preview.py
```

Linux와 Windows 모두 목록에서 `1`, `2`, `3` 중 표시된 번호를 입력합니다. 베이스와 그리퍼 카메라의 이름이 같으면 번호를 하나씩 골라 영상으로 확인하세요. USB 연결을 바꾸면 번호가 달라질 수 있습니다.

- 목록만 보려면 `--list`를 붙입니다. Linux는 OpenCV 설치 전에도 목록을 조회할 수 있습니다.
- Windows에서 현재 목록의 2번 카메라를 바로 열려면 `--device 2`를 붙입니다.
- 영상 창은 `q` 또는 `Esc`, 창 닫기, 터미널 `Ctrl+C`로 종료합니다. 선택 단계에서는 `q`를 누릅니다.
- 기본 요청은 MJPG 1280×720 / 30 FPS입니다. `--width 640 --height 480 --fps 30`으로 바꾸거나 `--duration 10`으로 자동 종료할 수 있습니다.

### Linux에서 USB 포트 경로 재사용

`--list`에서 확인한 `by-path` 경로를 `--device`로 지정하면 같은 USB 포트에 연결된 카메라를 열 수 있습니다. 예제가 출력하는 `다음 실행` 명령도 사용할 수 있습니다.

```bash
# 아래 전체 경로를 자신의 --list 출력으로 바꾸세요.
python examples/python/camera_preview.py \
  --device /dev/v4l/by-path/pci-0000:80:14.0-usb-0:9:1.0-video-index0
```

`by-path`가 없으면 현재 `/dev/videoN`을 사용하고 재연결 후 다시 선택하세요. `by-id`는 시리얼이 고유한 장치에서 사용할 수 있습니다. 같은 모델 두 대의 시리얼이 같으면 `by-path`로 구분하세요.

### 문제 해결

- USB 연결과 장치 접근 권한을 확인하세요. UTM에서는 USB 메뉴에서 카메라를 Windows에 연결하세요.
- 카메라를 사용 중인 브라우저나 영상회의 앱을 닫으세요.
- 영상 창을 열려면 데스크톱 터미널에서 GUI 지원 `opencv-python`을 사용하세요.
