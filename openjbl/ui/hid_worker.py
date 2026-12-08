"""Background Qt worker thread for USB-HID polling, ANC commands, and suspend/resume recovery."""

from __future__ import annotations

import copy
import queue
import time

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QWidget

from ..hid_transport import JblDeviceController, SuspendDetector
from ..race_protocol import AncMode


class HidWorker(QThread):
    """Background worker managing /dev/hidraw* polling and commands."""

    state_updated = pyqtSignal(object)  # DeviceState snapshot
    log_emitted = pyqtSignal(str)
    resumed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cmd_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._running = True
        self._controller = JblDeviceController(log_cb=self._emit_log)

    def _emit_log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        self.log_emitted.emit(f"[{ts}] {msg}")

    def request_refresh(self) -> None:
        self._cmd_queue.put(("refresh", None))

    def request_set_anc(self, mode: AncMode) -> None:
        self._cmd_queue.put(("set_anc", mode))

    def request_reprobe(self) -> None:
        self._cmd_queue.put(("reprobe", None))

    def stop(self) -> None:
        self._running = False
        self._cmd_queue.put(("stop", None))

    def _publish(self) -> None:
        self.state_updated.emit(copy.deepcopy(self._controller.state))

    def run(self) -> None:
        self._controller.connect()
        self._publish()

        last_poll = time.monotonic()
        last_reconnect = time.monotonic()
        suspend_detector = SuspendDetector(threshold_sec=2.0)

        while self._running:
            sleep_gap = suspend_detector.check_resumed()
            if sleep_gap is not None:
                self._emit_log(
                    f"System resume detected (~{sleep_gap:.1f}s suspended) — re-probing USB-HID..."
                )
                self._controller.close()
                self._controller.transport.framing = None
                self._controller.connect()
                self._publish()
                self.resumed.emit()
                last_poll = time.monotonic()
                last_reconnect = time.monotonic()

            try:
                cmd, arg = self._cmd_queue.get(timeout=0.25)
                if cmd == "stop":
                    break
                if cmd == "refresh":
                    self._controller.refresh()
                    self._publish()
                    last_poll = time.monotonic()
                elif cmd == "set_anc" and isinstance(arg, AncMode):
                    self._controller.set_anc(arg)
                    self._publish()
                    last_poll = time.monotonic()
                elif cmd == "reprobe":
                    self._controller.close()
                    self._controller.transport.framing = None
                    self._controller.connect()
                    self._publish()
                    last_poll = time.monotonic()
            except queue.Empty:
                pass

            now = time.monotonic()
            st = self._controller.state
            if st.connected and st.earbuds_connected and self._controller.transport.framing is not None:
                if self._controller.poll_unsolicited(timeout_ms=80):
                    self._publish()
                if now - last_poll >= 10.0:
                    self._controller.refresh()
                    self._publish()
                    last_poll = now
            else:
                if now - last_reconnect >= 3.0:
                    self._controller.connect()
                    self._publish()
                    last_reconnect = now

        self._controller.close()
