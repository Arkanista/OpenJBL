"""Standalone non-destructive USB HID probe CLI for compatible JBL USB devices."""

from __future__ import annotations

import argparse
import os
import sys
import time

from . import APP_NAME, UDEV_RULE_NAME, VID, get_display_version
from .hid_transport import (
    HidError,
    HidFraming,
    HidNotFoundError,
    HidPermissionError,
    JblHidTransport,
    UsbHidDevice,
    discover_jbl_hid_devices,
    find_jbl_device,
)
from .race_protocol import (
    AncMode,
    DeviceState,
    RaceStreamParser,
    apply_frames,
    cmd_enable_push,
    cmd_get_agent_role,
    cmd_get_anc,
    cmd_get_battery,
    cmd_get_case_battery,
    cmd_get_chip_name,
    cmd_get_firmware,
    cmd_set_anc,
)

ANC_ARG_MAP = {
    "off": AncMode.OFF,
    "anc": AncMode.ANC,
    "ambient": AncMode.AMBIENT_AWARE,
    "talkthru": AncMode.TALK_THRU,
}


def _find_rule_path() -> str:
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = (
        os.path.join(root_dir, UDEV_RULE_NAME),
        os.path.join("/usr/lib/udev/rules.d", UDEV_RULE_NAME),
        os.path.join("/etc/udev/rules.d", UDEV_RULE_NAME),
    )
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]


def _print_permission_help(hid_path: str, dev: UsbHidDevice | None = None) -> None:
    rule_src = _find_rule_path()
    label = f"{dev.name} ({dev.vid:04x}:{dev.pid:04x})" if dev else f"Harman/JBL ({VID:04x}:*)"
    print(f"[!] Permission denied for {hid_path} ({label}).")
    print("    Install the udev rule and re-run:")
    print()
    print(f"    sudo cp {rule_src} /etc/udev/rules.d/{UDEV_RULE_NAME} && \\")
    print("      sudo udevadm control --reload-rules && \\")
    print("      sudo udevadm trigger --subsystem-match=hidraw")


def run_list() -> int:
    devices = discover_jbl_hid_devices(include_incompatible=True)
    if not devices:
        print(f"No Harman/JBL USB-HID devices (VID {VID:04x}) detected.")
        return 1
    print(f"Detected Harman/JBL USB-HID interfaces ({len(devices)}):")
    for dev in devices:
        compat = "compatible (Airoha RACE 0xFF13)" if dev.has_airoha_race else "other HID (no 0xFF13 RACE)"
        print(f"  {dev.path:14s}  {dev.vid:04x}:{dev.pid:04x}  {dev.name}  [{compat}]")
    return 0


def run_listen(transport: JblHidTransport, seconds: float) -> int:
    print(f"Passively listening (HIDIOCGINPUT 0x07) on {transport.path} for {seconds:.1f} s...")
    print("Interact with the device/case controls to observe raw HID frames.")
    transport.drain()
    parsers: dict[int, RaceStreamParser] = {}
    state = DeviceState()
    deadline = time.monotonic() + seconds
    count = 0

    while time.monotonic() < deadline:
        target, chunk = transport.get_input_chunk()
        if not chunk:
            time.sleep(0.025)
            continue
        count += 1
        ts = time.strftime("%H:%M:%S")
        parser = parsers.setdefault(target, RaceStreamParser())
        frames = parser.feed(chunk)
        print(f"[{ts}] tgt=0x{target:02X} ({len(chunk):2d} B): {chunk.hex(' ')}")
        if frames:
            updates = apply_frames(state, frames)
            print(f"          RACE: {frames} | updates={updates}")

    print(f"Finished listening. Received {count} non-empty packets.")
    return 0


def run_probe(transport: JblHidTransport) -> int:
    dev = transport.device
    dev_label = f"{dev.name} ({dev.vid:04x}:{dev.pid:04x})" if dev else str(transport.path)
    print(f"Detected {dev_label} at {transport.path}")
    transport.drain()

    print("\n1) Local USB endpoint (target 0x00)...")
    local_state = DeviceState(connected=True, hidraw_path=transport.path)
    for label, cmd in (
        ("Local Chip (0x0A00:1002)", cmd_get_chip_name(48)),
        ("Local Firmware (0x1C07)", cmd_get_firmware()),
    ):
        frames = transport.exchange(cmd, HidFraming.AIROHA_LOCAL_06, timeout_ms=350)
        updates = apply_frames(local_state, frames)
        print(f"  {label:28s}: {updates or frames}")

    print("\n2) Relayed earbuds/headset (target 0x80)...")
    remote_state = DeviceState(connected=True, hidraw_path=transport.path)
    transport.exchange(cmd_enable_push(), HidFraming.AIROHA_REMOTE_06, timeout_ms=250)

    remote_cmds = (
        ("Remote Chip (0x0A00:1002)", cmd_get_chip_name(48)),
        ("Remote Firmware (0x1C07)", cmd_get_firmware()),
        ("Agent Role (0x0CD4)", cmd_get_agent_role()),
        ("Battery Agent (0x0CD6:00)", cmd_get_battery(partner=False)),
        ("Battery Partner (0x0CD6:01)", cmd_get_battery(partner=True)),
        ("Case Battery (0x000B)", cmd_get_case_battery()),
        ("ANC Status (0x0901:0005)", cmd_get_anc()),
    )

    got_remote = False
    for label, cmd in remote_cmds:
        frames = transport.exchange(cmd, HidFraming.AIROHA_REMOTE_06, timeout_ms=450)
        if frames:
            got_remote = True
        updates = apply_frames(remote_state, frames)
        print(f"  {label:28s}: {updates or frames}")

    print("\n=== State Summary ===")
    print(f"  Device        : {dev_label}")
    print(f"  Local (USB)   : {local_state.chip_name or 'unknown'} ({local_state.firmware or '--'})")
    print(f"  Remote        : {remote_state.chip_name or 'unknown'} ({remote_state.firmware or '--'})")
    print(f"  Chip Family   : {remote_state.chip_family.value}")
    print(
        "  Agent         : "
        + ("Right" if remote_state.battery.agent_is_right else "Left" if remote_state.battery.agent_is_right is False else "--")
    )
    print(f"  Left Battery  : {remote_state.battery.left if remote_state.battery.left is not None else '--'}%")
    print(f"  Right Battery : {remote_state.battery.right if remote_state.battery.right is not None else '--'}%")
    print(f"  Case Battery  : {remote_state.battery.case if remote_state.battery.case is not None else '--'}%")
    print(f"  ANC Mode      : {remote_state.anc_mode.label}")

    if not got_remote and not local_state.chip_name:
        print("\n[!] Device did not reply to Airoha RACE queries.")
        return 1
    return 0


def run_set_anc(transport: JblHidTransport, mode: AncMode) -> int:
    framing = transport.detect_framing()
    if framing is None:
        print("[!] Device did not respond to Airoha RACE.")
        return 1
    state = DeviceState()
    chip_frames = transport.exchange(cmd_get_chip_name(48), framing, timeout_ms=350)
    apply_frames(state, chip_frames)
    print(f"Setting ANC mode to {mode.label} ({state.chip_family.value}, {framing.value})...")
    ack = transport.exchange(cmd_set_anc(mode, state.chip_family), framing, timeout_ms=350)
    time.sleep(0.35)
    readback = transport.exchange(cmd_get_anc(), framing, timeout_ms=450)
    apply_frames(state, ack + readback)
    print(f"ACK: {ack}")
    print(f"ANC readback: {state.anc_mode.label}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} — USB HID diagnostic probe for JBL devices")
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"{APP_NAME} Probe {get_display_version()}",
    )
    parser.add_argument("--list", action="store_true", help="List detected compatible JBL USB-HID devices")
    parser.add_argument("--probe", action="store_true", help="Run full read-only probe (default)")
    parser.add_argument("--listen", type=float, metavar="SECONDS", help="Passively listen for HID reports")
    parser.add_argument("--set-anc", choices=list(ANC_ARG_MAP.keys()), help="Switch ANC mode")
    parser.add_argument("--pid", type=str, help="Filter by USB Product ID in hex (e.g. 20fd)")
    parser.add_argument("--device", type=str, help="Explicit /dev/hidrawN path")
    parser.add_argument("--verbose", "-v", action="store_true", help="Show raw TX/RX logs")
    args = parser.parse_args(argv)

    if args.list:
        return run_list()

    pid_filter: int | None = None
    if args.pid:
        try:
            pid_filter = int(args.pid, 16)
        except ValueError:
            print(f"[!] Invalid hex PID: {args.pid}")
            return 1

    dev = find_jbl_device(pid=pid_filter) if not args.device else None
    hid_path = args.device or (dev.path if dev else None)
    if not hid_path:
        print(f"[!] No compatible Harman/JBL USB device (VID {VID:04x}) found.")
        return 1

    log_cb = (lambda m: print(f"  {m}")) if args.verbose else None
    transport = JblHidTransport(path=hid_path, pid=pid_filter, log_cb=log_cb)
    try:
        transport.open()
        if args.listen is not None:
            return run_listen(transport, args.listen)
        if args.set_anc is not None:
            return run_set_anc(transport, ANC_ARG_MAP[args.set_anc])
        return run_probe(transport)
    except HidPermissionError as exc:
        _print_permission_help(exc.path, exc.device)
        return 2
    except HidNotFoundError as exc:
        print(f"[!] {exc}")
        return 1
    except HidError as exc:
        print(f"[!] HID error: {exc}")
        return 1
    finally:
        transport.close()


if __name__ == "__main__":
    sys.exit(main())
