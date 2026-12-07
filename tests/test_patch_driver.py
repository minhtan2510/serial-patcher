"""
Unit tests for src/core/patch_driver.py across all 5 supported USB-serial chipsets.
"""

from pathlib import Path
import subprocess
import sys

import pytest

import patch_driver


CP210X_SAMPLE = """
#include <linux/usb/serial.h>

static int cp210x_open(struct tty_struct *tty, struct usb_serial_port *port)
{
\tint result;
\tresult = cp210x_write_u16_reg(port, CP210X_IFC_ENABLE, UART_ENABLE);
\tif (result) {
\t\tdev_err(&port->dev, "%s - Unable to enable UART\\n", __func__);
\t\treturn result;
\t}
\treturn 0;
}

static int cp210x_tiocmset_port(struct usb_serial_port *port,
\tunsigned int set, unsigned int clear)
{
\tu16 control = 0;
\tint ret;
\treturn ret;
}

static void cp210x_dtr_rts(struct usb_serial_port *port, int on)
{
\tif (on)
\t\tcp210x_tiocmset_port(port, TIOCM_DTR | TIOCM_RTS, 0);
\telse
\t\tcp210x_tiocmset_port(port, 0, TIOCM_DTR | TIOCM_RTS);
}

static void cp210x_set_flow_control(struct tty_struct *tty,
\tstruct ktermios *old_termios, struct usb_serial_port *port)
{
\tu32 ctl_hs = 0;
\tif (port_priv->dtr)
\t\tctl_hs |= CP210X_SERIAL_DTR_ACTIVE;
}

static int cp210x_port_probe(struct usb_serial_port *port)
{
\treturn 0;
}

static void cp210x_port_remove(struct usb_serial_port *port)
{
\tstruct cp210x_port_private *port_priv = usb_get_serial_port_data(port);
\tkfree(port_priv);
}
"""

CH341_SAMPLE = """
#include <linux/usb/serial.h>

static int ch341_tiocmset(struct tty_struct *tty,
\tunsigned int set, unsigned int clear)
{
\tu8 control;
\treturn 0;
}

static void ch341_dtr_rts(struct usb_serial_port *port, int on)
{
\tif (on)
\t\tpriv->mcr |= CH341_BIT_RTS | CH341_BIT_DTR;
}

static int ch341_port_probe(struct usb_serial_port *port)
{
\treturn 0;
}

static void ch341_port_remove(struct usb_serial_port *port)
{
\tstruct ch341_private *priv = usb_get_serial_port_data(port);
\tkfree(priv);
}
"""

FTDI_SAMPLE = """
#include <linux/usb/serial.h>

static int update_mctrl(struct usb_serial_port *port, unsigned int set, unsigned int clear)
{
\tclear &= ~set;\t/* 'set' takes precedence over 'clear' */
\treturn 0;
}

static int ftdi_port_probe(struct usb_serial_port *port)
{
\treturn 0;
}

static void ftdi_port_remove(struct usb_serial_port *port)
{
\tstruct ftdi_private *priv = usb_get_serial_port_data(port);
\tftdi_gpio_remove(port);
\tkfree(priv);
}
"""

CDC_ACM_SAMPLE = """
#include <linux/module.h>

static void acm_port_dtr_rts(struct tty_port *port, int raise)
{
\tint val;
\tif (raise)
\t\tval = ACM_CTRL_DTR | ACM_CTRL_RTS;
\telse
\t\tval = 0;
}

static int acm_tty_tiocmset(struct tty_struct *tty,
\tunsigned int set, unsigned int clear)
{
\treturn 0;
}
"""

PL2303_SAMPLE = """
#include <linux/usb/serial.h>

static void pl2303_dtr_rts(struct usb_serial_port *port, int on)
{
\tif (on)
\t\tpriv->line_control |= (CONTROL_DTR | CONTROL_RTS);
\telse
\t\tpriv->line_control &= ~(CONTROL_DTR | CONTROL_RTS);
}

static int pl2303_tiocmset(struct tty_struct *tty,
\tunsigned int set, unsigned int clear)
{
\treturn 0;
}

static int pl2303_port_probe(struct usb_serial_port *port)
{
\treturn 0;
}

static void pl2303_port_remove(struct usb_serial_port *port)
{
\tstruct pl2303_private *priv = usb_get_serial_port_data(port);
\tkfree(priv);
}
"""


@pytest.mark.parametrize(
    "fn,sample,expected_snippets",
    [
        (
            patch_driver.patch_cp210x,
            CP210X_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "CP210X_SET_MHS",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
                "cp210x_tiocmset_port(port, 0, TIOCM_DTR | TIOCM_RTS);",
                "port_priv->dtr = false;",
                "DEVICE_ATTR_WO(trigger_reset);",
                "trigger_reset_store(",
                "device_create_file(&port->dev, &dev_attr_trigger_reset)",
                "device_remove_file(&port->dev, &dev_attr_trigger_reset);",
            ],
        ),
        (
            patch_driver.patch_ch341,
            CH341_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
                "priv->mcr &= ~(CH341_BIT_RTS | CH341_BIT_DTR);",
                "DEVICE_ATTR_WO(trigger_reset);",
                "ch341_raw_set_mctrl(",
                "device_create_file(&port->dev, &dev_attr_trigger_reset)",
                "device_remove_file(&port->dev, &dev_attr_trigger_reset);",
            ],
        ),
        (
            patch_driver.patch_ftdi,
            FTDI_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
                "clear |= (TIOCM_DTR | TIOCM_RTS);",
                "update_mctrl_raw(",
                "DEVICE_ATTR_WO(trigger_reset);",
                "device_create_file(&port->dev, &dev_attr_trigger_reset)",
                "device_remove_file(&port->dev, &dev_attr_trigger_reset);",
            ],
        ),
        (
            patch_driver.patch_cdc_acm,
            CDC_ACM_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "val = 0;",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
            ],
        ),
        (
            patch_driver.patch_pl2303,
            PL2303_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "priv->line_control &= ~(CONTROL_DTR | CONTROL_RTS);",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
                "DEVICE_ATTR_WO(trigger_reset);",
                "pl2303_raw_set_mctrl(",
                "device_create_file(&port->dev, &dev_attr_trigger_reset)",
                "device_remove_file(&port->dev, &dev_attr_trigger_reset);",
            ],
        ),
    ],
)
def test_patch_chipsets_apply_all_layers(fn, sample, expected_snippets):
    patched = fn(sample)
    for snippet in expected_snippets:
        assert snippet in patched
    if fn is patch_driver.patch_cdc_acm:
        assert "trigger_reset" not in patched


@pytest.mark.parametrize("kver", ["5.15", "6.1", "6.6", "6.8", "6.12", "7.0"])
@pytest.mark.parametrize(
    "filename,patch_fn,expects_trigger",
    [
        ("cp210x.c", patch_driver.patch_cp210x, True),
        ("ch341.c", patch_driver.patch_ch341, True),
        ("ftdi_sio.c", patch_driver.patch_ftdi, True),
        ("pl2303.c", patch_driver.patch_pl2303, True),
        ("cdc-acm.c", patch_driver.patch_cdc_acm, False),
    ],
)
def test_patch_all_bundled_driver_snapshots(kver, filename, patch_fn, expects_trigger):
    repo_root = Path(__file__).resolve().parent.parent
    src_path = repo_root / "src" / "core" / "bundled_drivers" / kver / filename
    patched = patch_fn(src_path.read_text(encoding="utf-8"))
    assert "static bool disable_dtr_rts = true;" in patched
    if expects_trigger:
        assert "DEVICE_ATTR_WO(trigger_reset);" in patched
        assert "device_create_file(&port->dev, &dev_attr_trigger_reset)" in patched
        assert "device_remove_file(&port->dev, &dev_attr_trigger_reset);" in patched
    else:
        assert "trigger_reset" not in patched


def test_patch_driver_cli_and_fallback(tmp_path):
    c_file = tmp_path / "custom_uart.c"
    c_file.write_text("static struct usb_serial_driver drv = {\n\t.dtr_rts = custom_dtr_rts,\n};\n", encoding="utf-8")

    res = subprocess.run(
        [sys.executable, patch_driver.__file__, "custom_uart", str(c_file)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Successfully applied deep patch" in res.stdout
    assert "/* .dtr_rts disabled by uart_deep_patch */" in c_file.read_text(encoding="utf-8")


def test_patch_driver_missing_include_raises():
    with pytest.raises(ValueError):
        patch_driver.patch_cp210x("int main(void) { return 0; }")
    with pytest.raises(ValueError):
        patch_driver.patch_ftdi("int main(void) { return 0; }")
    with pytest.raises(ValueError):
        patch_driver.patch_cdc_acm("int main(void) { return 0; }")
    with pytest.raises(ValueError):
        patch_driver.patch_pl2303("int main(void) { return 0; }")
