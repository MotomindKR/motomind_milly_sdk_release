"""Serve a synthetic Milly on an already isolated vxcan peer for CLI smoke tests."""
from collections import Counter
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import tempfile
import time

from documented_cli import example_commands
from virtual_feedback import TORQUE, feedback_frame


class VirtualRobot:
    def __init__(self, board, discovery):
        self.board = board
        self.discovery = {(request, data): (reply, payload)
                          for request, data, reply, payload in discovery}
        self.positions = [0.03, -0.04, -0.05, 0.02, -0.02, 0.01, 0.08]
        self.modes = [0] * 7
        self.counts = Counter()
        self.reporting = set()
        self.next_report = 0.0

    def send(self, identifier, data):
        self.board.send(struct.pack('=IB3x8s', identifier | socket.CAN_EFF_FLAG, 8, bytes(data)))

    def status(self, axis, velocity=0.0, torque=0.0):
        frame = feedback_frame(axis, self.positions[axis - 1], velocity, torque, 25.0 + axis)
        self.send(frame.id, frame.data)

    def poll(self):
        now = time.monotonic()
        if now >= self.next_report:
            for axis in self.reporting:
                self.status(axis)
            self.next_report = now + 0.01
        try:
            packet = self.board.recv(16)
        except socket.timeout:
            return
        raw, length, data = struct.unpack('=IB3x8s', packet)
        assert length == 8 and raw & socket.CAN_EFF_FLAG
        identifier = raw & socket.CAN_EFF_MASK
        if (identifier, data) in self.discovery:
            self.send(*self.discovery[identifier, data])
            return
        op, axis = identifier >> 24, identifier & 255
        assert axis in range(1, 8), hex(identifier)
        self.counts[op, axis] += 1
        if op in (17, 18) and data[:2] == b'\x05\x70':
            if op == 18:
                self.modes[axis - 1] = data[4]
            self.send((op << 24) | (axis << 8), data[:4] + bytes([self.modes[axis - 1]]) + bytes(3))
        elif op == 17:
            assert data[:2] == b'\x19\x70'
            self.send(0x11000000 | (axis << 8), data[:4] + struct.pack('<f', self.positions[axis - 1]))
        elif op == 24:
            if data[6]:
                self.reporting.add(axis)
            else:
                self.reporting.discard(axis)
            self.status(axis)
        elif op == 1:
            # Slew the reported encoder toward the actual commanded target.
            index = axis - 1
            target = int.from_bytes(data[:2], 'big') * (25.14 / 65535) - 12.57
            delta = max(-0.01, min(0.01, target - self.positions[index]))
            self.positions[index] += delta
            effort = (((identifier >> 8) & 65535) / 32767.5 - 1) * TORQUE[index]
            self.status(axis, delta / 0.01, effort)
        elif op in (3, 4):
            self.status(axis)
        else:
            raise AssertionError(f'Unexpected motor request: {identifier:#x}')


def run_examples(root, board, discovery):
    commands = example_commands(root, 'linux')
    board.settimeout(0.005)
    cases = (
        ('discover_robots', 'PASS (10/10)', ''),
        ('motor_state_check', '[done] disconnected', ''),
        ('move_j_test', 'zero posture reached', '\n'),
        ('move_p_test', 'zero posture reached', '\n'),
        ('move_mit_test', 'zero posture reached', '\n'),
        ('gravity_float', 'FLOAT (gravity comp ON)', ''),
        ('gripper_test', 'target=+1.200', 'o\ns\nc\ns\n1.2\ns\nq\n'),
    )
    for key, expected, keys in cases:
        print('Virtual CAN example', key, flush=True)
        args = ['MILLY_CITEST' if arg == 'MILLY_ABCD' else arg for arg in commands[key]]
        robot = VirtualRobot(board, discovery)
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / 'output'
            with log.open('w') as output:
                process = subprocess.Popen(args, cwd=root, stdin=subprocess.PIPE, stdout=output,
                                           stderr=subprocess.STDOUT, text=True,
                                           env={**os.environ, 'PYTHONUNBUFFERED': '1'})
                try:
                    process.stdin.write(keys)
                    process.stdin.close()
                    deadline = time.monotonic() + 75
                    interrupt = key.startswith('move_') or key == 'gravity_float'
                    next_check = 0.0
                    while process.poll() is None:
                        robot.poll()
                        now = time.monotonic()
                        if now > deadline:
                            raise TimeoutError(key)
                        if interrupt and now >= next_check:
                            next_check = now + 0.1
                            if expected in log.read_text():
                                process.send_signal(signal.SIGINT)
                                interrupt = False
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
                    text = log.read_text()
                    print(text[-1000:], flush=True)
            assert process.returncode == 0 and expected in text, text
            assert 'ARM_FAULT' not in text and 'Traceback' not in text, text
            if key == 'motor_state_check':
                assert '[7] pos=' in text
            elif key != 'discover_robots':
                assert 'SDK shutdown completed' in text and all(
                    robot.counts[1, i] for i in range(1, 8)), (text, robot.counts)
            print(key, 'passed', sum(robot.counts.values()), 'motor frames', flush=True)
