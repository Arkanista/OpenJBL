"""Unit tests for Airoha RACE protocol codec and verified USB HID framing."""

from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jbl_hub.hid_transport import (
    REPORT_IN_SHORT,
    REPORT_OUT_SHORT,
    REPORT_SIZE_SHORT,
    TARGET_LOCAL,
    TARGET_REMOTE,
    HidFraming,
    decode_hid_race_frames,
    decode_hid_report,
    encode_hid_report,
)
from jbl_hub.race_protocol import (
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

    def test_anc_parse_and_encode(self) -> None:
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

        self.assertEqual(cmd_set_anc(AncMode.OFF), RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0B"))
        self.assertEqual(cmd_set_anc(AncMode.ANC), RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0A\x01\x00"))
        self.assertEqual(
            cmd_set_anc(AncMode.AMBIENT_AWARE),
            RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0A\x09\x04"),
        )
        self.assertEqual(
            cmd_set_anc(AncMode.TALK_THRU),
            RaceFrame(TYPE_COMMAND, CMD_ANC_SET, b"\x00\x0A\x0A\x04"),
        )

    def test_firmware_and_chip_parsing(self) -> None:
        st = DeviceState()
        apply_frame(st, RaceFrame(TYPE_RESPONSE, CMD_FIRMWARE_VER, b"\x00\x00\x06v6.0.1"))
        apply_frame(
            st,
            RaceFrame(TYPE_RESPONSE, CMD_NV_READ, struct.pack("<H", 14) + b"AB1585_Earbuds"),
        )
        self.assertEqual(st.firmware, "v6.0.1")
        self.assertEqual(st.chip_name, "AB1585_Earbuds")


class HidFramingTests(unittest.TestCase):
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
        # Real captured ANC response from Tour Pro 3: 05 5b 09 00 01 09 05 00 00 01 07 00 05
        anc_race = bytes.fromhex("05 5b 09 00 01 09 05 00 00 01 07 00 05")
        raw_anc = bytes([REPORT_IN_SHORT, len(anc_race), TARGET_REMOTE]) + anc_race
        raw_anc = raw_anc.ljust(REPORT_SIZE_SHORT, b"\x00")

        rid, tgt, frames = decode_hid_race_frames(raw_anc)
        self.assertEqual(rid, REPORT_IN_SHORT)
        self.assertEqual(tgt, TARGET_REMOTE)
        self.assertEqual(len(frames), 1)
        st = DeviceState()
        apply_frames(st, frames)
        self.assertEqual(st.anc_mode, AncMode.ANC)

        # Real captured case battery indication chunk: 07 10 80 05 5d 04 00 0b 00 00 5d ...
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

        # Empty FIFO chunk (ln=0) returns empty payload
        empty_rep = bytes([REPORT_IN_SHORT, 0, TARGET_REMOTE]).ljust(REPORT_SIZE_SHORT, b"\x00")
        _, _, empty_payload = decode_hid_report(empty_rep)
        self.assertEqual(empty_payload, b"")


if __name__ == "__main__":
    unittest.main()
