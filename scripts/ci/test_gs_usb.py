"""Exercise the JetPack installer with synthetic sysfs and no real system writes."""

import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest


pytestmark = pytest.mark.skipif(
    sys.platform not in ("linux", "darwin") or shutil.which("bash") is None,
    reason="requires Bash on Linux or macOS",
)
SCRIPT = Path(__file__).resolve().parents[1] / "setup_gs_usb.sh"
RELEASE = "5.15.185-tegra"
VERMAGIC = f"{RELEASE} SMP preempt mod_unload modversions aarch64\n"
SOURCE = b"/* substitute source for the test build */\n"

FAKE_COMMAND = """
import os
from pathlib import Path
import sys

command, *args = sys.argv[1:]
root = Path(os.environ["TEST_ROOT"])
release = os.environ["TEST_RELEASE"]
modules = root / "lib/modules" / release
index = root / "index"
active = root / "sys/module/gs_usb"

def record(action):
    with (root / "actions").open("a") as events:
        print(action, file=events)

if command == "uname":
    print({"-s": os.environ["TEST_OS"], "-m": os.environ["TEST_ARCH"], "-r": release}[args[0]])
elif command == "modinfo":
    if args == ["-k", release, "-n", "gs_usb"]:
        if not index.exists():
            sys.exit(1)
        print(index.read_text())
    else:
        assert args[:2] == ["-F", "vermagic"]
        print(Path(args[2]).read_text().strip())
elif command == "make":
    assert args[0] == "-C" and Path(args[1]) == modules / "build"
    assert args[2].startswith("M=") and args[3:] == ["modules"]
    build_dir = Path(args[2][2:])
    assert modules not in build_dir.parents
    assert (build_dir / "gs_usb.c").read_bytes() == (root / "source").read_bytes()
    assert "gs_usb.o" in (build_dir / "Makefile").read_text()
    record(f"build {build_dir}")
    (build_dir / "gs_usb.ko").write_text(os.environ["TEST_BUILD_VERMAGIC"])
elif command == "sudo":
    record("sudo " + args[0])
    if args[0] == "bash":
        assert args[-3:-1] == [str(modules), str(root / "sys")]
        if os.environ.get("TEST_RACING_VERMAGIC"):
            target = modules / "updates/gs_usb.ko"
            target.parent.mkdir()
            target.write_text(os.environ["TEST_RACING_VERMAGIC"])
    else:
        assert args[0] in ("depmod", "modprobe")
    os.environ["TEST_EUID"] = "0"
    os.execvp(args[0], args)
elif command == "flock":
    assert args == ["-x", "9"]
    assert os.fstat(9)
elif command == "ln":
    assert args[:2] == ["-T", "--"]
    os.link(args[2], args[3])
elif command == "depmod":
    assert args == ["-a", release]
    record("depmod")
    paths = sorted(modules.rglob("gs_usb.ko"))
    if paths:
        index.write_text(str(paths[0]))
    else:
        index.unlink(missing_ok=True)
elif command == "modprobe":
    assert args == ["gs_usb"]
    record("modprobe")
    if os.environ.get("TEST_LOAD_FAIL"):
        sys.exit(1)
    assert index.is_file()
    active.mkdir(parents=True, exist_ok=True)
else:
    raise AssertionError(command)
"""

FAKE_DOWNLOAD = """
import io
import os
from pathlib import Path
import urllib.request

def urlopen(url, timeout):
    assert url.startswith("https://") and url.endswith("/gs_usb.c")
    assert timeout > 0
    root = Path(os.environ["TEST_ROOT"])
    with (root / "actions").open("a") as events:
        print("download", file=events)
    source = (root / "source").read_bytes()
    if os.environ.get("TEST_BAD_DOWNLOAD"):
        source += b"corruption"
    return io.BytesIO(source)

urllib.request.urlopen = urlopen
"""


@pytest.fixture
def jetson(tmp_path):
    root = tmp_path / "jetson"
    sysfs = root / "sys"
    modules = root / "lib/modules" / RELEASE
    headers = modules / "build"
    l4t = root / "nv_tegra_release"
    compatible = sysfs / "firmware/devicetree/base/compatible"
    adapter = sysfs / "bus/usb/devices/2-4"
    for directory in (headers / "include/config", headers / "include/generated", compatible.parent, adapter):
        directory.mkdir(parents=True)
    l4t.write_text("# R36 (release), REVISION: 4.4\n")
    compatible.write_bytes(b"nvidia,p3737-0000+p3701-0000\0nvidia,tegra234\0")
    (adapter / "idVendor").write_text("1d50\n")
    (adapter / "idProduct").write_text("606f\n")
    (headers / "include/config/kernel.release").write_text(RELEASE + "\n")
    for header in ("include/config/auto.conf", "include/generated/autoconf.h", "Module.symvers"):
        (headers / header).touch()

    script = tmp_path / SCRIPT.name
    source = SCRIPT.read_text()
    paths = {
        "sysfs=/sys": f"sysfs={shlex.quote(str(sysfs))}",
        "l4t_release=/etc/nv_tegra_release": f"l4t_release={shlex.quote(str(l4t))}",
        'modules_dir="/lib/modules/$release"': f'modules_dir={shlex.quote(str(modules.parent))}/"$release"',
    }
    for original, replacement in paths.items():
        assert source.count(original + "\n") == 1
        source = source.replace(original + "\n", replacement + "\n")
    source = re.sub(r"\bEUID\b", "${TEST_EUID:-1000}", source)
    source, replacements = re.subn(
        r"^expected = '[a-f0-9]{64}'$", f"expected = '{hashlib.sha256(SOURCE).hexdigest()}'",
        source, flags=re.MULTILINE,
    )
    assert replacements == 1
    script.write_text(source)
    (root / "source").write_bytes(SOURCE)

    tools = tmp_path / "bin"
    tools.mkdir()
    fake = tools / "fake.py"
    fake.write_text(FAKE_COMMAND)
    (tools / "sitecustomize.py").write_text(FAKE_DOWNLOAD)
    for name in ("uname", "make", "gcc", "modinfo", "modprobe", "depmod", "sudo", "flock", "ln"):
        tool = tools / name
        tool.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(fake))} {name} \"$@\"\n")
        tool.chmod(0o755)
    (tools / "python3").symlink_to(sys.executable)

    env = {
        "PATH": str(tools) + os.pathsep + os.defpath,
        "PYTHONPATH": str(tools),
        "TEST_ROOT": str(root),
        "TEST_OS": "Linux",
        "TEST_ARCH": "aarch64",
        "TEST_RELEASE": RELEASE,
        "TEST_BUILD_VERMAGIC": VERMAGIC,
    }
    events = root / "actions"
    active = sysfs / "module/gs_usb"

    def run(*args, **environment):
        return subprocess.run(
            ["bash", str(script), *args], env=env | environment, text=True, capture_output=True, timeout=30,
        )

    def actions():
        return events.read_text().splitlines() if events.exists() else []

    def add_module(vermagic=VERMAGIC, *, indexed=True):
        module = modules / "kernel/drivers/net/can/usb/gs_usb.ko"
        module.parent.mkdir(parents=True)
        module.write_text(vermagic)
        if indexed:
            (root / "index").write_text(str(module))
        return module

    return SimpleNamespace(
        run=run, actions=actions, add_module=add_module, active=active, l4t=l4t, compatible=compatible,
        adapter=adapter, headers=headers, modules=modules, target=modules / "updates/gs_usb.ko",
    )


@pytest.mark.parametrize(
    ("environment", "missing", "reason"),
    [
        ({"TEST_OS": "Darwin"}, None, "Linux ARM64"),
        ({"TEST_ARCH": "x86_64"}, None, "Linux ARM64"),
        ({"TEST_RELEASE": "5.15.0-generic"}, None, "5.15-tegra"),
        ({}, "l4t", "L4T R36"),
        ({}, "compatible", "Jetson device tree"),
        ({}, "adapter", "1d50:606f"),
    ],
)
def test_unsupported_environment(jetson, environment, missing, reason):
    if missing == "adapter":
        (jetson.adapter / "idProduct").write_text("0000\n")
    elif missing:
        getattr(jetson, missing).unlink()
    result = jetson.run(**environment)
    assert result.returncode == 0
    assert reason in result.stdout
    assert jetson.actions() == []


@pytest.mark.parametrize("driver", ["active", "builtin"])
def test_existing_active_or_builtin(jetson, driver):
    if driver == "active":
        jetson.active.mkdir(parents=True)
    else:
        (jetson.modules / "modules.builtin").write_text("kernel/drivers/net/can/usb/gs_usb.ko\n")
    assert jetson.run().returncode == 0
    assert jetson.actions() == []
    assert not jetson.target.exists()


@pytest.mark.parametrize("indexed", [True, False])
def test_existing_inactive_driver_is_loaded_once(jetson, indexed):
    module = jetson.add_module(indexed=indexed)
    assert jetson.run().returncode == 0
    actions = ["sudo modprobe", "modprobe"]
    if not indexed:
        actions = ["sudo depmod", "depmod", *actions]
    assert jetson.actions() == actions
    assert jetson.run().returncode == 0
    assert jetson.actions() == actions
    assert module.read_text() == VERMAGIC
    assert not jetson.target.exists()


def test_incompatible_existing_driver_is_preserved(jetson):
    module = jetson.add_module("5.15.148-tegra SMP\n")
    result = jetson.run()
    assert result.returncode != 0
    assert "vermagic" in result.stderr and RELEASE in result.stderr
    assert jetson.actions() == []
    assert module.read_text() == "5.15.148-tegra SMP\n"
    assert not jetson.target.exists()


@pytest.mark.parametrize("problem", ["missing", "mismatched"])
def test_missing_or_mismatched_headers_stop_before_download(jetson, problem):
    if problem == "missing":
        (jetson.headers / "Module.symvers").unlink()
    else:
        (jetson.headers / "include/config/kernel.release").write_text("5.15.148-tegra\n")
    result = jetson.run()
    assert result.returncode != 0
    assert RELEASE in result.stderr
    assert jetson.actions() == []


def test_bad_checksum_stops_before_build(jetson):
    result = jetson.run(TEST_BAD_DOWNLOAD="1")
    assert result.returncode != 0
    assert "SHA-256" in result.stderr
    assert jetson.actions() == ["download"]
    assert not jetson.target.exists()


def assert_build_occurred(jetson):
    download, build, *later = jetson.actions()
    assert download == "download"
    assert build.startswith("build ")
    assert not Path(build.removeprefix("build ")).exists()
    return later


def test_build_only_can_verify_with_a_loaded_driver_and_no_adapter(jetson):
    jetson.active.mkdir(parents=True)
    shutil.rmtree(jetson.adapter)
    result = jetson.run("--build-only")
    assert result.returncode == 0, result.stderr
    assert "Built and verified" in result.stdout
    assert assert_build_occurred(jetson) == []
    assert not jetson.target.exists()


def test_incompatible_build_stops_before_install(jetson):
    result = jetson.run(TEST_BUILD_VERMAGIC="5.15.148-tegra SMP\n")
    assert result.returncode != 0
    assert "vermagic" in result.stderr
    assert assert_build_occurred(jetson) == []
    assert not jetson.target.exists()


def test_new_driver_build_install_and_rerun(jetson):
    result = jetson.run()
    assert result.returncode == 0, result.stderr
    actions = ["sudo bash", "depmod", "modprobe"]
    assert assert_build_occurred(jetson) == actions
    assert jetson.target.read_text() == VERMAGIC
    assert jetson.active.is_dir()
    assert list(jetson.target.parent.iterdir()) == [jetson.target]
    assert jetson.run().returncode == 0
    assert assert_build_occurred(jetson) == actions


def test_load_failure_rolls_back_new_module_and_allows_retry(jetson):
    result = jetson.run(TEST_LOAD_FAIL="1")
    assert result.returncode != 0
    assert "Cannot load gs_usb" in result.stderr
    assert assert_build_occurred(jetson) == ["sudo bash", "depmod", "modprobe", "depmod"]
    assert list(jetson.target.parent.iterdir()) == []
    assert not jetson.active.exists()
    result = jetson.run()
    assert result.returncode == 0, result.stderr
    assert jetson.target.read_text() == VERMAGIC


def test_concurrently_installed_driver_is_preserved(jetson):
    vermagic = "5.15.148-tegra SMP\n"
    result = jetson.run(TEST_RACING_VERMAGIC=vermagic)
    assert result.returncode != 0
    assert "vermagic" in result.stderr
    assert assert_build_occurred(jetson) == ["sudo bash"]
    assert jetson.target.read_text() == vermagic
