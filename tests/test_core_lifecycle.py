"""
Sandboxed lifecycle tests for src/core/uart_kernel_patch.sh (DKMS, modprobe.d, udev, updates/).
"""

import os
import subprocess

import pytest


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE_SCRIPT = os.path.join(ROOT_DIR, "src", "core", "uart_kernel_patch.sh")


def _make_mock_bin(mock_bin):
    mock_bin.mkdir(parents=True, exist_ok=True)
    for name in ("depmod", "udevadm", "dkms"):
        script = mock_bin / name
        script.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        script.chmod(0o755)

    rmmod = mock_bin / "rmmod"
    rmmod.write_text(
        "#!/usr/bin/env bash\n"
        'rm -rf "${LSP_ROOT_PREFIX}/sys/module/$1"\n'
        "exit 0\n",
        encoding="utf-8",
    )
    rmmod.chmod(0o755)

    modprobe = mock_bin / "modprobe"
    modprobe.write_text(
        "#!/usr/bin/env bash\n"
        'mod="$1"\n'
        'kver=$(uname -r)\n'
        'mkdir -p "${LSP_ROOT_PREFIX}/sys/module/${mod}/parameters"\n'
        'if ls "${LSP_ROOT_PREFIX}/lib/modules/${kver}/updates/serial-patcher/${mod}".ko* >/dev/null 2>&1; then\n'
        '  echo "Y" > "${LSP_ROOT_PREFIX}/sys/module/${mod}/parameters/disable_dtr_rts"\n'
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    modprobe.chmod(0o755)

    modinfo = mock_bin / "modinfo"
    modinfo.write_text(
        "#!/usr/bin/env bash\n"
        "if [ \"$1\" = \"-F\" ] && [ \"$2\" = \"filename\" ]; then\n"
        "  echo \"/lib/modules/$(uname -r)/kernel/drivers/usb/serial/$3.ko\"\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    modinfo.chmod(0o755)


def test_sandbox_toggle_and_modprobe_persistence(tmp_path):
    mock_bin = tmp_path / "mock_bin"
    _make_mock_bin(mock_bin)

    sysfs_param = tmp_path / "sys" / "module" / "cp210x" / "parameters" / "disable_dtr_rts"
    sysfs_param.parent.mkdir(parents=True)
    sysfs_param.write_text("N\n", encoding="utf-8")

    env = os.environ.copy()
    env["LSP_ROOT_PREFIX"] = str(tmp_path)
    env["PATH"] = f"{mock_bin}:{env.get('PATH', '')}"

    # Toggle ON -> writes Y to sysfs + creates /etc/modprobe.d/serial-patcher-cp210x.conf
    res_on = subprocess.run(
        ["bash", CORE_SCRIPT, "toggle", "cp210x", "1"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "PATCH ACTIVE" in res_on.stdout
    assert sysfs_param.read_text(encoding="utf-8").strip() == "Y"
    conf = tmp_path / "etc" / "modprobe.d" / "serial-patcher-cp210x.conf"
    assert conf.is_file()
    assert "options cp210x disable_dtr_rts=1" in conf.read_text(encoding="utf-8")

    # Toggle OFF -> writes N to sysfs + updates /etc/modprobe.d/serial-patcher-cp210x.conf
    res_off = subprocess.run(
        ["bash", CORE_SCRIPT, "toggle", "cp210x", "0"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "PATCH INACTIVE" in res_off.stdout
    assert sysfs_param.read_text(encoding="utf-8").strip() == "N"
    assert "options cp210x disable_dtr_rts=0" in conf.read_text(encoding="utf-8")


def test_sandbox_install_dkms_and_restore_cleanup(tmp_path):
    mock_bin = tmp_path / "mock_bin"
    _make_mock_bin(mock_bin)

    kver = os.uname().release
    work_dir = tmp_path / "work"
    build_dir = work_dir / "build"
    build_dir.mkdir(parents=True)
    (build_dir / "cp210x.c").write_text("/* patched cp210x */\n", encoding="utf-8")
    (build_dir / "cp210x.ko").write_bytes(b"FAKE_KO")

    sysfs_param = tmp_path / "sys" / "module" / "cp210x" / "parameters" / "disable_dtr_rts"
    sysfs_param.parent.mkdir(parents=True)
    sysfs_param.write_text("Y\n", encoding="utf-8")

    # Run install_module + cmd_restore directly by sourcing script functions in a subshell
    install_cmd = (
        f'source "{CORE_SCRIPT}" >/dev/null 2>&1 || true; '
        'set_module_info cp210x; '
        f'WORK_DIR="{work_dir}"; '
        'AUTO_CONFIRM=true; '
        'install_module'
    )
    # Instead of sourcing main() (which runs at bottom), invoke bash on a sliced script without trailing 'main "$@"'
    script_text = open(CORE_SCRIPT, "r", encoding="utf-8").read()
    lib_only = script_text.rsplit('main "$@"', 1)[0]
    lib_file = tmp_path / "core_lib.sh"
    lib_file.write_text(lib_only, encoding="utf-8")

    env = os.environ.copy()
    env["LSP_ROOT_PREFIX"] = str(tmp_path)
    env["PATH"] = f"{mock_bin}:{env.get('PATH', '')}"

    res_install = subprocess.run(
        [
            "bash",
            "-c",
            f'source "{lib_file}" && MODULE=cp210x && set_module_info && WORK_DIR="{work_dir}" && AUTO_CONFIRM=true && install_module',
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res_install.returncode == 0, res_install.stdout + "\n" + res_install.stderr

    ko_installed = tmp_path / "lib" / "modules" / kver / "updates" / "serial-patcher" / "cp210x.ko"
    dkms_conf = tmp_path / "usr" / "src" / "serial-patcher-cp210x-2.0" / "dkms.conf"
    modprobe_conf = tmp_path / "etc" / "modprobe.d" / "serial-patcher-cp210x.conf"
    udev_rule = tmp_path / "etc" / "udev" / "rules.d" / "99-serial-patcher.rules"

    assert ko_installed.is_file()
    assert dkms_conf.is_file()
    assert 'DEST_MODULE_LOCATION[0]="/updates/serial-patcher"' in dkms_conf.read_text(encoding="utf-8")
    assert modprobe_conf.is_file()
    assert udev_rule.is_file()

    # Now restore -> removes updates/ override, dkms source, modprobe.d, and udev rule
    res_restore = subprocess.run(
        [
            "bash",
            "-c",
            f'source "{lib_file}" && MODULE=cp210x && set_module_info && AUTO_CONFIRM=true && cmd_restore',
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "SYSTEM DEFAULT" in res_restore.stdout
    assert not ko_installed.exists()
    assert not dkms_conf.parent.exists()
    assert not modprobe_conf.exists()
    assert not udev_rule.exists()


def test_sandbox_status_command(tmp_path):
    sysfs_param = tmp_path / "sys" / "module" / "cp210x" / "parameters" / "disable_dtr_rts"
    sysfs_param.parent.mkdir(parents=True)
    sysfs_param.write_text("Y\n", encoding="utf-8")

    env = os.environ.copy()
    env["LSP_ROOT_PREFIX"] = str(tmp_path)

    res = subprocess.run(
        ["bash", CORE_SCRIPT, "status"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "DEEP PATCHED: disable_dtr_rts = ON" in res.stdout


def test_real_kernel_module_compile_if_headers_present(tmp_path):
    kver = os.uname().release
    kdir = f"/lib/modules/{kver}/build"
    if not os.path.isdir(kdir):
        pytest.skip(f"Kernel headers not installed at {kdir}")

    # Compile a minimal out-of-tree module using the exact PARAM_HEADER style
    c_src = tmp_path / "lsp_probe.c"
    c_src.write_text(
        '#include <linux/module.h>\n'
        '#include <linux/init.h>\n'
        'static bool disable_dtr_rts = true;\n'
        'module_param(disable_dtr_rts, bool, 0644);\n'
        'MODULE_LICENSE("GPL");\n'
        'static int __init lsp_init(void) { return 0; }\n'
        'static void __exit lsp_exit(void) {}\n'
        'module_init(lsp_init);\n'
        'module_exit(lsp_exit);\n',
        encoding="utf-8",
    )
    (tmp_path / "Makefile").write_text("obj-m := lsp_probe.o\n", encoding="utf-8")

    res = subprocess.run(
        ["make", "-C", kdir, f"M={tmp_path}", "modules"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, res.stderr
    assert (tmp_path / "lsp_probe.ko").is_file()
