#!/usr/bin/env python3
"""
Deep patch engine for Linux USB serial drivers.

Completely neutralizes DTR and RTS assertion (pin pulled LOW) across all paths:
  1. Adds module parameter 'disable_dtr_rts' (default: true) so it can be
     toggled live via /sys/module/<name>/parameters/disable_dtr_rts without reloading!
  2. Overrides port_open: explicitly commands the chip to keep DTR/RTS inactive (HIGH/3.3V).
  3. Overrides tiocmset (ioctl TIOCMSET/TIOCMBIS): strips DTR/RTS from the 'set' mask,
     blocking any userspace app (PySerial, QtSerialPort, Gimbal GUI) from asserting DTR.
  4. Overrides dtr_rts: forces DTR/RTS to remain inactive (HIGH) on open and close.
  5. Overrides flow control: prevents DTR/RTS from being asserted in flow control registers.
"""

import sys
import re

PARAM_HEADER = """
/* Added by uart_deep_patch: module parameter to disable DTR/RTS assertion */
static bool disable_dtr_rts = true;
module_param(disable_dtr_rts, bool, 0644);
MODULE_PARM_DESC(disable_dtr_rts, "Disable DTR/RTS assertion to prevent device reset (default: true)");
"""


def _inject_header_and_param(content: str, target: str, mod_label: str) -> str:
    """
    @brief Inject optional delay header and disable_dtr_rts parameter after target include.
    @param content Original C driver source text.
    @param target Include directive anchor line.
    @param mod_label Filename label for error messages.
    @return Updated source string.
    """
    if target not in content:
        raise ValueError(f"Target include not found in {mod_label}")
    delay_inc = "\n#include <linux/delay.h>" if "#include <linux/delay.h>" not in content else ""
    return content.replace(target, target + delay_inc + "\n" + PARAM_HEADER, 1)


def _build_trigger_reset_block(raw_fn_name: str, raw_fn_impl: str = "") -> str:
    """
    @brief Build per-port sysfs trigger_reset attribute and optional raw mctrl helper.
    @param raw_fn_name C helper function name accepting (port, set, clear).
    @param raw_fn_impl Optional C function implementation emitted before trigger_reset_store.
    @return Kernel C snippet ready to inject before port_probe.
    """
    impl_section = f"\n{raw_fn_impl.strip()}\n" if raw_fn_impl.strip() else ""
    return f"""
/* Added by uart_deep_patch: per-port sysfs hardware reset trigger */
static DEFINE_MUTEX(lsp_reset_mutex);
{impl_section}
static ssize_t trigger_reset_store(struct device *dev,
				   struct device_attribute *attr,
				   const char *buf, size_t count)
{{
	struct usb_serial_port *port = to_usb_serial_port(dev);
	struct usb_serial *serial = port->serial;
	unsigned int reset_bit, boot_bit;
	int ret;

	if (sysfs_streq(buf, "dtr")) {{
		reset_bit = TIOCM_DTR;
		boot_bit = TIOCM_RTS;
	}} else if (sysfs_streq(buf, "rts")) {{
		reset_bit = TIOCM_RTS;
		boot_bit = TIOCM_DTR;
	}} else {{
		return -EINVAL;
	}}

	if (serial->disconnected)
		return -ENODEV;

	ret = mutex_lock_interruptible(&lsp_reset_mutex);
	if (ret)
		return ret;

	ret = usb_autopm_get_interface(serial->interface);
	if (ret)
		goto out_unlock;

	/* Ensure Boot pin is INACTIVE (HIGH) while Reset is pulsed LOW */
	ret = {raw_fn_name}(port, 0, boot_bit);
	if (ret < 0)
		goto out_put;
	msleep(20);

	if (serial->disconnected) {{
		ret = -ENODEV;
		goto out_put;
	}}
	ret = {raw_fn_name}(port, reset_bit, 0);
	if (ret < 0)
		goto out_put;
	msleep(150);

	if (serial->disconnected) {{
		ret = -ENODEV;
		goto out_put;
	}}
	ret = {raw_fn_name}(port, 0, reset_bit);
	if (ret < 0)
		goto out_put;
	msleep(50);

out_put:
	usb_autopm_put_interface(serial->interface);
out_unlock:
	mutex_unlock(&lsp_reset_mutex);
	return ret < 0 ? ret : (ssize_t)count;
}}
static DEVICE_ATTR_WO(trigger_reset);

"""


def _wire_probe_and_remove(
    content: str,
    probe_name_pat: str,
    remove_name_pat: str,
    trigger_block: str,
    mod_label: str,
) -> str:
    """
    @brief Inject trigger_reset sysfs registration into port_probe and cleanup in port_remove.
    @param content Patched C driver source string.
    @param probe_name_pat Regex pattern matching the driver's port_probe function name.
    @param remove_name_pat Regex pattern matching the driver's port_remove function name.
    @param trigger_block Kernel C block emitted immediately before port_probe.
    @param mod_label Filename label for error messages.
    @return Updated C source string.
    """
    probe_pattern = re.compile(
        rf"(static int {probe_name_pat}\(struct usb_serial_port \*port\)\s*\{{.*?)(\n\treturn 0;\s*\n)",
        re.MULTILINE | re.DOTALL,
    )
    probe_repl = (
        trigger_block
        + r"\1\n\tif (device_create_file(&port->dev, &dev_attr_trigger_reset))\n"
        + r'\t\tdev_warn(&port->dev, "failed to create trigger_reset sysfs attribute\\n");\2'
    )
    content, n = probe_pattern.subn(probe_repl, content, count=1)
    if n == 0:
        raise ValueError(f"Failed to patch port_probe in {mod_label}")

    remove_pattern = re.compile(
        rf"(static void {remove_name_pat}\(struct usb_serial_port \*port\)\s*\{{.*?)(\n\t(?:ftdi_gpio_remove\(port\)|kfree\([^)]+\));)",
        re.MULTILINE | re.DOTALL,
    )
    remove_repl = r"\1\n\tdevice_remove_file(&port->dev, &dev_attr_trigger_reset);\2"
    content, n = remove_pattern.subn(remove_repl, content, count=1)
    if n == 0:
        raise ValueError(f"Failed to patch port_remove in {mod_label}")

    return content


def patch_cp210x(content: str) -> str:
    # 1. Add delay header & module parameter
    content = _inject_header_and_param(content, '#include <linux/usb/serial.h>', "cp210x.c")

    # 2. Force DTR/RTS inactive immediately upon opening UART in cp210x_open
    open_pattern = re.compile(
        r'(result = cp210x_write_u16_reg\(port, CP210X_IFC_ENABLE, UART_ENABLE\);'
        r'\s+if \(result\) \{'
        r'\s+dev_err\(&port->dev, "%s - Unable to enable UART\\n", __func__\);'
        r'\s+return result;'
        r'\s+\})',
        re.MULTILINE
    )
    open_replacement = r"""\1

	if (disable_dtr_rts) {
		/* Deep patch: explicitly force DTR and RTS to HIGH (inactive) immediately on open */
		cp210x_write_u16_reg(port, CP210X_SET_MHS, CONTROL_WRITE_DTR | CONTROL_WRITE_RTS);
	}"""

    content, n = open_pattern.subn(open_replacement, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch cp210x_open")

    # 3. Wrap cp210x_tiocmset_port so raw helper stays available for trigger_reset
    tiocmset_pattern = re.compile(
        r'static int cp210x_tiocmset_port\(struct usb_serial_port \*port,\s*'
        r'unsigned int set,\s*unsigned int clear\)\s*\{',
        re.MULTILINE
    )
    tiocmset_replacement = """static int cp210x_tiocmset_port_raw(struct usb_serial_port *port,
		unsigned int set, unsigned int clear);
static int cp210x_tiocmset_port(struct usb_serial_port *port,
		unsigned int set, unsigned int clear)
{
	if (disable_dtr_rts) {
		/* Deep patch: intercept and block DTR/RTS assertion */
		set &= ~(TIOCM_DTR | TIOCM_RTS);
		clear |= (TIOCM_DTR | TIOCM_RTS);
	}
	return cp210x_tiocmset_port_raw(port, set, clear);
}
static int cp210x_tiocmset_port_raw(struct usb_serial_port *port,
		unsigned int set, unsigned int clear)
{"""
    content, n = tiocmset_pattern.subn(tiocmset_replacement, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch cp210x_tiocmset_port")

    # 4. Patch cp210x_dtr_rts
    dtr_pattern = re.compile(
        r'static void cp210x_dtr_rts\(struct usb_serial_port \*port, int on\)\s*\{'
        r'\s*if \(on\)\s*cp210x_tiocmset_port\(port, TIOCM_DTR \| TIOCM_RTS, 0\);'
        r'\s*else\s*cp210x_tiocmset_port\(port, 0, TIOCM_DTR \| TIOCM_RTS\);\s*\}',
        re.MULTILINE
    )
    dtr_replacement = """static void cp210x_dtr_rts(struct usb_serial_port *port, int on)
{
	if (disable_dtr_rts) {
		/* Deep patch: always force DTR/RTS inactive on port_open/close callback */
		cp210x_tiocmset_port(port, 0, TIOCM_DTR | TIOCM_RTS);
		return;
	}

	if (on)
		cp210x_tiocmset_port(port, TIOCM_DTR | TIOCM_RTS, 0);
	else
		cp210x_tiocmset_port(port, 0, TIOCM_DTR | TIOCM_RTS);
}"""
    content, n = dtr_pattern.subn(dtr_replacement, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch cp210x_dtr_rts")

    # 5. Patch cp210x_set_flow_control: ensure port_priv->dtr is false when disabled
    flow_target = "if (port_priv->dtr)\n\t\tctl_hs |= CP210X_SERIAL_DTR_ACTIVE;"
    flow_replacement = """if (disable_dtr_rts) {
		port_priv->dtr = false;
		port_priv->rts = false;
	}

	if (port_priv->dtr)
		ctl_hs |= CP210X_SERIAL_DTR_ACTIVE;"""
    if flow_target not in content:
        raise ValueError("Failed to patch cp210x_set_flow_control")
    content = content.replace(flow_target, flow_replacement, 1)

    # 6. Inject per-port sysfs trigger_reset
    trigger_block = _build_trigger_reset_block("cp210x_tiocmset_port_raw")
    content = _wire_probe_and_remove(
        content, r"cp210x_port_probe", r"cp210x_port_remove", trigger_block, "cp210x.c"
    )

    return content

def patch_ch341(content: str) -> str:
    # 1. Add delay header & module parameter
    content = _inject_header_and_param(content, '#include <linux/usb/serial.h>', "ch341.c")

    # 2. Patch ch341_tiocmset
    tiocmset_pattern = re.compile(
        r'(static int ch341_tiocmset\(struct tty_struct \*tty,\s*'
        r'unsigned int set, unsigned int clear\)\s*\{[^}]*?u8 control;\s*)',
        re.MULTILINE | re.DOTALL
    )
    tiocmset_repl = r"""\1
	if (disable_dtr_rts) {
		set &= ~(TIOCM_DTR | TIOCM_RTS);
		clear |= (TIOCM_DTR | TIOCM_RTS);
	}
"""
    content, n = tiocmset_pattern.subn(tiocmset_repl, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch ch341_tiocmset")

    # 3. Patch ch341_dtr_rts
    dtr_target = "if (on)\n\t\tpriv->mcr |= CH341_BIT_RTS | CH341_BIT_DTR;"
    dtr_repl = """if (disable_dtr_rts) {
		priv->mcr &= ~(CH341_BIT_RTS | CH341_BIT_DTR);
	} else if (on) {
		priv->mcr |= CH341_BIT_RTS | CH341_BIT_DTR;
	}"""
    if dtr_target not in content:
        raise ValueError("Failed to patch ch341_dtr_rts")
    content = content.replace(dtr_target, dtr_repl, 1)

    # 4. Inject per-port sysfs trigger_reset
    ch341_raw_impl = """
static int ch341_raw_set_mctrl(struct usb_serial_port *port,
			       unsigned int set, unsigned int clear)
{
	struct ch341_private *priv = usb_get_serial_port_data(port);
	unsigned long flags;
	u8 control;

	spin_lock_irqsave(&priv->lock, flags);
	if (set & TIOCM_RTS)
		priv->mcr |= CH341_BIT_RTS;
	if (set & TIOCM_DTR)
		priv->mcr |= CH341_BIT_DTR;
	if (clear & TIOCM_RTS)
		priv->mcr &= ~CH341_BIT_RTS;
	if (clear & TIOCM_DTR)
		priv->mcr &= ~CH341_BIT_DTR;
	control = priv->mcr;
	spin_unlock_irqrestore(&priv->lock, flags);

	return ch341_set_handshake(port->serial->dev, control);
}
"""
    trigger_block = _build_trigger_reset_block("ch341_raw_set_mctrl", ch341_raw_impl)
    content = _wire_probe_and_remove(
        content, r"ch341_port_probe", r"ch341_port_remove", trigger_block, "ch341.c"
    )

    return content

def patch_ftdi(content: str) -> str:
    # 1. Add delay header & module parameter
    content = _inject_header_and_param(content, '#include <linux/usb/serial.h>', "ftdi_sio.c")

    # 2. Wrap update_mctrl so update_mctrl_raw stays available for trigger_reset
    mctrl_pattern = re.compile(
        r'static int update_mctrl\(struct usb_serial_port \*port,\s*'
        r'unsigned int set,\s*unsigned int clear\)\s*\{',
        re.MULTILINE
    )
    mctrl_repl = """static int update_mctrl_raw(struct usb_serial_port *port, unsigned int set,
			    unsigned int clear);
static int update_mctrl(struct usb_serial_port *port, unsigned int set,
			unsigned int clear)
{
	if (disable_dtr_rts) {
		set &= ~(TIOCM_DTR | TIOCM_RTS);
		clear |= (TIOCM_DTR | TIOCM_RTS);
	}
	return update_mctrl_raw(port, set, clear);
}
static int update_mctrl_raw(struct usb_serial_port *port, unsigned int set,
			    unsigned int clear)
{"""
    content, n = mctrl_pattern.subn(mctrl_repl, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch update_mctrl in ftdi_sio.c")

    # 3. Inject per-port sysfs trigger_reset
    trigger_block = _build_trigger_reset_block("update_mctrl_raw")
    content = _wire_probe_and_remove(
        content,
        r"ftdi_(?:sio_)?port_probe",
        r"ftdi_(?:sio_)?port_remove",
        trigger_block,
        "ftdi_sio.c",
    )

    return content

def patch_cdc_acm(content: str) -> str:
    # 1. Add module parameter
    target = '#include <linux/module.h>'
    if target not in content:
        raise ValueError("Target include not found in cdc-acm.c")
    content = content.replace(target, target + "\n" + PARAM_HEADER, 1)

    # 2. Patch acm_port_dtr_rts (supports both <=6.x active/USB_CDC_CTRL_* and 5.15 raise/ACM_CTRL_*)
    dtr_pattern = re.compile(
        r'if\s*\((?P<arg>active|raise)\)\s*val\s*=\s*(?P<flags>(?:USB_CDC_CTRL|ACM_CTRL)_DTR\s*\|\s*(?:USB_CDC_CTRL|ACM_CTRL)_RTS);\s*else\s*val\s*=\s*0;',
        re.MULTILINE
    )
    content, n = dtr_pattern.subn(
        lambda m: (
            f"if (disable_dtr_rts) {{\n\t\tval = 0;\n\t}} "
            f"else if ({m.group('arg')}) {{\n\t\tval = {m.group('flags')};\n\t}} "
            f"else {{\n\t\tval = 0;\n\t}}"
        ),
        content,
        count=1
    )
    if n == 0:
        raise ValueError("Failed to patch acm_port_dtr_rts in cdc-acm.c")

    # 3. Patch acm_tty_tiocmset
    tiocmset_pattern = re.compile(
        r'(static int acm_tty_tiocmset\(struct tty_struct \*tty,\s*unsigned int set, unsigned int clear\)\s*\{)',
        re.MULTILINE
    )
    tiocmset_repl = r"""\1
	if (disable_dtr_rts) {
		set &= ~(TIOCM_DTR | TIOCM_RTS);
		clear |= (TIOCM_DTR | TIOCM_RTS);
	}"""
    content, n = tiocmset_pattern.subn(tiocmset_repl, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch acm_tty_tiocmset in cdc-acm.c")

    return content

def patch_pl2303(content: str) -> str:
    # 1. Add delay header & module parameter
    content = _inject_header_and_param(content, '#include <linux/usb/serial.h>', "pl2303.c")

    # 2. Patch pl2303_dtr_rts
    dtr_target = "if (on)\n\t\tpriv->line_control |= (CONTROL_DTR | CONTROL_RTS);\n\telse\n\t\tpriv->line_control &= ~(CONTROL_DTR | CONTROL_RTS);"
    dtr_repl = """if (disable_dtr_rts) {
\t\tpriv->line_control &= ~(CONTROL_DTR | CONTROL_RTS);
\t} else if (on) {
\t\tpriv->line_control |= (CONTROL_DTR | CONTROL_RTS);
\t} else {
\t\tpriv->line_control &= ~(CONTROL_DTR | CONTROL_RTS);
\t}"""
    if dtr_target in content:
        content = content.replace(dtr_target, dtr_repl, 1)
    else:
        dtr_pattern = re.compile(
            r'if\s*\(on\)\s*priv->line_control\s*\|=\s*\(CONTROL_DTR\s*\|\s*CONTROL_RTS\);\s*else\s*priv->line_control\s*&=.*?;',
            re.MULTILINE
        )
        content, n = dtr_pattern.subn(dtr_repl, content, count=1)
        if n == 0:
            raise ValueError("Failed to patch pl2303_dtr_rts in pl2303.c")

    # 3. Patch pl2303_tiocmset
    tiocmset_pattern = re.compile(
        r'(static int pl2303_tiocmset\(struct tty_struct \*tty,\s*unsigned int set, unsigned int clear\)\s*\{)',
        re.MULTILINE
    )
    tiocmset_repl = r"""\1
	if (disable_dtr_rts) {
		set &= ~(TIOCM_DTR | TIOCM_RTS);
		clear |= (TIOCM_DTR | TIOCM_RTS);
	}"""
    content, n = tiocmset_pattern.subn(tiocmset_repl, content, count=1)
    if n == 0:
        raise ValueError("Failed to patch pl2303_tiocmset in pl2303.c")

    # 4. Inject per-port sysfs trigger_reset
    pl2303_raw_impl = """
static int pl2303_set_control_lines(struct usb_serial_port *port, u8 value);

static int pl2303_raw_set_mctrl(struct usb_serial_port *port,
				unsigned int set, unsigned int clear)
{
	struct pl2303_private *priv = usb_get_serial_port_data(port);
	unsigned long flags;
	u8 control;
	int ret;

	spin_lock_irqsave(&priv->lock, flags);
	if (set & TIOCM_RTS)
		priv->line_control |= CONTROL_RTS;
	if (set & TIOCM_DTR)
		priv->line_control |= CONTROL_DTR;
	if (clear & TIOCM_RTS)
		priv->line_control &= ~CONTROL_RTS;
	if (clear & TIOCM_DTR)
		priv->line_control &= ~CONTROL_DTR;
	control = priv->line_control;
	spin_unlock_irqrestore(&priv->lock, flags);

	ret = pl2303_set_control_lines(port, control);
	if (ret)
		return usb_translate_errors(ret);

	return 0;
}
"""
    trigger_block = _build_trigger_reset_block("pl2303_raw_set_mctrl", pl2303_raw_impl)
    content = _wire_probe_and_remove(
        content, r"pl2303_port_probe", r"pl2303_port_remove", trigger_block, "pl2303.c"
    )

    return content

def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <module_name> <source_file>")
        sys.exit(1)

    mod_name = sys.argv[1].lower().replace("-", "_")
    file_path = sys.argv[2]

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    if mod_name == "cp210x":
        patched = patch_cp210x(content)
    elif mod_name == "ch341":
        patched = patch_ch341(content)
    elif mod_name in ("ftdi_sio", "ftdi"):
        patched = patch_ftdi(content)
    elif mod_name in ("cdc_acm", "cdc-acm"):
        patched = patch_cdc_acm(content)
    elif mod_name == "pl2303":
        patched = patch_pl2303(content)
    else:
        # Fallback for others: comment out .dtr_rts
        dtr_pattern = re.compile(r'^\s*\.dtr_rts\s*=.*', re.MULTILINE)
        patched = dtr_pattern.sub(
            '/* .dtr_rts disabled by uart_deep_patch */', content
        )

    with open(file_path, "w", encoding="utf-8") as f:
        f.write(patched)

    print(f"Successfully applied deep patch to {file_path} for {mod_name}")

if __name__ == "__main__":
    main()
