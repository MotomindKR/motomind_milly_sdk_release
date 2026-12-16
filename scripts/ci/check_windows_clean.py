#!/usr/bin/env python3
"""Smoke-test a release archive in a fresh Windows Server Core Python container."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
from urllib.request import urlopen

from windows_runtime import DEBUG_CRT

IMAGE = 'python:3.14-windowsservercore-ltsc2022'
REDIST_URL = 'https://aka.ms/vs/17/release/vc_redist.x64.exe'
REDIST_NAME = 'vc_redist.x64.exe'


def sha256_digest(path):
    # hashlib.file_digest is unavailable on the supported CPython 3.10 host.
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def check_digest(path, expected):
    digest = sha256_digest(path)
    if digest != expected.lower():
        raise SystemExit(f'SHA-256 mismatch: {path}')
    print(f'SHA-256 {digest}  {path.name}', flush=True)


def verify_microsoft_signature(installer, system32):
    command = r"""
$ErrorActionPreference = 'Stop'
Import-Module Microsoft.PowerShell.Security
$signature = Get-AuthenticodeSignature -LiteralPath $env:MILLY_SMOKE_VC_REDIST
if ($signature.Status -ne 'Valid' -or
    $signature.SignerCertificate.Subject -notmatch '(^|,\s*)O=Microsoft Corporation(,|$)') {
    throw "Expected a valid Microsoft Authenticode signature, got $($signature.Status)"
}
Write-Output "Verified Microsoft Authenticode signature"
"""
    powershell = system32 / 'WindowsPowerShell/v1.0/powershell.exe'
    # A parent pwsh can export modules built for PowerShell 7 to Windows PowerShell 5.1.
    env = os.environ.copy()
    env['PSModulePath'] = str(powershell.parent / 'Modules')
    env['MILLY_SMOKE_VC_REDIST'] = str(installer)
    subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', command],
                   env=env, check=True, timeout=120)


def install_runtime(installer, expected, system32):
    required = tuple(system32 / name for name in ('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll'))
    if not all(path.is_file() for path in required):
        check_digest(installer, expected)
        result = subprocess.run([str(installer), '/install', '/quiet', '/norestart'], timeout=300)
        if result.returncode not in (0, 3010):
            result.check_returncode()
    if not all(path.is_file() for path in required):
        raise SystemExit('Microsoft Visual C++ x64 Release runtime DLLs are missing')
    print('Microsoft Visual C++ x64 Release runtime available', flush=True)


def smoke(archive, redist_sha256):
    if (sys.platform != 'win32' or sysconfig.get_platform() != 'win-amd64'
            or sys.version_info[:2] != (3, 14) or sys.prefix != sys.base_prefix):
        raise SystemExit('Expected Windows x64 with standard Python 3.14')
    print(sys.version, sysconfig.get_platform(), flush=True)
    with tempfile.TemporaryDirectory(prefix='milly-clean-windows-') as directory:
        work = Path(directory)
        system32 = Path(os.environ['SystemRoot']) / 'System32'
        install_runtime(archive.with_name(REDIST_NAME), redist_sha256, system32)
        debug_dlls = sorted(path for folder in (system32, Path(sys.executable).parent)
                            for path in folder.glob('*.dll') if DEBUG_CRT.fullmatch(path.name))
        if debug_dlls:
            raise SystemExit(f'Debug CRT present in clean Windows runtime: {debug_dlls}')
        print('No debug CRT in System32 or the Python installation', flush=True)
        with tarfile.open(archive, 'r:gz') as bundle:
            bundle.extractall(work, filter='data')
        root = work / archive.name.removesuffix('.tar.gz')
        env = {**os.environ, 'PYTHONUTF8': '1', 'PIP_CONFIG_FILE': os.devnull,
               'PIP_NO_CACHE_DIR': '1', 'PIP_DISABLE_PIP_VERSION_CHECK': '1'}
        subprocess.run([sys.executable, 'scripts/ci/check_user_install.py', '--quick'],
                       cwd=root, env=env, check=True)


def run_in_container(archive, expected, isolation):
    os_type = subprocess.check_output(['docker', 'info', '--format', '{{.OSType}}'], text=True).strip()
    if os_type != 'windows':
        raise SystemExit('Docker must be running Windows containers')
    with tempfile.TemporaryDirectory(prefix='milly-windows-input-') as directory:
        source = Path(directory)
        script = Path(__file__).resolve()
        shutil.copyfile(script, source / script.name)
        shutil.copyfile(script.with_name('windows_runtime.py'), source / 'windows_runtime.py')
        shutil.copyfile(archive, source / archive.name)
        installer = source / REDIST_NAME
        with urlopen(REDIST_URL, timeout=60) as response, installer.open('wb') as stream:
            shutil.copyfileobj(response, stream)
        verify_microsoft_signature(installer, Path(os.environ['SystemRoot']) / 'System32')
        redist_sha256 = sha256_digest(installer)
        target = r'C:\release-input'
        subprocess.run([
            'docker', 'run', '--rm', '--pull=always', f'--isolation={isolation}',
            '--mount', f'type=bind,source={source},target={target},readonly',
            IMAGE, 'python', f'{target}\\{script.name}', f'{target}\\{archive.name}',
            '--sha256', expected, '--redist-sha256', redist_sha256, '--inside-container',
        ], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--sha256', required=True, help='SHA-256 of the exact release archive')
    parser.add_argument('--isolation', choices=('process', 'hyperv'), default='process')
    parser.add_argument('--inside-container', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--redist-sha256', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not re.fullmatch(r'motomind-milly-sdk-\d+\.\d+\.\d+\.tar\.gz', args.archive.name):
        parser.error('expected a motomind-milly-sdk-<version>.tar.gz filename')
    if not re.fullmatch(r'[0-9a-fA-F]{64}', args.sha256):
        parser.error('expected a 64-character SHA-256 digest')
    if args.inside_container and not re.fullmatch(r'[0-9a-fA-F]{64}', args.redist_sha256 or ''):
        parser.error('--inside-container requires a 64-character --redist-sha256 digest')
    archive = args.archive.resolve()
    check_digest(archive, args.sha256)
    if args.inside_container:
        smoke(archive, args.redist_sha256)
    else:
        run_in_container(archive, args.sha256, args.isolation)


if __name__ == '__main__':
    main()
