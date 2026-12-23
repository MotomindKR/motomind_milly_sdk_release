"""Real Linux SocketCAN smoke inside a disposable, network-isolated environment."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys

from motomind_milly import _core, profile
from virtual_feedback import check_motor_feedback


POSITIONS = {i: (-1 if i in (2, 3) else 1) * 0.0625 * i for i in range(1, 8)}
FRAME = struct.Struct('=IB3x8s')
# A board emulator with fixed protocol bytes, independent of the SDK encoder.
DISCOVERY = (
    (0x0180A5FD, b'\x80\0\x80' + bytes(5), 0x0200FDA5, bytes(8)),
    (0x1A00A5FD, b'\x05' + bytes(7), 0x1A05FDA5, b'MILLY_CI'),
    (0x1A00A5FD, b'\x06' + bytes(7), 0x1A06FDA5, b'TEST' + bytes(4)),
)


def pack(identifier, payload):
    return FRAME.pack(identifier | socket.CAN_EFF_FLAG, 8, payload)


def exchange(board, request, data, response, payload):
    received = FRAME.unpack(board.recv(FRAME.size))
    assert received == (request | socket.CAN_EFF_FLAG, 8, data), received
    board.send(pack(response, payload))


def check_discovery(root, board, change_id):
    def respond():
        for turn in range(10):
            for request, data, response, payload in DISCOVERY:
                if change_id and turn == 3 and data[0] == 6:
                    payload = b'OTHER' + bytes(3)
                exchange(board, request, data, response, payload)

    with ThreadPoolExecutor(max_workers=1) as executor:
        task = executor.submit(respond)
        result = subprocess.run(
            [sys.executable, 'examples/python/discover_robots.py', '--interface', 'vcan0'],
            cwd=root, capture_output=True, text=True, timeout=20)
        task.result()
    expected = 'FAIL (9/10)' if change_id else 'PASS (10/10)'
    assert result.returncode == int(change_id) and expected in result.stdout, (result.stdout, result.stderr)
    assert ('Product ID mismatch' if change_id else 'MILLY_CITEST') in result.stdout
    print('vcan discovery matched expected result', expected)


def check_motor_reads(manager, board):
    # Two endpoints carry requests even when native TX loopback is disabled.
    def respond():
        for i in range(1, 8):
            request = struct.pack('<H6x', 0x7019)
            exchange(board, 0x11000000 | i, request, 0x11000000 | (i << 8),
                     request[:4] + struct.pack('<f', POSITIONS[i]))

    with ThreadPoolExecutor(max_workers=1) as executor:
        task = executor.submit(respond)
        actual = manager.refresh_feedback(100, 1)
        task.result()
    assert {i: status.position for i, status in actual.items()} == POSITIONS
    print('vxcan native request/reply: 7/7')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--examples', action='store_true', help='Run the documented robot CLI programs')
    args = parser.parse_args()
    links = json.loads(subprocess.check_output(['ip', '-j', '-d', 'link', 'show']))
    kinds = {link['ifname']: link.get('linkinfo', {}).get('info_kind')
             for link in links if link['ifname'] != 'lo'}
    if kinds != {'vcan0': 'vcan', 'can0': 'vxcan', 'peer0': 'vxcan'}:
        raise SystemExit(f'Expected only isolated vcan0 and can0/peer0 vxcan pair, got {kinds}')
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as board:
        board.settimeout(5)
        board.bind(('vcan0',))
        check_discovery(args.root, board, False)
        check_discovery(args.root, board, True)
    config, _ = profile.load_robot_profile('MILLY_CI')
    assert [b.config.interface_name for b in config.buses] == ['can0']
    with socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW) as board:
        board.settimeout(2)
        board.bind(('peer0',))
        manager = _core.make_motor_manager(config)
        assert manager.open()
        try:
            check_motor_reads(manager, board)
            check_motor_feedback(manager, lambda frame: board.send(pack(frame.id, bytes(frame.data))))
        finally:
            manager.close()
        print('vxcan motor states, missing gripper, injected fault and recovery OK')
        if args.examples:
            from virtual_robot import run_examples
            run_examples(args.root, board, DISCOVERY)


if __name__ == '__main__':
    main()
