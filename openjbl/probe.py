"""Standalone non-destructive USB HID probe CLI for compatible JBL USB devices."""

from __future__ import annotations

import argparse
import json
import sys
import time

from . import APP_NAME, VID, get_display_version
from .audio_mixer import get_audio_state
from .status_bridge import build_status_payload
from .hid_transport import (
    HidError,
    HidFraming,
    HidNotFoundError,
    HidPermissionError,
    JblHidTransport,
    UsbHidDevice,
    build_udev_command,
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


def _print_permission_help(hid_path: str, dev: UsbHidDevice | None = None) -> None:
    label = f"{dev.name} ({dev.vid:04x}:{dev.pid:04x})" if dev else f"Harman/JBL ({VID:04x}:*)"
    print(f"[!] Permission denied for {hid_path} ({label}).")
    print("    Install the udev rule and re-run:")
    print()
    print(f"    {build_udev_command()}")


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


def run_probe_json(
    pid_filter: int | None = None,
    device_path: str | None = None,
    log_cb=None,
) -> tuple[int, dict[str, object]]:
    """Probe HID and ALSA state and return (exit_code, status_payload) without writing files."""
    dev = find_jbl_device(pid=pid_filter) if not device_path else None
    hid_path = device_path or (dev.path if dev else None)
    if not hid_path:
        state = DeviceState(connected=False)
        audio = get_audio_state()
        return 0, build_status_payload(state, audio, source="probe", app_running=False)

    transport = JblHidTransport(path=hid_path, pid=pid_filter, log_cb=log_cb)
    try:
        transport.open()
        transport.drain()
        active_dev = transport.device or dev
        dev_name = active_dev.name if active_dev else None
        usb_pid = active_dev.pid if active_dev else pid_filter

        # 1) Local USB endpoint (0x00) — never send 0x0CD6 here.
        local_state = DeviceState(
            connected=True,
            hidraw_path=transport.path,
            device_name=dev_name,
            usb_pid=usb_pid,
        )
        for cmd in (cmd_get_chip_name(48), cmd_get_firmware()):
            frames = transport.exchange(cmd, HidFraming.AIROHA_LOCAL_06, timeout_ms=350)
            apply_frames(local_state, frames)

        # 2) Relayed earbuds/headset endpoint (0x80).
        remote_state = DeviceState(
            connected=True,
            hidraw_path=transport.path,
            device_name=dev_name,
            usb_pid=usb_pid,
        )
        transport.exchange(cmd_enable_push(), HidFraming.AIROHA_REMOTE_06, timeout_ms=250)
        remote_cmds = (
            cmd_get_chip_name(48),
            cmd_get_firmware(),
            cmd_get_agent_role(),
            cmd_get_battery(partner=False),
            cmd_get_battery(partner=True),
            cmd_get_case_battery(),
            cmd_get_anc(),
        )
        for cmd in remote_cmds:
            frames = transport.exchange(cmd, HidFraming.AIROHA_REMOTE_06, timeout_ms=450)
            apply_frames(remote_state, frames)

        has_remote_earbuds = (
            remote_state.battery.left is not None
            or remote_state.battery.right is not None
            or remote_state.anc_mode != AncMode.UNKNOWN
            or (
                bool(remote_state.chip_name)
                and "DONGLE" not in remote_state.chip_name.upper()
            )
        )

        if has_remote_earbuds:
            state = remote_state
            state.connected = True
            state.earbuds_connected = True
            state.framing_mode = HidFraming.AIROHA_REMOTE_06.value
            if state.battery.updated_at <= 0 and (
                state.battery.left is not None
                or state.battery.right is not None
                or state.battery.case is not None
            ):
                state.battery.updated_at = time.time()
        elif local_state.chip_name or local_state.firmware:
            state = local_state
            state.connected = True
            state.earbuds_connected = False
            state.framing_mode = HidFraming.AIROHA_LOCAL_06.value
            if remote_state.battery.case is not None:
                state.battery.case = remote_state.battery.case
                state.battery.updated_at = remote_state.battery.updated_at or time.time()
        else:
            state = DeviceState(
                connected=True,
                earbuds_connected=False,
                hidraw_path=transport.path,
                device_name=dev_name,
                usb_pid=usb_pid,
                framing_mode=None,
            )

        audio = get_audio_state(state.device_name)
        return 0, build_status_payload(state, audio, source="probe", app_running=False)
    except HidPermissionError as exc:
        err_dev = exc.device or dev
        state = DeviceState(
            connected=False,
            permission_denied=True,
            hidraw_path=exc.path,
            device_name=err_dev.name if err_dev else None,
            usb_pid=err_dev.pid if err_dev else pid_filter,
        )
        audio = get_audio_state(state.device_name)
        return 0, build_status_payload(state, audio, source="probe", app_running=False)
    except (HidNotFoundError, HidError) as exc:
        state = DeviceState(
            connected=False,
            hidraw_path=hid_path,
            device_name=dev.name if dev else None,
            usb_pid=dev.pid if dev else pid_filter,
            raw_error=str(exc),
        )
        audio = get_audio_state(state.device_name)
        return 0, build_status_payload(state, audio, source="probe", app_running=False)
    finally:
        transport.close()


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
    parser.add_argument("--json", action="store_true", help="Output device and audio telemetry as JSON")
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
            if args.json:
                print(
                    json.dumps(
                        build_status_payload(
                            DeviceState(connected=False, raw_error=f"Invalid hex PID: {args.pid}"),
                            get_audio_state(),
                            source="probe",
                            app_running=False,
                        ),
                        ensure_ascii=False,
                    )
                )
            else:
                print(f"[!] Invalid hex PID: {args.pid}")
            return 1

    log_cb = (lambda m: print(f"  {m}", file=sys.stderr if args.json else sys.stdout)) if args.verbose else None
    if args.json:
        code, payload = run_probe_json(pid_filter=pid_filter, device_path=args.device, log_cb=log_cb)
        print(json.dumps(payload, ensure_ascii=False))
        return code

    dev = find_jbl_device(pid=pid_filter) if not args.device else None
    hid_path = args.device or (dev.path if dev else None)
    if not hid_path:
        print(f"[!] No compatible Harman/JBL USB device (VID {VID:04x}) found.")
        return 1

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
