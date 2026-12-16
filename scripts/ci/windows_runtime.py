"""Check Windows wheel imports on any host without loading a DLL or needing VS."""
import argparse
from pathlib import Path
import re
import struct
from zipfile import ZipFile

WINDOWS_ABIS = tuple(f'cp3{minor}' for minor in range(10, 15))
WINDOWS_WHEEL_TAG = f"{'.'.join(WINDOWS_ABIS)}-{'.'.join(WINDOWS_ABIS)}-win_amd64"
DEBUG_CRT = re.compile(
    r'(?:ucrtbased|(?:msvcp|msvcr|vcruntime|concrt|vcomp|vccorlib|vcamp|python)'
    r'\d+(?:_\w+)?d(?:_\w+)?|python\d+_d)\.dll', re.I)


def pe_imports(data):
    """Read the normal and delay-load import directories of an AMD64 PE32+ image."""
    def number(offset, fmt='<I'):
        return struct.unpack_from(fmt, data, offset)[0]

    pe = number(0x3c)
    opt = pe + 24
    if (data[:2] != b'MZ' or data[pe:pe+4] != b'PE\0\0'
            or number(pe+4, '<H') != 0x8664 or number(opt, '<H') != 0x20b):
        raise ValueError('expected a Windows x64 PE32+ binary')
    size = number(pe+20, '<H')
    directories = number(opt+108)
    if directories < 2 or size < 112 + 8*directories:
        raise ValueError('invalid PE data directories')
    sections = [struct.unpack_from('<III', data, opt+size+40*i+12)
                for i in range(number(pe+6, '<H'))]

    def offset(rva):
        for start, length, raw in sections:
            if start <= rva < start+length and raw+length <= len(data):
                return raw + rva-start
        raise ValueError(f'unmapped PE address {rva:#x}')

    for index, stride, name_field in ((1, 20, 12), (13, 32, 4)):
        if index >= directories:
            continue
        table, length = struct.unpack_from('<II', data, opt+112+8*index)
        if not table and not length:
            continue
        if not table or length < stride or length > len(data):
            raise ValueError('invalid PE import table')
        for delta in range(0, length-stride+1, stride):
            entry = offset(table+delta)
            if not any(data[entry:entry+stride]):
                break
            name = offset(number(entry+name_field))
            end = data.index(b'\0', name, name+1024)
            yield data[name:end].decode('ascii')
        else:
            raise ValueError('unterminated PE import table')


def check_wheels(wheels):
    errors = []
    checked = 0
    for path in sorted(wheels):
        with ZipFile(path) as wheel:
            members = [member for member in wheel.infolist()
                       if member.filename.lower().endswith(('.pyd', '.dll'))]
            if not members:
                errors.append(f'{path.name}: no Windows native modules')
            for member in members:
                name = member.filename
                checked += 1
                try:
                    imports = set(pe_imports(wheel.read(member)))
                except (ValueError, struct.error) as exc:
                    errors.append(f'{path.name}/{name}: malformed native module ({exc})')
                    continue
                forbidden = sorted(dep for dep in imports | {Path(name).name}
                                   if DEBUG_CRT.fullmatch(dep))
                if forbidden:
                    errors.append(f'{path.name}/{name}: {", ".join(forbidden)}')
    if not checked and not errors:
        raise ValueError('no Windows native modules to check')
    if errors:
        raise ValueError('Windows runtime audit failed. Rebuild affected modules in Release mode.\n'
                         + '\n'.join(errors))
    print(f'Checked {checked} Windows native modules for debug runtime dependencies.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheel_dir', type=Path)
    check_wheels(parser.parse_args().wheel_dir.glob('*.whl'))
