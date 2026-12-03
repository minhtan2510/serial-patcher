"""
Unit tests for src/core/patch_driver.py across all 5 supported USB-serial chipsets.
"""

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
"""

FTDI_SAMPLE = """
#include <linux/usb/serial.h>

static int update_mctrl(struct usb_serial_port *port, unsigned int set, unsigned int clear)
{
\tclear &= ~set;\t/* 'set' takes precedence over 'clear' */
\treturn 0;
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
            ],
        ),
        (
            patch_driver.patch_ch341,
            CH341_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
                "priv->mcr &= ~(CH341_BIT_RTS | CH341_BIT_DTR);",
            ],
        ),
        (
            patch_driver.patch_ftdi,
            FTDI_SAMPLE,
            [
                "static bool disable_dtr_rts = true;",
                "set &= ~(TIOCM_DTR | TIOCM_RTS);",
                "clear |= (TIOCM_DTR | TIOCM_RTS);",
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
            ],
        ),
    ],
)
def test_patch_chipsets_apply_all_layers(fn, sample, expected_snippets):
    patched = fn(sample)
    for snippet in expected_snippets:
        assert snippet in patched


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
