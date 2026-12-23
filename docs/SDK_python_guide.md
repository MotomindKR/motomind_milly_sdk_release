# Python SDK — 함수별 사용법

[Linux AMD64 설치](INSTALL_LINUX_AMD64.md) · [Linux ARM64](INSTALL_LINUX_ARM64.md) · [Windows 설치](INSTALL_WINDOWS.md) · [macOS 설치](INSTALL_MACOS.md) · [전체 예제 명령](python_examples.md) · [제품별 설정](profiles.md) · [관절·게인·명령 범위](milly_model.md)
각도 rad, 속도 rad/s, 토크 N·m. pose는 base 기준 flange `[x,y,z,roll,pitch,yaw]` (m/rad)입니다.
같은 로봇에는 제어 프로그램 하나만 실행하세요. 이동 API에는 충돌 검사가 없습니다.

## 1. 연결 → enable → 이동 → 종료

운영체제별 설치 가이드에서 CAN 연결까지 마치세요. 아래 코드를 `move_zero.py`로 저장하고
`MILLY_ABCD`를 실제 제품 ID로 바꾸세요.

```python
import motomind_milly as mm
from motomind_robot_model import RobotModel

arm = mm.create_arm("MILLY_ABCD")
enable_attempted = False
try:
    arm.set_robot_model(RobotModel(mm.milly_urdf()))
    input("Enter: 현재 자세에서 enable ")
    enable_attempted = True
    result = arm.enable()
    if not result.ok:
        raise RuntimeError(result.message)
    input("Enter: 6축 zero 이동 ")
    duration = arm.move_j([0.0] * 6, max_vel=0.2, gravity_compensation=False)
    print(f"궤적 전송 완료: {duration:.2f} s")
    input("Enter: 종료 ")
finally:
    if enable_attempted:
        result = arm.shutdown()
        if not result.ok:
            print(f"종료 실패: {result.message}")
    else:
        arm.disconnect()
```

SDK를 설치한 Python으로 실행하세요. 가상환경에 설치했다면 먼저 활성화하세요.

```bash
# Linux / macOS
python3 move_zero.py
```

```powershell
# Windows
python move_zero.py
```

결과: 현재 자세 HOLD → Enter 후 zero 이동 → 종료 damping.
이동 반환은 궤적 전송 완료이며 실측 도달은 피드백으로 확인합니다.
이하 함수는 위 코드의 enable 이후, shutdown 전에 사용하세요.

## 2. 상태 읽기

```python
print(arm.state())                 # Idle / Enabled / Running / Fault / Shutdown
print(arm.is_ok())                 # bool
print(arm.get_joint_angles())      # 1~6축, 그리퍼 순서로 7개 (rad)
print(arm.get_flange_pose())        # 1~6축 각도로 계산한 flange pose, m/rad
for s in arm.states():
    if s.feedback_age_s < 0:
        print(s.id, "피드백 미수신")
        continue
    print(s.id, s.position, s.velocity, s.torque, s.temperature, s.fault_bits, s.feedback_age_s)
```

`feedback_age_s`는 마지막 피드백을 받은 뒤 경과한 초입니다. 미수신 상태에서는 각도에 초기값 `0.0`이 표시될 수 있습니다.

## 3. 관절 이동·Cartesian 이동

```python
arm.set_max_vel(0.2)              # 이후 기본 속도
arm.move_j([0.0] * 6, gravity_compensation=False)  # 6축 목표, gripper 제외
pose = arm.fk([0.0] * 6)          # zero 자세의 flange pose, 이동 없음
arm.move_p(pose, max_vel=0.2, gravity_compensation=False)  # IK 후 관절 PTP, 직선 이동 아님
```

[관절·속도 범위와 게인 적용 조건](milly_model.md)을 확인하세요. 목표 범위 이탈·IK 실패는 예외로 거부합니다.
`move_j`·`move_p`는 완료까지 대기하고 소요시간(s)을 반환합니다.

## 4. 중력보상 ON / OFF

`gravity_compensation`은 자세에 따라 `torque_feedforward`를 조절해 중력에 의한
위치·추종 오차를 줄이고 제어 정확도를 높입니다. 기본은 `False`(기존 호출 호환)입니다.

팔 1~6축에 적용하는 관절 이동과 Cartesian 이동 예시입니다. 필요한 호출 하나를 선택하세요.

```python
joint_targets = [0.0] * 6
flange_target = arm.fk(joint_targets)
arm.move_j(joint_targets, gravity_compensation=True)
arm.move_p(flange_target, gravity_compensation=True)
```

MIT에서 3축의 보상 설정을 켜는 예시입니다. 나머지 축의 보상 설정은 유지됩니다.

```python
joint3_pos = -0.2  # 3축 목표 관절각 (rad)
arm.move_mit(3, position=joint3_pos, torque_feedforward=0.2,
             gravity_compensation=True)
```

MIT의 최종 FF는 **사용자 FF + 중력 FF**이며 합산 후 제품/프로토콜 한계로 제한합니다.
직접 계산한 중력 토크를 사용자 FF에 넣는 경우 SDK 보상은 끄세요.
보상은 이동 후 HOLD에도 유지됩니다. 다음 호출에서 생략/`False`이면 `move_j`/`move_p`는
6축 전체, `move_mit`는 지정 축만 해제합니다. 그리퍼는 보상 대상이 아닙니다.
**실시간 제어 중 ON/OFF를 번갈아 사용하지 말고 같은 값을 유지하세요.**
전환은 2초 ramp이며, `move_j`/`move_p`는 전환 완료 후 이동하고 MIT는 비동기로 전환합니다.

손으로 팔을 움직이는 FLOAT는 별도 모드입니다.
팔을 지지한 상태에서 실행하세요. 모델 설정은 enable 전에 완료합니다.

```python
arm.float_mode()                  # ON: 현재 자세에서 FLOAT
# ... 손으로 자세 조정 ...
arm.shutdown()                    # OFF: damping 및 연결 종료
```

FLOAT 세기·게인은 사용자 인자로 제공하지 않습니다.
1축·그리퍼는 `kp=0, kd=0, t_ff=0`. [나머지 축 기본값](milly_model.md)
`shutdown()` 후 다시 FLOAT를 사용하려면 Arm 생성 → 모델 설정 → enable을 반복합니다.
`arm.hold_mode()`는 현재 자세 HOLD이며 OFF/shutdown과 다릅니다.

## 5. 그리퍼

```python
grip = arm.init_effector()
grip.open()                       # 2.11 rad
grip.close()                      # 0.0 rad
grip.move(1.0)                    # 범위 내 목표 반환, rad
print(grip.position)              # 최근 위치 (rad), 최초 수신 전에는 초기값일 수 있음
print(grip.range)                 # (0.0, 2.11)
```

필요한 명령 하나씩 실행합니다. `grip.move(1.0, kp=8.0, kd=0.3)`으로 게인을 지정할 수 있습니다.

## 6. MIT 명령

모터는 위치 오차, 속도 오차, 피드포워드 토크를 합산해 MIT 토크 명령을 계산합니다.

```text
torque = kp * (p_des - p) + kd * (v_des - v) + t_ff
```

`p_des`와 `v_des`는 목표 위치와 속도(`position`, `velocity`), `p`와 `v`는 실측 위치와 속도입니다. `t_ff`는 모터에 전달되는 최종 피드포워드 토크입니다.

```python
arm.move_mit(1, position=0.0, velocity=0.0,
             kp=0.0, kd=0.3, torque_feedforward=0.0, gravity_compensation=False)
```

결과: 1축 damping만 적용. 생략한 게인은 제품 기본값입니다.
명령은 supervisor가 계속 전송하며 MIT 명령이 없는 축은 HOLD합니다.
`hold_mode`·`float_mode`·`move_j`·`move_p`로 전환하거나 종료하기 전까지 유지됩니다.

## 7. 정지·복구

| 함수 | 동작 |
| --- | --- |
| `arm.shutdown()` | Fault 후에도 10초 동안 damping kd → 0 후 연결 정리 |
| `arm.electronic_emergency_stop()` | 전자식 정지: damping, fault |
| `arm.disable()` | Enabled/Running에서 토크 차단. 팔 낙하 주의 |
| `arm.recover()` | 원인 해소 후 Idle로 복구. enable은 별도 |
| `arm.disconnect()` | 연결만 해제. 무구동 조회 프로그램용 |

종료는 `finally`에서 `shutdown()`을 호출하세요. 1.0.6부터 Fault/전자식 정지 후에도 관절별 `kd`를
10초 동안 선형으로 0까지 낮추고 최종 0 명령을 반복 전송한 뒤 CAN을 정리합니다.
`kp`, 속도 목표, feedforward 토크는 0으로 유지합니다. 호출이 반환할 때까지 팔을 지지하거나 거치하세요.
`kd=0`은 모터 disable과 다르며 중력·외력으로 팔이 움직일 수 있습니다.
Fault/전자식 정지 자체는 damping latch를 유지하며, 이후 `shutdown()`에서 감쇠를 해제합니다.
감쇠 도중 새 Fault가 발생하면 해제를 중단합니다. shutdown 상태에서 enable/disable은 허용되지 않습니다.
상태 전환 결과는 `.ok`, `.message`로 확인합니다. fault 원인은 `arm.manager.fault_reason()`입니다.

## 8. 기본 제어·안전 설정

| 항목 | 기본값 |
| --- | --- |
| supervisor / CAN 송신 목표 | 100 Hz |
| 명령 갱신 timeout | 100 ms |
| 피드백 timeout | 250 ms |
| 실측 안전 범위 | 명령 범위 양끝에 0.15 rad 여유 (1.0.5부터) |
| 온도 warning / fault | 70 / 90 °C |

`create_arm()` → `enable()`이 제어루프를 시작합니다. 루프를 직접 시작할 필요는 없습니다.
게인·속도 설정은 [프로파일](profiles.md)을 사용하세요.

### 자동 로그 저장 — 1.1.0부터

SDK는 정상 운영 INFO·경고·오류와 SDK API 예외를 자동으로 `logs/`에 저장합니다.
release 루트 또는 그 하위에서 실행하면 `<release>/logs/`를 사용합니다.
그 외 설치 위치에서는 실행 디렉터리와 SDK 설치 위치에서 release를 찾고, 찾지 못하면 현재 디렉터리의 `logs/`를 사용합니다.
파일 이름은 `2026-10-31_153000_123456_1234_ab12cd34_0000.txt`처럼 날짜·실행 식별자를 포함합니다.
프로그램 재실행·동시 실행은 파일을 분리하고, 자정이나 파일당 10MB에 도달하면 새 파일을 만듭니다.
디렉터리 전체 200MB 한도에서 오래된 닫힌 로그부터 정리합니다. 실행 중인 파일은 삭제하지 않습니다.

INFO·WARNING·ERROR는 별도 설정 없이 콘솔과 파일에 자동 출력됩니다.
`mm.enable_logging()`은 deprecated이며 새 코드에서는 호출하지 마세요.
기존 호출과 `level` 인자는 호환성을 위해 유지하며, 호출 시 `DeprecationWarning`으로 안내합니다.
필터 없는 표준 콘솔 `StreamHandler`가 이미 처리하는 메시지는 중복 출력하지 않습니다.
파일에는 날짜·시간대·밀리초·세션·로봇 ID·CAN·설정 경로/해시·적용 게인·이동 결과·모터별 오류 문맥이 남습니다.
SDK 밖에서 출력한 임의의 `print()`를 수집하는 기능은 아닙니다. 원인 전달 시 같은 실행의 로그 파일들을 함께 보내주세요.

```python
print(mm.logging_status())  # 저장 위치, 기록/누락/실패 횟수, 최근 저장 오류
mm.flush_logs(timeout=1.0)  # 필요 시 제한 시간 내 기록 대기. 로봇 상태를 변경하지 않음
```

저장 경로는 실행 전에 `MOTOMIND_MILLY_LOG_DIR` 환경 변수로 변경할 수 있습니다.
저장 실패는 매번 `LOG_SAVE_FAILED`로 알리며 로봇 제어로 예외를 전파하거나 자동 shutdown하지 않습니다.
모든 파일이 실행 중이어서 공간을 확보하지 못하면 저장 실패로 안내합니다.
기록은 프로세스당 백그라운드 스레드 하나가 처리하고 정상 프로그램 종료 시 최대 1초 대기합니다.
강제 종료·정전·저장 장치 장애에서는 일부 기록이 유실될 수 있습니다.

enable 실패 진단은 추가 CAN 요청 없이 캐시에서 모터 ID·관절명·fault 비트·온도·수신 age·mode를 출력합니다.
미수신 값은 `null`, 오래된 값은 age/fresh로 구분합니다. 최초 원인을 보존하며 실제 실패 순간의 응답과 캐시 시점은 다를 수 있습니다.
온도 경고는 발생·해소를 표시하고 반복 경고는 요약합니다. 코어 명령 조정·거부는 최신 보고서를 주기적으로 확인하므로
짧은 개별 이벤트 모두를 보존하는 실시간 이벤트 기록기는 아닙니다.
이동 중 Fault/제어 중단은 예외와 `MOVE_ABORTED`로 안내합니다.
`MOVE_COMPLETED`는 명령 계획의 배포 완료이며 실측 위치 정밀도/정착을 보증하지 않습니다.

## 9. 교시장치 SDK와 teleop

`motomind-teaching-sdk`는 Milly·ROS 의존성이 없는 별도 wheel입니다.
교시장치 위치는 `TeachingDevice.read_positions()`로 읽으며 단위는 rad, 순서는 1~6축, 그리퍼입니다.
SDK의 고정 변환과 관절별 범위를 적용합니다. 범위 밖 위치는 최솟값/최댓값으로 제한하며,
읽기 실패 시 예외를 내고 이전 위치를 다시 반환하지 않습니다.
제한된 값만 보면 모터 영점이 틀어진 축도 정상으로 보일 수 있습니다. 시작 전 확인에는
제한 전 각도를 돌려주는 `device.read_unclipped_positions()`를 사용하세요.

```python
from motomind_teaching import TeachingDevice

port = "/dev/ttyACM0"  # Windows 예: "COM4". 실제 포트로 변경
profile = "examples/python/configs/teleoperation_tool_setting_example.json"
with TeachingDevice.from_profile(port, profile) as device:
    print(device.read_positions())  # 위치 읽기만 하며 토크를 켜지 않음
```

JSON에서 수정할 수 있는 설정은 다음 세 가지뿐이며 각 배열은 1~6축, 그리퍼 순서입니다.

- `torque_enable`: 각 축의 토크 사용 여부 (`true` / `false`)
- `current_limit`: 각 축의 전류 상한 (정수, 0~800 mA)
- `p_gain`: 각 축의 위치 게인 (정수, 팔 6축·그리퍼 모두 0~150, Teaching SDK 0.1.3부터)

장치 ID·모델·좌표 변환·위치 범위·힘 피드백 규칙은 SDK 내부에서 관리합니다.
출력값 제한은 DXL 자체의 물리적 이동을 막는 기능은 아닙니다.
토크·시작 보간·종료 처리는 [DXL-only / Milly teleop 예제](python_examples.md)를 사용하세요.
teleop 시작 보간은 실제 경과시간 3초를 기준으로 끝내고 이후 새 위치를 직접 추종합니다.
기본 목표 주기는 30 Hz이며 실행 로그에 실제 Hz와 DXL 처리 시간을 표시합니다.
직접 제어 코드를 작성할 때도 교시장치 읽기 예외를 받아 추종 로봇의 정지 함수를 호출해야 합니다.

## 10. 그리퍼 USB 카메라 영상

운영체제별 설치 가이드에서 카메라 패키지를 설치하고 release 루트에서 실행하세요.
[Linux AMD64 카메라 설치](INSTALL_LINUX_AMD64.md#python-sdk) · [Linux ARM64](INSTALL_LINUX_ARM64.md#python-sdk) · [Windows 카메라 설치](INSTALL_WINDOWS.md#usb-카메라) · [macOS 카메라 설치](INSTALL_MACOS.md#usb-카메라)

```bash
# Linux / macOS
python3 examples/python/camera_preview.py
```

```powershell
# Windows
python examples/python/camera_preview.py
```

목록 번호를 입력해 영상을 확인하세요. `--list`는 목록만 출력합니다. Windows는 `--device 2`처럼
현재 목록 번호를, Linux는 `--device`에 `by-path` 경로를 지정할 수 있습니다.
[카메라 선택 기준·동일 모델 여러 대·창 종료·문제 해결](python_examples.md#그리퍼-usb-카메라--실시간-영상)을 확인하세요.
