"""Drive the installed CLI and DXL packet codec without opening a physical serial port."""
from importlib import import_module
import os
import shutil
import sys

from dynamixel_sdk import PacketHandler
import pytest
import serial

from documented_cli import ROOT, example_commands


IDS = tuple(range(40, 47))
PORTS = {'linux': '/dev/serial/by-id/teaching-test', 'darwin': '/dev/cu.usbserial-test',
         'win32': 'COM12'}


@pytest.mark.parametrize('failure', ['none', 'missing', 'model', 'position'])
def test_teaching_port(monkeypatch, capsys, failure):
    port = PORTS[sys.platform]
    codec = PacketHandler(2.0)
    connections, requests = [], []

    class Adapter:
        def __init__(self, port, baudrate, **kwargs):
            self.closed = False
            self.baudrate = baudrate
            self.buffer = bytearray()
            connections.append((port, self))

        def close(self):
            self.closed = True

        def reset_input_buffer(self):
            self.buffer.clear()

        def read(self, size):
            data = self.buffer[:size]
            del self.buffer[:size]
            return bytes(data)

        def reply(self, mid, params):
            packet = [255, 255, 253, 0, mid, 4 + len(params), 0, 0x55, 0, *params]
            self.buffer.extend(packet)
            self.buffer.extend(codec.updateCRC(0, packet, len(packet)).to_bytes(2, 'little'))

        def write(self, data):
            packet = bytes(data)
            requests.append(packet)
            mid, instruction = packet[4], packet[7]
            if instruction == 1:
                if failure != 'missing' or mid != 43:
                    model = 1190 if mid == 46 and failure != 'model' else 1200
                    self.reply(mid, [model & 255, model >> 8, 53])
            elif instruction == 0x82:
                for axis in packet[12:-2]:
                    if failure != 'position' or axis != 46:
                        self.reply(axis, [0, 8, 0, 0])
            return len(packet)

    monkeypatch.setattr(serial, 'Serial', Adapter)
    _, flag, module, port_arg, placeholder = example_commands(ROOT, sys.platform)['port_check']
    assert (flag, port_arg, placeholder) == ('-m', '--port', 'PORT')
    result = import_module(module).main([port_arg, port])
    out, err = capsys.readouterr()
    assert connections and all(name == port and dev.closed for name, dev in connections)
    assert connections[-1][1].baudrate == 1_000_000
    expected = [(mid, 1, b'') for mid in (IDS[:4] if failure == 'missing' else IDS)]
    if failure in ('none', 'position'):
        expected.append((254, 0x82, bytes([132, 0, 4, 0, *IDS])))
    assert [(p[4], p[7], p[8:-2]) for p in requests] == expected, err
    for p in requests:
        assert codec.updateCRC(0, list(p), len(p) - 2) == int.from_bytes(p[-2:], 'little')
    if failure == 'none':
        assert result == 0 and 'DXL 7/7 OK' in out and port in out and not err
    else:
        assert result == 1 and '7/7' not in out and port in err
        assert ('DXL 43' if failure == 'missing' else 'DXL 46') in err


@pytest.mark.skipif(sys.platform == 'win32', reason='Windows has no pseudo-terminal serial port')
def test_teaching_programs_over_a_real_serial_port(tmp_path, monkeypatch, capsys):
    """pyserial and the DXL SDK run unmodified. Only the motors are virtual."""
    from test_readme_examples import EXAMPLES, load_example
    from virtual_teaching import teaching_device

    with teaching_device(monkeypatch) as (port, state):
        assert import_module('motomind_teaching.check_port').main(['--port', port]) == 0
        assert f'DXL 7/7 OK on {port}' in capsys.readouterr().out
        assert not state['writes']  # the port check never changes a motor
        # A real terminal: check the live angles, then press Enter.
        terminal, keyboard = os.openpty()
        with open(keyboard, encoding='utf-8') as stdin:
            monkeypatch.setattr(sys, 'stdin', stdin)
            os.write(terminal, b'\n')
            profile = shutil.copy2(EXAMPLES/'configs/teleoperation_tool_setting_example.json', tmp_path/'mine.json')
            example = load_example('dxl_only', monkeypatch, '--port', port, '--duration', '0.5',
                                   '--profile', str(profile), '--rate-hz', '50')
            result = example.main()
        os.close(terminal)
        output = capsys.readouterr().out
        assert result == 0 and 'joint_1     +0.000' in output and 'DXL torque OFF' in output, output
        torque = [value for _, address, value in state['writes'] if address == 64]
        assert 1 in torque and torque[-1] == 0
