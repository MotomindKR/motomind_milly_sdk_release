#!/usr/bin/env python3
"""Select the PR test jobs from the verified release wheel inventory."""
import argparse
import json
from pathlib import Path


UBUNTU_RELEASES = {
    '22.04': '3.10',
    '24.04': '3.12',
}


def wheel_matrix(manifest):
    version = tuple(int(part) for part in manifest['sdk_version'].split('.'))
    wheels = manifest['wheels']
    supported_pythons = ('3.10', '3.11', '3.12', '3.13', '3.14')
    linux_pythons = supported_pythons if version >= (1, 3, 0) else supported_pythons[:3]
    linux_arches = [('x64', '', linux_pythons)]
    if version >= (1, 4, 0) or any(path.startswith('dist/linux_aarch64/') for path in wheels):
        linux_arches.append(('arm64', '-arm', supported_pythons))
    jobs = [
        {'runner': f'ubuntu-{ubuntu}{suffix}', 'arch': arch, 'python': python,
         'ubuntu': ubuntu, 'distro_python': distro_python}
        for arch, suffix, pythons in linux_arches
        for ubuntu, distro_python in UBUNTU_RELEASES.items()
        for python in pythons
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


def linux_user_install_matrix(matrix):
    return {'include': [
        {'runner': job['runner'], 'arch': job['arch'], 'ubuntu': job['ubuntu']}
        for job in matrix['include']
        if job['python'] == job.get('distro_python')
    ]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--github-output', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root/'.github/release_manifest.json').read_text(encoding='utf-8'))
    wheels = wheel_matrix(manifest)
    wheel_json = json.dumps(wheels, separators=(',', ':'))
    if args.github_output:
        print(f'wheels={wheel_json}')
        print('linux_user_install=' + json.dumps(linux_user_install_matrix(wheels), separators=(',', ':')))
    else:
        print(wheel_json)
