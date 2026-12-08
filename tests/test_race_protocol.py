"""Unit tests for Airoha RACE protocol codec, USB HID discovery, and ANC highlight fix."""

from __future__ import annotations

import errno
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openjbl.hid_transport import (
    REPORT_IN_SHORT,
    REPORT_OUT_SHORT,
    REPORT_SIZE_SHORT,
    TARGET_LOCAL,
    TARGET_REMOTE,
    HidFraming,
    HidNotFoundError,
    JblDeviceController,
    JblHidTransport,
    SuspendDetector,
    clean_device_name,
    decode_hid_race_frames,
    decode_hid_report,
    discover_jbl_hid_devices,
    encode_hid_report,
    has_airoha_race_descriptor,
)
from openjbl.race_protocol import (
    CMD_AGENT_ROLE,
    CMD_ANC_SET,
    CMD_CASE_BATTERY,
    CMD_EARBUD_BATTERY,
    CMD_FIRMWARE_VER,
    CMD_MMI_GET,
    CMD_NV_READ,
    MOD_AGENT_BATTERY,
    MOD_CASE_BATTERY,
    MOD_NOISE_CONTROL,
    MOD_PARTNER_BATTERY,
    TYPE_COMMAND,
    TYPE_INDICATION,
    TYPE_RESPONSE,
    AncMode,
    DeviceState,
    RaceChipFamily,
    RaceFrame,
    RaceStreamParser,
    apply_frame,
    apply_frames,
    cmd_get_anc,
    cmd_set_anc,
)


class RaceCodecTests(unittest.TestCase):
    def test_encode_and_parse_stream_with_garbage_and_fragmentation(self) -> None:
        f1 = RaceFrame(TYPE_RESPONSE, CMD_AGENT_ROLE, b"\x00\x01")
        f2 = RaceFrame(TYPE_INDICATION, CMD_EARBUD_BATTERY, b"\x00\x00\x55")
        raw = b"\xff\x00\x05\x99" + f1.encode() + f2.encode()

        parser = RaceStreamParser()
        parsed: list[RaceFrame] = []
        for i in range(0, len(raw), 2):
            parsed.extend(parser.feed(raw[i:i + 2]))

        self.assertEqual(parsed, [f1, f2])

    def test_battery_mapping_left_vs_right_agent(self) -> None:
        st_r = DeviceState()
        apply_frame(st_r, RaceFrame(TYPE_RESPONSE, CMD_AGENT_ROLE, b"\x00\x01"))
        apply_frame(st_r, RaceFrame(TYPE_INDICATION, CMD_EARBUD_BATTERY, bytes([0, 0, 16])))
        apply_frame(st_r, RaceFrame(TYPE_INDICATION, CMD_EARBUD_BATTERY, bytes([0, 1, 19])))
        apply_frame(st_r, RaceFrame(TYPE_INDICATION, CMD_CASE_BATTERY, bytes([0, 93])))

        self.assertTrue(st_r.battery.agent_is_right)
        self.assertEqual(st_r.battery.right, 16)
        self.assertEqual(st_r.battery.left, 19)
        self.assertEqual(st_r.battery.case, 93)

        st_l = DeviceState()
        apply_frame(st_l, RaceFrame(TYPE_RESPONSE, CMD_AGENT_ROLE, b"\x00\x00"))
        apply_frame(st_l, RaceFrame(TYPE_INDICATION, CMD_EARBUD_BATTERY, bytes([0, 0, 91])))
        apply_frame(st_l, RaceFrame(TYPE_INDICATION, CMD_EARBUD_BATTERY, bytes([0, 1, 82])))
        self.assertEqual(st_l.battery.left, 91)
        self.assertEqual(st_l.battery.right, 82)

    def test_unsolicited_mmi_battery_and_invalid_values_ignored(self) -> None:
        st = DeviceState()
        st.battery.agent_is_right = False

        apply_frame(
            st,
            RaceFrame(TYPE_INDICATION, CMD_MMI_GET, struct.pack("<HBB", MOD_AGENT_BATTERY, 0, 79)),
        )
        apply_frame(
            st,
            RaceFrame(TYPE_INDICATION, CMD_MMI_GET, struct.pack("<HBB", MOD_PARTNER_BATTERY, 0, 83)),
        )
        apply_frame(
            st,
            RaceFrame(TYPE_INDICATION, CMD_MMI_GET, struct.pack("<HBB", MOD_CASE_BATTERY, 0, 50)),
        )
        apply_frame(st, RaceFrame(TYPE_INDICATION, CMD_CASE_BATTERY, bytes([0, 0xFF])))
        apply_frame(st, RaceFrame(TYPE_INDICATION, CMD_EARBUD_BATTERY, bytes([0, 0, 0])))

        self.assertEqual(st.battery.left, 79)
        self.assertEqual(st.battery.right, 83)
        self.assertEqual(st.battery.case, 50)

    def test_chip_families_and_anc_encoding_decoding(self) -> None:
        self.assertEqual(RaceChipFamily.from_name("AB1585_Earbuds"), RaceChipFamily.AB158X)
        self.assertEqual(RaceChipFamily.from_name("AB1568_Headset"), RaceChipFamily.AB1568)
        self.assertEqual(RaceChipFamily.from_name("AB1562E"), RaceChipFamily.AB1562)
        self.assertEqual(RaceChipFamily.from_name("AB1552"), RaceChipFamily.AB155X)

        # AB158X decode/encode
        st = DeviceState()
        for filter_id, expected in (
            (0, AncMode.OFF),
            (1, AncMode.ANC),
            (9, AncMode.AMBIENT_AWARE),
            (10, AncMode.TALK_THRU),
        ):
            apply_frame(
                st,
                RaceFrame(
                    TYPE_RESPONSE,
                    CMD_MMI_GET,
                    struct.pack("<HBBh", MOD_NOISE_CONTROL, 0, filter_id, -3),
                ),
            )
            self.assertEqual(st.anc_mode, expected)
            self.assertEqual(st.anc_gain, -3)

        self.assertEqual(cmd_set_anc(AncMode.OFF, RaceChipFamily.AB158X), RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0B"))
        self.assertEqual(cmd_set_anc(AncMode.ANC, RaceChipFamily.AB158X), RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0A\x01\x00"))
        self.assertEqual(cmd_set_anc(AncMode.AMBIENT_AWARE, RaceChipFamily.AB1562), RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0A\x09\x04\x01"))
        self.assertEqual(cmd_set_anc(AncMode.AMBIENT_AWARE, RaceChipFamily.AB155X), RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0A\x05"))

        # AB155X decode (filters 5 & 6)
        st_155x = DeviceState()
        apply_frame(st_155x, RaceFrame(TYPE_RESPONSE, CMD_NV_READ, struct.pack("<H", 6) + b"AB1552"))
        self.assertEqual(st_155x.chip_family, RaceChipFamily.AB155X)
        apply_frame(st_155x, RaceFrame(TYPE_RESPONSE, CMD_MMI_GET, struct.pack("<HBB", MOD_NOISE_CONTROL, 0, 5)))
        self.assertEqual(st_155x.anc_mode, AncMode.AMBIENT_AWARE)
        apply_frame(st_155x, RaceFrame(TYPE_RESPONSE, CMD_MMI_GET, struct.pack("<HBB", MOD_NOISE_CONTROL, 0, 6)))
        self.assertEqual(st_155x.anc_mode, AncMode.TALK_THRU)

    def test_firmware_and_chip_parsing(self) -> None:
        st = DeviceState()
        apply_frame(st, RaceFrame(TYPE_RESPONSE, CMD_FIRMWARE_VER, b"\x00\x00\x06v6.0.1"))
        apply_frame(
            st,
            RaceFrame(TYPE_RESPONSE, CMD_NV_READ, struct.pack("<H", 14) + b"AB1585_Earbuds"),
        )
        self.assertEqual(st.firmware, "v6.0.1")
        self.assertEqual(st.chip_name, "AB1585_Earbuds")
        self.assertEqual(st.chip_family, RaceChipFamily.AB158X)


class HidDiscoveryAndFramingTests(unittest.TestCase):
    def test_airoha_race_descriptor_detection(self) -> None:
        # Minimal descriptor matching Tour Pro 3 (Usage Page 0xFF13 + Report ID 0x06/0x07)
        valid_desc = bytes.fromhex("06 13 ff 09 01 a1 01 85 06 91 02 85 07 81 02 c0")
        non_race_desc = bytes.fromhex("05 0c 09 01 a1 01 85 0c 81 02 c0")
        self.assertTrue(has_airoha_race_descriptor(valid_desc))
        self.assertFalse(has_airoha_race_descriptor(non_race_desc))

    def test_discover_multiple_compatible_jbl_usb_devices(self) -> None:
        valid_desc = bytes.fromhex("06 13 ff 09 01 a1 01 85 06 91 02 85 07 81 02 c0")
        non_race_desc = bytes.fromhex("05 0c 09 01 a1 01 85 0c 81 02 c0")

        with tempfile.TemporaryDirectory() as tmpdir:
            def add_node(name: str, vid: int, pid: int, hid_name: str, desc: bytes) -> None:
                dev_dir = Path(tmpdir) / name / "device"
                dev_dir.mkdir(parents=True)
                (dev_dir / "uevent").write_text(
                    f"HID_ID=0003:{vid:08X}:{pid:08X}\nHID_NAME={hid_name}\n",
                    encoding="utf-8",
                )
                (dev_dir / "report_descriptor").write_bytes(desc)

            add_node("hidraw0", 0x054C, 0x0EC2, "Sony INZONE Buds", valid_desc)
            add_node("hidraw2", 0x0ECB, 0x2088, "Harman International Inc JBL Quantum 910", non_race_desc)
            add_node("hidraw4", 0x0ECB, 0x2099, "Harman International Inc JBL Quantum TWS", valid_desc)
            add_node("hidraw5", 0x0ECB, 0x20FD, "Harman International Inc JBL Tour Pro 3", valid_desc)

            devs = discover_jbl_hid_devices(sysfs_root=tmpdir)
            self.assertEqual([(d.path, d.pid, d.name) for d in devs], [
                ("/dev/hidraw4", 0x2099, "JBL Quantum TWS"),
                ("/dev/hidraw5", 0x20FD, "JBL Tour Pro 3"),
            ])
            self.assertEqual(clean_device_name("Harman International, Inc. JBL Test", 0x20AA), "JBL Test")
            self.assertEqual(
                clean_device_name("Harman International Industries, Inc. JBL Tour Pro 3", 0x20FD),
                "JBL Tour Pro 3",
            )

    def test_outbound_report_padding_and_1byte_race_length(self) -> None:
        cmd = cmd_get_anc()
        race = cmd.encode()

        rep_remote = encode_hid_report(cmd, HidFraming.AIROHA_REMOTE_06)
        self.assertEqual(len(rep_remote), REPORT_SIZE_SHORT)
        self.assertEqual(rep_remote[0], REPORT_OUT_SHORT)
        self.assertEqual(rep_remote[1], len(race))
        self.assertEqual(rep_remote[2], TARGET_REMOTE)
        self.assertEqual(rep_remote[3:3 + len(race)], race)

        rep_local = encode_hid_report(cmd, HidFraming.AIROHA_LOCAL_06)
        self.assertEqual(len(rep_local), REPORT_SIZE_SHORT)
        self.assertEqual(rep_local[2], TARGET_LOCAL)

    def test_decode_real_captured_reports(self) -> None:
        anc_race = bytes.fromhex("05 5b 09 00 01 09 05 00 00 01 07 00 05")
        raw_anc = (bytes([REPORT_IN_SHORT, len(anc_race), TARGET_REMOTE]) + anc_race).ljust(
            REPORT_SIZE_SHORT, b"\x00"
        )

        rid, tgt, frames = decode_hid_race_frames(raw_anc)
        self.assertEqual(rid, REPORT_IN_SHORT)
        self.assertEqual(tgt, TARGET_REMOTE)
        self.assertEqual(len(frames), 1)
        st = DeviceState()
        apply_frames(st, frames)
        self.assertEqual(st.anc_mode, AncMode.ANC)

        case_chunk = bytes.fromhex("05 5d 04 00 0b 00 00 5d")
        raw_case = (bytes([REPORT_IN_SHORT, len(case_chunk), TARGET_REMOTE]) + case_chunk).ljust(
            REPORT_SIZE_SHORT, b"\x00"
        )
        rid_c, tgt_c, payload_c = decode_hid_report(raw_case)
        self.assertEqual(rid_c, REPORT_IN_SHORT)
        self.assertEqual(tgt_c, TARGET_REMOTE)
        self.assertEqual(payload_c, case_chunk)
        _, _, frames_c = decode_hid_race_frames(raw_case)
        apply_frames(st, frames_c)
        self.assertEqual(st.battery.case, 93)

    def test_set_anc_keeps_acked_mode_despite_stale_readback(self) -> None:
        ctrl = JblDeviceController()
        ctrl.state.connected = True
        ctrl.state.earbuds_connected = True
        ctrl.state.anc_mode = AncMode.OFF
        ctrl.transport._fd = 99
        ctrl.transport.framing = HidFraming.AIROHA_REMOTE_06
        ctrl.transport.drain = MagicMock(return_value=[])

        ack = RaceFrame(TYPE_RESPONSE, CMD_ANC_SET, b"\x00")
        stale_readback = RaceFrame(TYPE_RESPONSE, CMD_MMI_GET, struct.pack("<HBB", MOD_NOISE_CONTROL, 0, 0))
        ctrl.transport.exchange = MagicMock(side_effect=[[ack], [stale_readback], [stale_readback]])

        with patch("openjbl.hid_transport.time.sleep"):
            ctrl.set_anc(AncMode.ANC)

        self.assertEqual(ctrl.state.anc_mode, AncMode.ANC)

    def test_set_anc_noop_when_earbuds_docked_in_case(self) -> None:
        ctrl = JblDeviceController()
        ctrl.state.connected = True
        ctrl.state.earbuds_connected = False
        ctrl.state.anc_mode = AncMode.UNKNOWN
        ctrl.transport._fd = 99
        ctrl.transport.framing = HidFraming.AIROHA_LOCAL_06
        ctrl.transport.exchange = MagicMock(return_value=[])
        ctrl.connect = MagicMock(return_value=ctrl.state)

        st = ctrl.set_anc(AncMode.ANC)
        ctrl.transport.exchange.assert_not_called()
        self.assertEqual(st.anc_mode, AncMode.UNKNOWN)

    def test_set_anc_does_not_fake_mode_without_ack(self) -> None:
        ctrl = JblDeviceController()
        ctrl.state.connected = True
        ctrl.state.earbuds_connected = True
        ctrl.state.anc_mode = AncMode.UNKNOWN
        ctrl.transport._fd = 99
        ctrl.transport.framing = HidFraming.AIROHA_REMOTE_06
        ctrl.transport.drain = MagicMock(return_value=[])
        ctrl.transport.exchange = MagicMock(return_value=[])

        with patch("openjbl.hid_transport.time.sleep"):
            st = ctrl.set_anc(AncMode.ANC)

        self.assertEqual(st.anc_mode, AncMode.UNKNOWN)

    def test_dongle_only_mode_never_queries_dongle_battery_as_earbud(self) -> None:
        ctrl = JblDeviceController()
        ctrl.transport.open = MagicMock(return_value="/dev/hidraw14")
        ctrl.transport.drain = MagicMock(return_value=[])
        ctrl.transport.detect_framing = MagicMock(return_value=HidFraming.AIROHA_LOCAL_06)
        ctrl.transport.framing = HidFraming.AIROHA_LOCAL_06

        chip_resp = RaceFrame(
            TYPE_RESPONSE,
            CMD_NV_READ,
            struct.pack("<H", 19) + b"AB1571D_ULL2_DONGLE",
        )
        fw_resp = RaceFrame(TYPE_INDICATION, CMD_FIRMWARE_VER, b"\x00\x00\x06v4.6.6")

        sent_cmd_ids: list[int] = []

        def fake_exchange(cmd: RaceFrame, framing: HidFraming, timeout_ms: int = 420) -> list[RaceFrame]:
            sent_cmd_ids.append(cmd.cmd_id)
            if cmd.cmd_id == CMD_NV_READ:
                return [chip_resp]
            if cmd.cmd_id == CMD_FIRMWARE_VER:
                return [fw_resp]
            return []

        ctrl.transport.exchange = MagicMock(side_effect=fake_exchange)
        ctrl.state.battery.left = 80
        ctrl.state.battery.right = 75
        ctrl.state.anc_mode = AncMode.ANC

        st = ctrl.connect()
        self.assertTrue(st.connected)
        self.assertFalse(st.earbuds_connected)
        self.assertIsNone(st.battery.left)
        self.assertIsNone(st.battery.right)
        self.assertEqual(st.anc_mode, AncMode.UNKNOWN)
        self.assertNotIn(CMD_EARBUD_BATTERY, sent_cmd_ids)

    def test_refresh_transitions_to_in_case_when_earbuds_stop_replying(self) -> None:
        ctrl = JblDeviceController()
        ctrl.state.connected = True
        ctrl.state.earbuds_connected = True
        ctrl.state.firmware = "v6.0.1"
        ctrl.state.battery.left = 85
        ctrl.state.battery.right = 82
        ctrl.state.anc_mode = AncMode.ANC
        ctrl.transport._fd = 99
        ctrl.transport.framing = HidFraming.AIROHA_REMOTE_06
        ctrl.transport.drain = MagicMock(return_value=[])

        dongle_chip = RaceFrame(
            TYPE_RESPONSE,
            CMD_NV_READ,
            struct.pack("<H", 19) + b"AB1571D_ULL2_DONGLE",
        )
        dongle_fw = RaceFrame(TYPE_INDICATION, CMD_FIRMWARE_VER, b"\x00\x00\x06v4.6.6")

        def fake_exchange(cmd: RaceFrame, framing: HidFraming, timeout_ms: int = 420) -> list[RaceFrame]:
            if framing == HidFraming.AIROHA_LOCAL_06:
                if cmd.cmd_id == CMD_NV_READ:
                    return [dongle_chip]
                if cmd.cmd_id == CMD_FIRMWARE_VER:
                    return [dongle_fw]
            return []

        ctrl.transport.exchange = MagicMock(side_effect=fake_exchange)
        st = ctrl.refresh()

        self.assertTrue(st.connected)
        self.assertFalse(st.earbuds_connected)
        self.assertEqual(ctrl.transport.framing, HidFraming.AIROHA_LOCAL_06)
        self.assertEqual(st.firmware, "v4.6.6")
        self.assertIsNone(st.battery.left)
        self.assertIsNone(st.battery.right)
        self.assertEqual(st.anc_mode, AncMode.UNKNOWN)

    def test_disconnect_errnos_include_suspend_resume_errors(self) -> None:
        cmd = RaceFrame(TYPE_COMMAND, CMD_NV_READ, b"\x02\x10\x30\x00")
        for err_no in (errno.ESHUTDOWN, errno.ETIMEDOUT):
            t_in = JblHidTransport(path="/dev/hidraw99")
            t_in._fd = 77
            t_in.close = MagicMock(wraps=t_in.close)
            with patch("openjbl.hid_transport.os.close"), patch(
                "openjbl.hid_transport.fcntl.ioctl", side_effect=OSError(err_no, "resume err")
            ):
                with self.assertRaises(HidNotFoundError):
                    t_in.get_input_chunk()
            self.assertIsNone(t_in._fd)

            t_out = JblHidTransport(path="/dev/hidraw99")
            t_out._fd = 88
            with patch("openjbl.hid_transport.os.close"), patch(
                "openjbl.hid_transport.os.write", side_effect=OSError(err_no, "resume write err")
            ):
                with self.assertRaises(HidNotFoundError):
                    t_out.send_race(cmd, HidFraming.AIROHA_REMOTE_06)
            self.assertIsNone(t_out._fd)

    def test_is_fd_stale_detects_reenumerated_same_path(self) -> None:
        transport = JblHidTransport(path="/dev/hidraw14")
        transport._fd = 55
        transport._fd_stat = (6, 1001, 240)

        same_stat_with_rdev = MagicMock(st_dev=6, st_ino=1001, st_rdev=240)
        new_stat_with_rdev = MagicMock(st_dev=6, st_ino=2002, st_rdev=240)

        with patch("openjbl.hid_transport.os.stat", return_value=same_stat_with_rdev):
            self.assertFalse(transport.is_fd_stale())

        with patch("openjbl.hid_transport.os.stat", return_value=new_stat_with_rdev):
            self.assertTrue(transport.is_fd_stale())

        # open() must close stale fd and re-open the same path cleanly
        with (
            patch("openjbl.hid_transport.os.close") as m_close,
            patch("openjbl.hid_transport.os.stat", return_value=new_stat_with_rdev),
            patch("openjbl.hid_transport.os.open", return_value=66) as m_open,
            patch("openjbl.hid_transport.os.fstat", return_value=new_stat_with_rdev),
            patch("openjbl.hid_transport.os.path.exists", return_value=True),
            patch("openjbl.hid_transport.discover_jbl_hid_devices", return_value=[]),
        ):
            opened_path = transport.open()
        self.assertEqual(opened_path, "/dev/hidraw14")
        m_close.assert_called_once_with(55)
        m_open.assert_called_once_with("/dev/hidraw14", os.O_RDWR)
        self.assertEqual(transport._fd, 66)

    def test_refresh_closes_and_disconnects_when_both_remote_and_local_silent(self) -> None:
        ctrl = JblDeviceController()
        ctrl.state.connected = True
        ctrl.state.earbuds_connected = True
        ctrl.state.framing_mode = HidFraming.AIROHA_REMOTE_06.value
        ctrl.transport.path = "/dev/hidraw14"
        ctrl.transport._fd = 99
        ctrl.transport.framing = HidFraming.AIROHA_REMOTE_06
        ctrl.transport.drain = MagicMock(return_value=[])
        ctrl.transport.exchange = MagicMock(return_value=[])
        ctrl.transport.is_fd_stale = MagicMock(return_value=False)
        ctrl.transport.close = MagicMock(wraps=ctrl.transport.close)

        with (
            patch("openjbl.hid_transport.os.close"),
            patch("openjbl.hid_transport.os.path.exists", return_value=True),
        ):
            st = ctrl.refresh()

        ctrl.transport.close.assert_called_once()
        self.assertFalse(st.connected)
        self.assertFalse(st.earbuds_connected)
        self.assertIsNone(ctrl.transport.framing)

    def test_connect_closes_fd_when_race_probe_gets_no_reply(self) -> None:
        ctrl = JblDeviceController()
        ctrl.transport.open = MagicMock(return_value="/dev/hidraw14")
        ctrl.transport.drain = MagicMock(return_value=[])
        ctrl.transport.detect_framing = MagicMock(return_value=None)
        ctrl.transport.close = MagicMock()

        st = ctrl.connect()

        ctrl.transport.close.assert_called_once()
        self.assertIsNone(st.framing_mode)
        self.assertFalse(st.earbuds_connected)
        self.assertIn("did not reply", st.raw_error or "")

    def test_suspend_detector_triggers_on_boottime_jump(self) -> None:
        mono_val = [100.0]
        boot_val = [100.0]
        det = SuspendDetector(
            threshold_sec=2.0,
            mono_fn=lambda: mono_val[0],
            boot_fn=lambda: boot_val[0],
        )

        # Normal 1s tick
        mono_val[0] += 1.0
        boot_val[0] += 1.0
        self.assertIsNone(det.check_resumed())

        # System slept for 45s while monotonic clock advanced only 0.2s
        mono_val[0] += 0.2
        boot_val[0] += 45.2
        gap = det.check_resumed()
        self.assertIsNotNone(gap)
        assert gap is not None
        self.assertAlmostEqual(gap, 45.0, places=2)

        # Subsequent normal tick does not re-trigger
        mono_val[0] += 1.0
        boot_val[0] += 1.0
        self.assertIsNone(det.check_resumed())


if __name__ == "__main__":
    unittest.main()
