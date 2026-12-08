"""Tests for OpenJBL status bridge, IPC commands, probe --json, and KDE Plasma 6 plasmoid."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import xml.etree.ElementTree as ET
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import openjbl
from openjbl.audio_mixer import AudioState
from openjbl.hid_transport import HidFraming, UsbHidDevice
from openjbl import probe
from openjbl.race_protocol import (
    AncMode,
    BatteryState,
    CMD_EARBUD_BATTERY,
    DeviceState,
    RaceFrame,
    TYPE_RESPONSE,
)
from openjbl.single_instance import SingleInstanceGuard, send_instance_command
from openjbl.status_bridge import (
    STATUS_SCHEMA_VERSION,
    build_status_payload,
    clear_status_snapshot,
    read_fresh_status,
    write_status_snapshot,
)

PLASMOID_DIR = REPO_ROOT / "packaging" / "plasmoid" / "io.github.Arkanista.OpenJBL"
HELPER_PATH = PLASMOID_DIR / "contents" / "code" / "openjbl_plasmoid_helper.py"


class StatusBridgeTests(unittest.TestCase):
    def test_status_codes_for_all_states(self) -> None:
        cases = [
            (DeviceState(connected=False), False, "disconnected"),
            (DeviceState(connected=False, permission_denied=True), False, "permission_denied"),
            (DeviceState(connected=True, framing_mode=None), False, "hid_open"),
            (DeviceState(connected=True, framing_mode="airoha_local_06"), False, "in_case"),
            (
                DeviceState(connected=True, earbuds_connected=True, framing_mode="airoha_remote_06"),
                False,
                "connected",
            ),
            (DeviceState(connected=False), True, "demo"),
        ]
        for state, demo, expected in cases:
            payload = build_status_payload(state, AudioState(), demo=demo)
            self.assertEqual(payload["schema"], STATUS_SCHEMA_VERSION)
            self.assertEqual(payload["status_code"], expected)

    def test_snapshot_write_read_stale_dead_pid_and_clear(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            state = DeviceState(
                connected=True,
                earbuds_connected=True,
                framing_mode="airoha_remote_06",
                device_name="JBL Tour Pro 3",
                usb_pid=0x20FD,
                hidraw_path="/dev/hidraw4",
                chip_name="AB1585_Earbuds",
                firmware="6.0.1",
                battery=BatteryState(left=90, right=85, case=70, updated_at=1000.0),
                anc_mode=AncMode.ANC,
            )
            audio = AudioState(
                available=True,
                card_name="J3",
                output_volume=80,
                output_muted=False,
                mic_volume=100,
                mic_muted=True,
            )
            path = write_status_snapshot(state, audio, runtime_dir=tmpdir)
            self.assertTrue(path.is_file())

            fresh = read_fresh_status(runtime_dir=tmpdir)
            self.assertIsNotNone(fresh)
            assert fresh is not None
            self.assertEqual(fresh["status_code"], "connected")
            self.assertEqual(fresh["battery"]["left"], 90)
            self.assertEqual(fresh["audio"]["card_name"], "J3")
            self.assertTrue(fresh["audio"]["mic_muted"])

            # Stale snapshot rejected when now exceeds max_age_sec
            stale = read_fresh_status(
                max_age_sec=1.0,
                runtime_dir=tmpdir,
                now=float(fresh["ts"]) + 10.0,
            )
            self.assertIsNone(stale)

            # Dead PID snapshot rejected
            dead_payload = dict(fresh)
            dead_payload["pid"] = 99999999
            path.write_text(json.dumps(dead_payload), encoding="utf-8")
            with mock.patch("openjbl.status_bridge._pid_is_alive", return_value=False):
                self.assertIsNone(read_fresh_status(runtime_dir=tmpdir))

            clear_status_snapshot(runtime_dir=tmpdir)
            self.assertFalse(path.exists())

    def test_ipc_set_anc_and_refresh_commands(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            guard = SingleInstanceGuard(runtime_dir=tmpdir)
            try:
                self.assertTrue(guard.acquire())
                self.assertTrue(send_instance_command("SET_ANC:ambient_aware", runtime_dir=tmpdir))
                self.assertTrue(send_instance_command("REFRESH", runtime_dir=tmpdir))
                cmds = guard.poll_commands()
                self.assertEqual(cmds, ["SET_ANC:ambient_aware", "REFRESH"])
            finally:
                guard.release()

    def test_probe_json_disconnected_and_dongle_only_guardrail(self) -> None:
        # 1) Disconnected
        with (
            mock.patch.object(probe, "find_jbl_device", return_value=None),
            mock.patch.object(probe, "get_audio_state", return_value=AudioState()),
        ):
            code, payload = probe.run_probe_json()
        self.assertEqual(code, 0)
        self.assertEqual(payload["status_code"], "disconnected")
        self.assertFalse(payload["app_running"])
        self.assertEqual(payload["source"], "probe")

        # 2) Dongle-only: NEVER query 0x0CD6 on AIROHA_LOCAL_06!
        sent_exchanges: list[tuple[int, HidFraming]] = []

        class _FakeTransport:
            def __init__(self, path: str, pid: int | None = None, log_cb=None) -> None:
                self.path = path
                self.device = UsbHidDevice(
                    path=path,
                    vid=0x0ECB,
                    pid=0x20FD,
                    name="JBL Tour Pro 3",
                    has_airoha_race=True,
                )

            def open(self) -> None:
                pass

            def drain(self) -> None:
                pass

            def close(self) -> None:
                pass

            def exchange(self, frame: RaceFrame, framing: HidFraming, timeout_ms: int = 350):
                sent_exchanges.append((frame.cmd_id, framing))
                if framing == HidFraming.AIROHA_LOCAL_06 and frame.cmd_id == 0x0A00:
                    return [RaceFrame(TYPE_RESPONSE, 0x0A00, b"\x13\x00AB1571D_ULL2_DONGLE")]
                if framing == HidFraming.AIROHA_LOCAL_06 and frame.cmd_id == 0x1C07:
                    return [RaceFrame(TYPE_RESPONSE, 0x1C07, b"\x00\x00\x051.2.3")]
                return []

        with (
            mock.patch.object(
                probe,
                "find_jbl_device",
                return_value=UsbHidDevice(
                    path="/dev/hidraw9",
                    vid=0x0ECB,
                    pid=0x20FD,
                    name="JBL Tour Pro 3",
                    has_airoha_race=True,
                ),
            ),
            mock.patch.object(probe, "JblHidTransport", _FakeTransport),
            mock.patch.object(probe, "get_audio_state", return_value=AudioState()),
        ):
            code, payload = probe.run_probe_json()

        self.assertEqual(code, 0)
        self.assertEqual(payload["status_code"], "in_case")
        self.assertFalse(payload["earbuds_connected"])
        self.assertEqual(payload["chip_name"], "AB1571D_ULL2_DONGLE")
        self.assertNotIn((CMD_EARBUD_BATTERY, HidFraming.AIROHA_LOCAL_06), sent_exchanges)

    def test_plasmoid_helper_reads_snapshot_and_handles_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env = dict(os.environ)
            env["XDG_RUNTIME_DIR"] = tmpdir

            # No snapshot -> clean fallback JSON
            res_empty = subprocess.run(
                [sys.executable, str(HELPER_PATH), "--status"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_empty.returncode, 0, res_empty.stderr)
            empty_data = json.loads(res_empty.stdout)
            self.assertEqual(empty_data["status_code"], "disconnected")

            # Live snapshot written -> helper reads it directly
            write_status_snapshot(
                DeviceState(
                    connected=True,
                    earbuds_connected=True,
                    framing_mode="airoha_remote_06",
                    device_name="JBL Tour Pro 3",
                    battery=BatteryState(left=77, right=66, case=55, updated_at=time.time()),
                    anc_mode=AncMode.TALK_THRU,
                ),
                AudioState(available=True, card_name="J3", output_volume=50),
                runtime_dir=tmpdir,
            )
            res_live = subprocess.run(
                [sys.executable, str(HELPER_PATH), "--status"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_live.returncode, 0, res_live.stderr)
            live_data = json.loads(res_live.stdout)
            self.assertEqual(live_data["status_code"], "connected")
            self.assertEqual(live_data["anc_mode"], "talk_thru")
            self.assertEqual(live_data["battery"]["left"], 77)
            self.assertEqual(live_data["audio"]["output_volume"], 50)

    def test_plasmoid_metadata_config_and_package_build(self) -> None:
        meta = json.loads((PLASMOID_DIR / "metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(meta.get("KPackageStructure"), "Plasma/Applet")
        self.assertEqual(meta.get("X-Plasma-API-Minimum-Version"), "6.0")
        self.assertEqual(meta.get("X-Plasma-MainScript"), "ui/main.qml")
        kplugin = meta.get("KPlugin", {})
        self.assertEqual(kplugin.get("Id"), "io.github.Arkanista.OpenJBL")
        self.assertEqual(kplugin.get("Version"), openjbl.__version__)

        # Official SVG icon synced
        self.assertEqual(
            (PLASMOID_DIR / "contents" / "icons" / "openjbl.svg").read_text(encoding="utf-8"),
            (REPO_ROOT / "assets" / "openjbl.svg").read_text(encoding="utf-8"),
        )

        # KConfigXT XML entries match every cfg_* property in configGeneral.qml
        xml_root = ET.parse(PLASMOID_DIR / "contents" / "config" / "main.xml").getroot()
        ns = {"kcfg": "http://www.kde.org/standards/kcfg/1.0"}
        entries = {
            el.attrib["name"]
            for el in xml_root.findall(".//kcfg:entry", ns)
            if "name" in el.attrib
        }
        self.assertGreater(len(entries), 10)

        cfg_qml = (PLASMOID_DIR / "contents" / "ui" / "configGeneral.qml").read_text(encoding="utf-8")
        cfg_props = set(re.findall(r"property\s+(?:alias|bool|int|string)\s+cfg_([A-Za-z0-9_]+)", cfg_qml))
        self.assertEqual(cfg_props, entries)

        # Do not auto-inject wide battery widget into the Plasma System Tray
        self.assertNotIn("X-Plasma-NotificationArea", meta)

        compact_qml = (PLASMOID_DIR / "contents" / "ui" / "CompactRepresentation.qml").read_text(encoding="utf-8")
        self.assertIn("clip: true", compact_qml)

        # Plasma 6 PlasmoidItem owns toolTipMainText/toolTipSubText directly (not attached Plasmoid.*)
        main_qml = (PLASMOID_DIR / "contents" / "ui" / "main.qml").read_text(encoding="utf-8")
        self.assertNotIn("Plasmoid.toolTipMainText", main_qml)
        self.assertNotIn("Plasmoid.toolTipSubText", main_qml)

        # Build script produces valid .plasmoid ZIP archive
        with tempfile.TemporaryDirectory() as outdir:
            res = subprocess.run(
                ["bash", str(REPO_ROOT / "packaging" / "plasmoid" / "build-plasmoid.sh"), outdir],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            built = Path(outdir) / f"OpenJBL-{openjbl.__version__}-plasma6.plasmoid"
            self.assertTrue(built.is_file())
            with zipfile.ZipFile(built) as zf:
                names = set(zf.namelist())
                self.assertIn("metadata.json", names)
                self.assertIn("contents/ui/main.qml", names)
                self.assertIn("contents/ui/configGeneral.qml", names)
                self.assertIn("contents/config/main.xml", names)
                self.assertIn("contents/code/openjbl_plasmoid_helper.py", names)
                self.assertIn("contents/icons/openjbl.svg", names)


if __name__ == "__main__":
    unittest.main()
