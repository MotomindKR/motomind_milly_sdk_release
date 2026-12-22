#!/usr/bin/env python3
"""List Linux CAN interfaces from sysfs. No sockets, bus configuration or traffic."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
import time


@dataclass(frozen=True)
class Interface:
    name: str
    index: int
    driver: str
    bus: str
    port: str = ''
    usb_id: str = ''
    product: str = ''
    serial: str = ''

    def __str__(self):
        label = f'{self.name:<9} {self.bus:<9} {self.driver:<14}'
        if self.usb_id:
            label += (f' {self.usb_id} {self.product}  port={self.port}'
                      f'  serial={self.serial or "-"}')
        return label.rstrip()


def read(path):
    try:
        return path.read_text(errors='replace').strip()
    except OSError:  # Optional attribute or unplug during enumeration.
        return ''


def snapshot(root=Path('/sys/class/net')):
    result = {}
    for link in sorted(root.glob('*')):
        if read(link/'type') != '280':  # ARPHRD_CAN
            continue
        index = read(link/'ifindex')
        if not index.isdigit():
            continue
        device = (link/'device').resolve()
        driver = (device/'driver').resolve().name if (device/'driver').exists() else '-'
        bus = (device/'subsystem').resolve().name if (device/'subsystem').exists() else '-'
        args = (link.name, int(index), driver)
        for usb in (device, *device.parents):
            vendor, product = read(usb/'idVendor'), read(usb/'idProduct')
            if vendor and product:
                info = Interface(*args, 'USB', usb.name, f'{vendor}:{product}',
                                 read(usb/'product'), read(usb/'serial'))
                break
        else:
            info = Interface(*args, bus)
        if read(link/'ifindex') == index:
            result[link.name] = info
    return result


def changes(before, after):
    for prefix, current, other in [('-', before, after), ('+', after, before)]:
        for name, info in current.items():
            if info != other.get(name):
                yield f'{prefix} {info}'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--watch', action='store_true', help='Print plug/unplug changes until Ctrl+C')
    group.add_argument('--usb-serial', help='Print the interface only if exactly one matches')
    args = parser.parse_args()
    devices = snapshot()
    if args.usb_serial is not None:
        matches = [d.name for d in devices.values() if d.serial and d.serial == args.usb_serial]
        if len(matches) != 1:
            print('Expected one USB CAN interface, found: ' + (', '.join(matches) or 'none'),
                  file=sys.stderr)
            return 1
        print(matches[0])
        return 0
    print('CAN       BUS       DRIVER         USB ID    PRODUCT / PORT / SERIAL')
    for device in devices.values():
        print(device)
    if not devices:
        print('No CAN interfaces found.')
    if args.watch:
        print('Watching for changes (+ added, - removed). Ctrl+C to stop.', flush=True)
        try:
            while True:
                time.sleep(0.25)
                current = snapshot()
                for line in changes(devices, current):
                    print(line, flush=True)
                devices = current
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
