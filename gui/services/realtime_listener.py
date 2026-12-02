"""
실시간 등산객 위치 받기 (12단계) — 뒤쪽 스레드에서 ntfy 등산객 채널을 듣고 Qt 신호로 화면에 넘긴다.

화면(Qt)은 한 스레드에서만 고칠 수 있으므로, 받은 위치는 신호(Signal)로 넘겨 화면 스레드에서 처리한다.
연결이 끊기면 5초 뒤 마지막으로 받은 메시지 다음부터 다시 듣는다. 프로그램을 닫으면 스레드도 같이 끝난다.
"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from services import realtime


class HikerListener(QObject):
    report_received = Signal(object)     # realtime.HikerReport
    state_changed = Signal(str)          # 화면 아래에 보여 줄 연결 상태

    RETRY_SEC = 5.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mountain: str | None = None
        self._stop: threading.Event | None = None

    @property
    def running(self) -> bool:
        return self._stop is not None

    def start(self, mountain: str) -> None:
        """그 산의 등산객 채널을 듣기 시작 (이미 다른 산을 듣고 있으면 바꿈)"""
        if self.running and self.mountain == mountain:
            return
        self.stop()
        self.mountain = mountain
        stop = threading.Event()
        self._stop = stop
        threading.Thread(target=self._run, args=(mountain, stop), daemon=True, name="hiker-listener").start()

    def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()
        self._stop = None

    def _run(self, mountain: str, stop: threading.Event) -> None:
        topic = realtime.hiker_topic(mountain)
        since = f"{realtime.HIKER_MAX_AGE_MIN}m"      # 처음에는 최근 30분 위치부터
        while not stop.is_set():
            self.state_changed.emit(f"📡 {mountain} 등산객 위치 받는 중 (채널 {topic})")
            try:
                for message in realtime.read_stream(topic, since):
                    if stop.is_set():
                        return
                    since = message.id or since
                    report = realtime.parse_hiker(message)
                    if report is not None:
                        self.report_received.emit(report)
            except realtime.RealtimeError as error:
                if stop.is_set():
                    return
                self.state_changed.emit(f"⚠ {error} — {self.RETRY_SEC:g}초 뒤 다시 연결")
            stop.wait(self.RETRY_SEC)
