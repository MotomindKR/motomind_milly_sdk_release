"""A virtual seven-axis teaching device behind a real pseudo-terminal serial port."""
from contextlib import contextmanager
import os
import select
import sys
import threading

from dynamixel_sdk import PacketHandler


@contextmanager
def teaching_device(monkeypatch):
    """Yield (port path, state). pyserial and the DXL SDK open the port unmodified."""
    if sys.platform == 'darwin':
        # Darwin PTYs lack the physical USB driver's custom-baud ioctl.
        from serial.serialposix import Serial
        monkeypatch.setattr(Serial, '_set_special_baudrate', lambda self, rate: None)
    master, slave = os.openpty()
    path = os.ttyname(slave)
    stop = threading.Event()
    state = {'silent': False, 'error': 0, 'seen': [], 'position': 2048,
             'silent_ids': set(), 'errors': {}, 'sync_requests': [],
             'readback_overrides': {}, 'writes': [],
             'registers': {64: 0, 38: 1750, 11: 3, 84: 0, 102: 0, 116: 2048}}
    packet = PacketHandler(2.0)

    def serve():
        buffer = bytearray()
        while not stop.is_set():
            if not select.select([master], [], [], .02)[0]:
                continue
            buffer.extend(os.read(master, 4096))
            while len(buffer) >= 7:
                count = int.from_bytes(buffer[5:7], 'little') + 7
                if len(buffer) < count:
                    break
                request = bytes(buffer[:count])
                del buffer[:count]
                mid, instruction = request[4], request[7]
                state['seen'].append(instruction)
                if state['silent']:
                    continue
                if instruction == 1:
                    data = [0xA6 if mid == 46 else 0xB0, 0x04, 53]  # 1190 gripper, 1200 arm
                elif instruction in (2, 0x82):
                    addr = int.from_bytes(request[8:10], 'little')
                    size = int.from_bytes(request[10:12], 'little')
                    value = state['position'] if addr == 132 else state['registers'].get(addr, 0)
                    value = state['readback_overrides'].get((mid, addr), value)
                    data = list((value & ((1 << (size*8))-1)).to_bytes(size, 'little'))
                elif instruction == 3:
                    addr = int.from_bytes(request[8:10], 'little')
                    state['registers'][addr] = int.from_bytes(request[10:-2], 'little')
                    state['writes'].append((mid, addr, state['registers'][addr]))
                    data = []
                else:
                    raise AssertionError(f'unexpected instruction {instruction}')
                response_ids = request[12:-2] if instruction == 0x82 else [mid]
                if instruction == 0x82:
                    state['sync_requests'].append((mid, addr, size, tuple(response_ids)))
                for response_id in response_ids:
                    if response_id in state['silent_ids']:
                        continue
                    length = len(data)+4
                    response = [255, 255, 253, 0, response_id, length & 255, length >> 8,
                                0x55, state['errors'].get(response_id, state['error']), *data, 0, 0]
                    crc = packet.updateCRC(0, response, len(response)-2)
                    response[-2:] = [crc & 255, crc >> 8]
                    os.write(master, bytes(response))

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield path, state
    finally:
        stop.set()
        thread.join(1)
        os.close(master)
        os.close(slave)
