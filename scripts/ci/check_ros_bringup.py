"""Launch the ROS 2 driver exactly as the guide does, with default options, against a virtual Milly."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shlex
import signal
import socket
import subprocess
import tempfile
import threading
import time

from check_linux_can import DISCOVERY
from documented_cli import ROOT, guide_text
from virtual_robot import VirtualRobot

PRODUCT = 'MILLY_CITEST'


def documented(prefix):
    """The first guide command that starts with this text, for the virtual robot."""
    text = guide_text(ROOT, 'SDK_ROS2_guide.md')
    line = re.search(rf'^{re.escape(prefix)}.*$', text, re.M)[0]
    return shlex.split(line.replace('MILLY_ABCD', PRODUCT))


def service_call(name):
    """The example in the guide's service table."""
    text = guide_text(ROOT, 'SDK_ROS2_guide.md')
    command = re.search(rf'`(ros2 service call /milly/MILLY_ABCD/{name} [^`]+)`', text)[1]
    return shlex.split(command.replace('MILLY_ABCD', PRODUCT))


def ros2(argv, expected):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and expected in result.stdout, (argv, result.stdout, result.stderr)
    print('OK', shlex.join(argv), flush=True)


@contextmanager
def virtual_robot():
    stop, failures = threading.Event(), []
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as board:
        board.settimeout(0.005)
        board.bind(('peer0',))
        robot = VirtualRobot(board, DISCOVERY)

        def serve():
            try:
                while not stop.is_set():
                    robot.poll()
            except BaseException as exc:
                failures.append(exc)

        thread = threading.Thread(target=serve)
        thread.start()
        try:
            yield robot
        finally:
            stop.set()
            thread.join()
    assert not failures, failures


def main():
    launch = documented('ros2 launch milly_sdk_bringup bringup.launch.py')
    assert launch[4:] == [f'product_id:={PRODUCT}'], 'the first documented launch must use the default options'
    service = f'/milly/{PRODUCT}/'
    with virtual_robot() as robot, tempfile.TemporaryDirectory() as temp:
        ros2(documented('ros2 run milly_sdk_ros discover'), PRODUCT)
        path = Path(temp)/'launch.log'
        with path.open('w') as log:
            process = subprocess.Popen(launch, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                deadline = time.monotonic() + 60
                while service + 'enable' not in subprocess.run(
                        ['ros2', 'service', 'list'], capture_output=True, text=True, timeout=30).stdout:
                    assert process.poll() is None and time.monotonic() < deadline, 'the driver did not start'
                    time.sleep(0.5)
                # motor_gui defaults to true: its window runs in this child process.
                subprocess.run(['pgrep', '-f', 'motomind_milly._position_gui_process'], check=True)
                for name in ('enable', 'hold_mode', 'move_j'):
                    ros2(service_call(name), 'success=True')
                ros2(['ros2', 'topic', 'echo', service + 'joint_states', 'sensor_msgs/msg/JointState', '--once',
                      '--qos-reliability', 'best_effort'], 'joint_1')
                ros2(service_call('shutdown'), 'success=True')
                assert all(robot.counts[1, axis] for axis in range(1, 8)), robot.counts
                process.send_signal(signal.SIGINT)
                assert process.wait(timeout=40) == 0
            except BaseException:
                print(path.read_text()[-6000:], flush=True)
                raise
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
        text = path.read_text()
        assert not re.search(r'Traceback|process has died|\[ERROR\]|\[FATAL\]', text), text
    print('ROS 2 bringup on virtual CAN passed', os.environ['ROS_DISTRO'], flush=True)


if __name__ == '__main__':
    main()
