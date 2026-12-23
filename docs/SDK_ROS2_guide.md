# ROS2 가이드

Milly ROS 2 인터페이스는 Ubuntu에서 사용할 수 있습니다. Windows와 macOS에서는 Python SDK를 사용하세요. [Windows 설치](INSTALL_WINDOWS.md) · [macOS 설치](INSTALL_MACOS.md)
명령은 **release 루트** 기준입니다. `MILLY_ABCD`를 실제 제품 ID로 바꾸세요.
같은 로봇에는 제어 프로그램 하나만 실행하세요. move_j·move_p·MIT는 충돌 검사를 하지 않습니다.

## 1. 설치·시작

처음 설치하거나 같은 버전을 다시 설치할 때:

Ubuntu에 대응하는 ROS 2를 먼저 설치하고 새 Bash 터미널에서 진행합니다. Milly 설치 스크립트는 이미 설치된 ROS 2 환경에 SDK와 ROS 패키지를 추가합니다.

| Ubuntu / CPU | ROS 2 / 시스템 Python | ROS 2 설치 안내 |
| --- | --- | --- |
| 22.04 LTS · x86_64, ARM64 | Humble / 3.10 | [Humble Ubuntu DEB 설치](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) |
| 24.04 LTS · x86_64 | Jazzy / 3.12 | [Jazzy Ubuntu DEB 설치](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html) |

Python SDK용 venv·Conda는 활성화하지 않습니다. Git으로 받았다면 먼저
[AMD64 설치 안내](INSTALL_LINUX_AMD64.md) 또는 [ARM64 설치 안내](INSTALL_LINUX_ARM64.md)에 따라 Git LFS 모델을 내려받으세요.

```bash
# Ubuntu 22.04 / Humble
bash scripts/setup_ros_humble.sh
```

```bash
# Ubuntu 24.04 / Jazzy
bash scripts/setup_ros_jazzy.sh
```

설치 스크립트는 시스템 Python의 사용자 경로에 SDK를 설치한 뒤 ROS 빌드와 설치 검사를 진행합니다. [AMD64 CAN 설정](INSTALL_LINUX_AMD64.md#can-연결) · [ARM64 CAN 설정](INSTALL_LINUX_ARM64.md#can-연결)

CAN 설정 후 드라이버를 실행하기 전에 제품 ID를 확인하세요. `can0`을 실제 연결한 인터페이스 이름으로 바꾸세요. 활성 채널을 모두 검색하려면 `--interface can0`을 생략하세요.

```bash
source scripts/ros_env.sh
ros2 run milly_sdk_ros discover --interface can0
```

결과: 연결된 제품 ID와 인터페이스 출력(예: `MILLY_ABCD on can0`).
**새 터미널마다 `source scripts/ros_env.sh`를 실행하세요.**

터미널 A — 드라이버:

```bash
source scripts/ros_env.sh
ros2 launch milly_sdk_bringup bringup.launch.py product_id:=MILLY_ABCD
```

결과: `Idle`, 모터 GUI 표시. 자동 enable은 하지 않습니다. GUI를 닫아도 제어는 유지됩니다.

터미널 B — 새 터미널마다 실행:

```bash
source scripts/ros_env.sh
ros2 service call /milly/MILLY_ABCD/enable std_srvs/srv/Trigger '{}'
```

결과: `success: true`, `Running`. 현재 자세에서 HOLD를 시작합니다.

### Bringup 인자

| 인자 | 기본값 | 허용값 / 의미 |
| --- | --- | --- |
| `product_id` | 필수 | 각인된 `MILLY_<ID>` |
| `motor_gui` | `true` | `true` / `false`, 버튼 없는 모터 조회 창 |
| `gui` | `false` | `true` / `false`, RViz도 함께 실행 |
| `supervisor_rate_hz` | `100.0` | 20~100 Hz; 현재 배포의 CAN 주기는 100 Hz |
| `publish_rate_hz` | `30.0` | 1~100 Hz; ROS 피드백 발행 주기 |
| `feedback_stale_s` | `0.5` | 유한한 양수(s); ROS 표시의 stale 판정 기준 |

시작 시 지정하며 실행 중 `ros2 param set`으로 변경하지 않습니다.
`feedback_stale_s`는 SDK의 통신 안전 timeout을 변경하지 않습니다.

```bash
# 위 드라이버 대신 실행: 모터 GUI OFF, RViz ON
ros2 launch milly_sdk_bringup bringup.launch.py product_id:=MILLY_ABCD motor_gui:=false gui:=true
ros2 param get /milly/MILLY_ABCD/milly_driver publish_rate_hz --no-daemon --spin-time 2
```

기본 설정의 조회 결과는 `Double value is: 30.0`입니다. 드라이버가 실행 중이어야 합니다.

## 2. 요청 형식

[관절·게인·속도·토크 범위와 적용 조건](milly_model.md)은 Python SDK와 공통입니다.

| 요청 | 형식 |
| --- | --- |
| `move_j.positions` | 1→6축 순서의 rad 6개; 그리퍼 제외 |
| `move_p.pose` | `[x,y,z,roll,pitch,yaw]`, m/rad |
| `gravity_compensation` | `bool`, 기본 `false`; move_j/move_p는 6축 전체, MIT는 지정 축 |
| 선택 scalar | `[]`=기본값, `[값]`=단일 값; 2개 이상은 거부 |
| `set_gains` | Idle에서 arm은 kp/kd 각각 6개, gripper는 각각 1개; 다음 enable에 적용 |

현재 게인·범위는 `get_robot_info`로 확인하세요. `move_j`·`move_p` 요청의 kp/kd는 현재 적용되지 않습니다.

중력보상은 Python SDK가 실측 자세에 따라 FF 토크를 조절해 위치·추종 오차를 줄입니다.
MIT는 사용자 `torque_feedforward`에 중력 FF를 더합니다. 이미 중력 토크를 직접 넣는다면 SDK 보상을 끄세요.
**실시간 제어 중 ON/OFF를 번갈아 사용하지 말고 같은 값을 유지하세요.**
인터페이스 정의가 추가됐으므로 업데이트 후 ROS 워크스페이스와 외부 클라이언트도 다시 빌드하세요.

```bash
ros2 service call /milly/MILLY_ABCD/get_robot_info milly_sdk_interfaces/srv/GetRobotInfo '{}'

# enable 전 Idle에서 실행: 다음 enable부터 적용
ros2 service call /milly/MILLY_ABCD/set_gains milly_sdk_interfaces/srv/SetGains '{group: arm, kp: [30.0, 30.0, 30.0, 15.0, 20.0, 5.0], kd: [1.5, 1.5, 1.5, 1.0, 2.0, 0.5]}'
```

## 3. Topic — 피드백

```bash
ros2 topic echo /milly/MILLY_ABCD/status milly_sdk_interfaces/msg/DriverStatus --once
ros2 topic echo /milly/MILLY_ABCD/motor_states milly_sdk_interfaces/msg/MotorStates --once --qos-reliability best_effort
ros2 topic echo /milly/MILLY_ABCD/joint_states sensor_msgs/msg/JointState --once --qos-reliability best_effort
ros2 topic echo /milly/MILLY_ABCD/flange_pose geometry_msgs/msg/PoseStamped --once --qos-reliability best_effort
ros2 topic hz /milly/MILLY_ABCD/motor_states --spin-time 3
```

| 토픽 | 타입 | 기대 결과 |
| --- | --- | --- |
| `status` | `milly_sdk_interfaces/msg/DriverStatus` | 정상 수신 시 `feedback_valid: true`; 상태·fault·`last_error` |
| `motor_states` | `milly_sdk_interfaces/msg/MotorStates` | 1~7번 위치·속도·토크·온도·수신 경과시간 |
| `joint_states` | `sensor_msgs/msg/JointState` | fresh한 팔 6축 실측값 |
| `display_joint_states` | `sensor_msgs/msg/JointState` | RViz용 팔 위치 + 추정 finger 위치 |
| `flange_pose` | `geometry_msgs/msg/PoseStamped` | base 기준 flange 위치(m)·quaternion |

기본 발행 30 Hz, 제어 100 Hz. `--once`를 빼면 계속 수신합니다. 구독 종료는 로봇 정지가 아닙니다.

## 4. Service — 명령별 실행

경로: `/milly/<제품 ID>/<서비스 이름>`. 응답 공통: `success`, `message`.
`[]`는 기본값, `[값]`은 선택 scalar입니다. pose 순서는 `[x,y,z,roll,pitch,yaw]` (m/rad)입니다.

| 서비스 | 타입 | 요청 → 결과 | 예제 명령어 (`MILLY_ABCD`) |
| --- | --- | --- | --- |
| `enable` | `std_srvs/srv/Trigger` | `{}` → 현재 자세 제어 시작 | `ros2 service call /milly/MILLY_ABCD/enable std_srvs/srv/Trigger '{}'` |
| `shutdown` | `std_srvs/srv/Trigger` | `{}` → Fault 후에도 10초 동안 kd → 0 후 연결 종료 | `ros2 service call /milly/MILLY_ABCD/shutdown std_srvs/srv/Trigger '{}'` |
| `emergency_stop` | `std_srvs/srv/Trigger` | `{}` → 전자식 정지·명령 차단 | `ros2 service call /milly/MILLY_ABCD/emergency_stop std_srvs/srv/Trigger '{}'` |
| `disable` | `std_srvs/srv/Trigger` | `{}` → Enabled/Running에서 토크 차단. shutdown 후에는 드라이버 재시작·enable 필요 | `ros2 service call /milly/MILLY_ABCD/disable std_srvs/srv/Trigger '{}'` |
| `recover` | `std_srvs/srv/Trigger` | `{}` → 원인 해소 후 복구. enable은 별도 | `ros2 service call /milly/MILLY_ABCD/recover std_srvs/srv/Trigger '{}'` |
| `hold_mode` | `std_srvs/srv/Trigger` | `{}` → 현재 자세 HOLD | `ros2 service call /milly/MILLY_ABCD/hold_mode std_srvs/srv/Trigger '{}'` |
| `move_j` | `MoveJ` | `positions`: 6개 rad, `max_vel`: 선택 rad/s → `duration_s` | `ros2 service call /milly/MILLY_ABCD/move_j milly_sdk_interfaces/srv/MoveJ '{positions: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0], max_vel: [0.2], gravity_compensation: false}'` |
| `move_p` | `MoveP` | `pose`: 6개 m/rad, `max_vel`: 선택 rad/s → `duration_s` | `ros2 service call /milly/MILLY_ABCD/move_p milly_sdk_interfaces/srv/MoveP '{pose: [0.000052, -0.109343, 0.238285, 1.570796, 0.0, 0.0], max_vel: [0.2], gravity_compensation: false}'` |
| `gripper` | `Gripper` | `operation`: open/close/move, `position`: rad, `kp/kd`: 선택 → `target` rad | `ros2 service call /milly/MILLY_ABCD/gripper milly_sdk_interfaces/srv/Gripper '{operation: open}'` |
| `float_mode` | `FloatMode` | `{}` → FLOAT ON. OFF는 shutdown | `ros2 service call /milly/MILLY_ABCD/float_mode milly_sdk_interfaces/srv/FloatMode '{}'` |
| `fk` | `Fk` | `joints`: 6개 rad 또는 `[]`(현재값) → `pose` | `ros2 service call /milly/MILLY_ABCD/fk milly_sdk_interfaces/srv/Fk '{joints: []}'` |
| `get_robot_info` | `GetRobotInfo` | `{}` → ID·버전·한계·기본 게인·주기 | `ros2 service call /milly/MILLY_ABCD/get_robot_info milly_sdk_interfaces/srv/GetRobotInfo '{}'` |
| `set_max_vel` | `SetMaxVel` | `max_vel`: `(0, 2.0]` rad/s → 기본 속도 | `ros2 service call /milly/MILLY_ABCD/set_max_vel milly_sdk_interfaces/srv/SetMaxVel '{max_vel: 0.2}'` |
| `set_gains` | `SetGains` | Idle에서 `group`: arm/gripper, `kp/kd`: 각각 6개/1개 → 다음 enable에 적용 | `ros2 service call /milly/MILLY_ABCD/set_gains milly_sdk_interfaces/srv/SetGains '{group: gripper, kp: [5.0], kd: [0.5]}'` |

명령은 필요한 항목만 하나씩 실행하세요. `move_j`·`move_p`는 팔 6축 zero 자세를 목표로 하므로 이동 경로를 먼저 확인하세요.

타입을 생략한 namespace는 `milly_sdk_interfaces/srv/`입니다. 정확한 필드는 다음처럼 확인합니다.

```bash
ros2 interface show milly_sdk_interfaces/srv/SetGains
ros2 interface show milly_sdk_interfaces/msg/MitCommand
```

move_j·move_p의 `success: true`는 궤적 전송 완료입니다. 실측 도달은 피드백으로 확인하세요.
move_p는 IK 후 관절 PTP 이동이며 직선 이동이 아닙니다. IK 실패 시 `success: false`입니다.

```bash
# 그리퍼: 필요한 명령 하나만 실행
ros2 service call /milly/MILLY_ABCD/gripper milly_sdk_interfaces/srv/Gripper '{operation: close}'
ros2 service call /milly/MILLY_ABCD/gripper milly_sdk_interfaces/srv/Gripper '{operation: move, position: 1.0, kp: [5.0], kd: [0.5]}'
```

결과: `target`은 각각 0.0, 1.0 rad. 실제 도달 확인은 `motor_states`에서 합니다.

## 5. Topic — MIT 명령

Running에서 1축 damping만 지정하는 예입니다. 전체 팔 중력보상이 아닙니다.

```bash
ros2 topic pub --once /milly/MILLY_ABCD/move_mit milly_sdk_interfaces/msg/MitCommand '{motor_id: 1, position: 0.0, velocity: 0.0, torque_feedforward: 0.0, kp: [0.0], kd: [0.3], gravity_compensation: false}'
ros2 topic echo /milly/MILLY_ABCD/status milly_sdk_interfaces/msg/DriverStatus --once
```

성공 응답은 없으며 `status.last_error`와 드라이버 로그를 확인합니다.
발행 종료 후에도 마지막 명령이 유지됩니다. 시험 후 shutdown하세요.

## 6. 중력보상·종료

enable 후 팔을 지지하고 ON을 실행하세요.

```bash
# ON
ros2 service call /milly/MILLY_ABCD/float_mode milly_sdk_interfaces/srv/FloatMode '{}'

# OFF / 정상 종료
ros2 service call /milly/MILLY_ABCD/shutdown std_srvs/srv/Trigger '{}'
```

결과: ON은 FLOAT, OFF는 shutdown/damping. FLOAT 중 1축·그리퍼는 `kp=kd=t_ff=0`입니다.
1.0.6부터 shutdown은 Fault/전자식 정지 후에도 10초 동안 관절별 `kd`를 0으로 낮춘 뒤 CAN을 정리합니다.
응답이 올 때까지 팔을 지지하거나 거치하세요. `kd=0`은 disable과 다르며 중력·외력에 의한 움직임을 막지 않습니다.
Fault/전자식 정지 자체는 damping latch를 유지하며, 이후 shutdown에서 감쇠를 해제합니다.
감쇠 도중 새 Fault가 발생하면 해제를 중단합니다.
shutdown 후 터미널 A에서 Ctrl+C로 드라이버를 종료하세요. **터미널 A의 Ctrl+C만으로도 shutdown합니다.**
드라이버와 함께 RViz를 열었다면 RViz 메뉴의 `File → Quit`으로 창을 닫은 뒤 Ctrl+C를 누르세요.
명령을 보내는 터미널 B의 Ctrl+C나 timeout은 이동 취소가 아닙니다. damping은 기계식 고정이 아닙니다.

힘을 완전히 풀려면 **팔을 지지하고**, Running 상태에서 disable하세요.

```bash
ros2 service call /milly/MILLY_ABCD/disable std_srvs/srv/Trigger '{}'
```

결과: 토크 OFF, `Idle`. 이미 shutdown했다면 드라이버 재시작 → enable 성공 확인 → disable 순서입니다.
재시작 직후 Idle의 disable은 OFF 명령을 보내지 않습니다. enable 시에는 현재 자세 HOLD로 잠시 힘이 들어갑니다.

## 7. RViz·무구동 확인

드라이버 실행 중 별도 터미널 — 피드백 구독만 하며 CAN에 추가 연결하지 않습니다:

```bash
source scripts/ros_env.sh
ros2 launch milly_sdk_description display.launch.py product_id:=MILLY_ABCD
```

결과: 로봇 자세 표시. RViz 메뉴의 `File → Quit`으로 창을 닫고 이 터미널에서 Ctrl+C로 표시용 launch를 종료합니다. 드라이버는 유지됩니다. bringup의 `gui:=true`와 중복 실행하지 마세요.

무구동 확인 — **다른 제어 프로그램을 종료하고 토크가 꺼진 팔을 지지한 뒤** 실행:

```bash
ros2 launch milly_sdk_description description_check.launch.py product_id:=MILLY_ABCD rviz_gui:=true motor_gui:=true
```

결과: RViz·raw 위치 GUI에서 손으로 움직인 관절이 함께 변합니다. RViz 창을 `File → Quit`으로 닫은 뒤 Ctrl+C를 누르면 위치 조회 연결이 해제됩니다.

```bash
# 두 번째 터미널
source scripts/ros_env.sh
ros2 topic echo /milly/MILLY_ABCD/description_check/description_status std_msgs/msg/String --full-length
```

정상 수신 시 `feedback_valid: true`, missing/stale 목록은 비어 있습니다.
그리퍼 표시: raw 0 / 1.055 / 2.11 rad → 각 finger 0.05 / 0.025 / 0 m.
finger는 선형 추정값이며 stale이면 갱신하지 않습니다. raw 값은 `motor_states`에서 확인하세요.

## 8. 인터페이스·재빌드

```bash
ros2 service list -t
ros2 topic list -t
ros2 interface show milly_sdk_interfaces/srv/MoveJ
ros2 interface show milly_sdk_interfaces/msg/MitCommand
ros2 action list -t
```

ROS 소스를 수정한 뒤에는 드라이버를 종료하고 다시 빌드하세요.

```bash
source scripts/ros_env.sh
python3 -m colcon build --base-paths ros/src \
  --build-base build/ros-native --install-base install/ros-native --cmake-args \
  -DPython3_EXECUTABLE=/usr/bin/python3 -DPYTHON_EXECUTABLE=/usr/bin/python3
source scripts/ros_env.sh
```

| 증상 | 확인 |
| --- | --- |
| `ros2` / 패키지를 찾지 못함 | 새 터미널에서 `source scripts/ros_env.sh` |
| SDK import / ROS 타입 오류 | 드라이버를 종료하고 사용 중인 배포판의 설치 스크립트를 다시 실행 |
| `Git LFS model data is missing` / `mesh mismatch` | release 루트에서 `git lfs install` → `git lfs pull` 후 재설치. 일반 ZIP 대신 GitHub Releases의 배포 bundle 사용 |
| ROS 빌드 누락 | [설치 단계](#1-설치시작)에서 사용 중인 배포판의 설치 스크립트가 완료되는지 확인 |
| 로봇 검색 실패 | 전원·CAN·bitrate·제품 ID |
| MISSING / STALE | status의 수신 경과시간 |
| RViz transform 오류 | Fixed Frame=`제품ID/base_link`, TF Prefix=`제품ID` |

## 9. 교시장치 RViz 미리보기 (선택)

USB로 연결한 교시장치를 움직이면 RViz의 가상 Milly가 따라 움직입니다.
미리보기는 교시장치의 위치만 읽습니다. 실제 Milly나 CAN에 연결하지 않고 DXL 토크도 켜지 않습니다.
ROS 설치 스크립트가 교시 SDK를 함께 설치합니다.

```bash
source scripts/ros_env.sh

# 포트 확인 (교시장치 종류에 따라 ttyUSB 또는 ttyACM)
ls /dev/tty* | grep -E '/dev/tty(USB|ACM)[0-9]+$'

# port 값을 위에서 확인한 교시장치 포트로 변경
ros2 launch milly_sdk_description teaching_preview.launch.py \
  profile:="$PWD/examples/python/configs/teleoperation_tool_setting_example.json" port:=/dev/ttyACM0
```

RViz의 자세가 교시장치의 실제 자세와 같은지 축마다 확인하세요.
정상이면 초록색 `LIVE`가 표시됩니다. 빨간색 `OUTSIDE SAFETY RANGE`와 축 이름이 나오면 그 축의 실제 각도는 Milly의 safety 범위 밖이며, 화면에는 범위 끝값으로 그려집니다. [각도 확인 방법](python_examples.md#시작-전-각도-확인)

USB 권한 설정은 [교시장치 예제 안내](python_examples.md)를 따릅니다.
통신이 끊기면 위치 출력을 중단하고 상태에 오류를 표시하며 자동 재연결하지 않습니다.
다른 DXL 예제를 실행하기 전에 RViz 창을 `File → Quit`으로 닫고 미리보기를 Ctrl+C로 종료하세요.

업데이트 후 `teaching_preview` 실행 시 `StopIteration`이 발생하면 제어·교시장치 프로그램을
종료하고 사용 중인 배포판의 설치 스크립트를 다시 실행하세요. 설치 스크립트는 ROS 빌드 후
남아 있는 구버전 패키지 정보를 정리하고 실행 항목을 확인합니다.
새 터미널에서 `source scripts/ros_env.sh` 후 미리보기를 실행하세요.
