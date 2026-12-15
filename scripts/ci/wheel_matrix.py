#!/usr/bin/env python3
"""Select the PR test jobs from the verified release wheel inventory."""
import json
from pathlib import Path


def wheel_matrix(manifest):
    version = tuple(int(part) for part in manifest['sdk_version'].split('.'))
    wheels = manifest['wheels']
    supported_pythons = ('3.10', '3.11', '3.12', '3.13', '3.14')
    linux_pythons = supported_pythons if version >= (1, 3, 0) else supported_pythons[:3]
    jobs = [
        {'runner': runner, 'arch': 'x64', 'python': python}
        for runner in ('ubuntu-22.04', 'ubuntu-24.04')
        for python in linux_pythons
    ]
    for minimum, folder, runner, arch in (
        ((1, 2, 0), 'windows_x86_64', 'windows-2022', 'x64'),
        ((1, 3, 0), 'macos_arm64', 'macos-15', 'arm64'),
    ):
        present = any(path.startswith(f'dist/{folder}/') for path in wheels)
        # Required jobs must still run if their artifacts are missing. Their
        # install step fails while jobs for other platforms can validate.
        if version >= minimum or present:
            jobs.extend({'runner': runner, 'arch': arch, 'python': python}
                        for python in supported_pythons)
    return {'include': jobs}


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root/'.github/release_manifest.json').read_text(encoding='utf-8'))
    print(json.dumps(wheel_matrix(manifest), separators=(',', ':')))
