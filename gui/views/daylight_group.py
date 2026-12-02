"""
낮/밤 설정 묶음 (8단계) — 시나리오 설정 패널 안에 들어가는 상자

    ☑ 낮/밤 반영
    시작 날짜·시각 [2026-04-05 17:00]   (기상 파일을 쓰면 그 자료가 있는 기간 안에서 고름)
    밤 보행 속도 [60 %]
    ☑ 해가 진 뒤 헬기 출동 중지

일몰·일출 시각은 C 엔진이 날짜·위도로 계산한다. (c_core/src/daylight.c)
"""

from __future__ import annotations

from configparser import ConfigParser
from datetime import datetime

from PySide6.QtCore import QDate, QDateTime, QTime, Signal
from PySide6.QtWidgets import QCheckBox, QDateTimeEdit, QFormLayout, QGroupBox, QLabel, QSpinBox

from services.scenario_writer import ScenarioOverrides


FORMAT = "yyyy-MM-dd HH:mm"


class DaylightGroup(QGroupBox):
    start_changed = Signal()               # 시작 날짜·시각이 바뀜 (기상청 자료의 계절 다시 판단)

    def __init__(self, parent=None):
        super().__init__("낮/밤", parent)
        self._file_date = "2026-04-05"     # 시나리오 파일의 원래 날짜 (계절 선택을 풀면 되돌림)
        self._range: tuple[datetime, datetime] | None = None   # 기상 파일이 있는 기간

        self.enabled = QCheckBox("낮/밤 반영 (밤: 걷는 속도↓, 헬기 철수)")
        self.enabled.setChecked(True)
        # 시작 날짜와 시각 (불이 나는 때). 달력을 눌러 날짜도 바꿀 수 있다
        self.start_time = QDateTimeEdit()
        self.start_time.setDisplayFormat(FORMAT)
        self.start_time.setCalendarPopup(True)
        self.start_time.setToolTip("불이 나는 날짜와 시각. 기상 파일을 쓰면 그 자료가 있는 기간 안에서 고릅니다.")
        self.start_time.dateTimeChanged.connect(self._on_start_changed)
        self.night_walk = QSpinBox()
        self.night_walk.setRange(20, 100)
        self.night_walk.setSuffix(" %")
        self.night_walk.setToolTip("어두운 산길에서는 헤드랜턴에 의지해 낮보다 천천히 걷는다고 가정")
        self.heli_day_only = QCheckBox("해가 진 뒤 헬기 출동 중지")
        self.heli_day_only.setChecked(True)
        self.note = QLabel("저녁(17시 전후)에 시작하면 일몰 후 효과를 볼 수 있습니다.")
        self.note.setObjectName("dim")
        self.note.setWordWrap(True)

        form = QFormLayout(self)
        form.addRow(self.enabled)
        form.addRow("시작", self.start_time)
        form.addRow("밤 보행 속도", self.night_walk)
        form.addRow(self.heli_day_only)
        form.addRow(self.note)
        self.enabled.toggled.connect(self._update_enabled)

    def load(self, ini: ConfigParser) -> None:
        """시나리오 파일의 값으로 채운다."""
        start = ini.get("time", "start_datetime", fallback="2026-04-01 13:00").strip()
        date, _, clock = start.partition(" ")
        self._file_date = date
        self.set_weather_range(None)
        self.start_time.setDateTime(QDateTime(QDate.fromString(date, "yyyy-MM-dd"),
                                              QTime.fromString(clock or "13:00", "HH:mm")))
        self.enabled.setChecked(ini.getint("daylight", "enabled", fallback=1) == 1)
        self.night_walk.setValue(int(round(ini.getfloat("daylight", "night_walk_factor", fallback=0.6) * 100)))
        self.heli_day_only.setChecked(ini.getint("daylight", "heli_day_only", fallback=1) == 1)
        self._update_note()

    def set_weather_range(self, period: tuple[datetime, datetime] | None, start: datetime | None = None) -> None:
        """
        기상 파일을 쓰면 시작은 그 자료가 있는 기간 안에서만 고르게 한다. (None 이면 제한 없음)
        start 를 주면 그 시각으로 맞춘다 (기상청 자료를 처음 불러왔을 때: 자료의 첫 시각)
        """
        self._range = period
        if period is None:
            self.start_time.clearMinimumDateTime()
            self.start_time.clearMaximumDateTime()
        else:
            self.start_time.setDateTimeRange(_qt(period[0]), _qt(period[1]))
        if start is not None:
            self.start_time.setDateTime(_qt(start))
        self._update_note()

    def set_date(self, date: str | None) -> None:
        """(9단계) 계절을 고르면 시작 날짜를 그 계절 대표 날짜로 바꾼다 (시각은 그대로). None 이면 파일 날짜로 되돌림."""
        target = QDate.fromString(date or self._file_date, "yyyy-MM-dd")
        if target.isValid():
            self.start_time.setDateTime(QDateTime(target, self.start_time.time()))
        self._update_note()

    def date(self) -> str:
        return self.start_time.date().toString("yyyy-MM-dd")

    def start_datetime(self) -> datetime:
        return datetime.strptime(self.start_time.dateTime().toString(FORMAT), "%Y-%m-%d %H:%M")

    def _on_start_changed(self) -> None:
        self._update_note()
        self.start_changed.emit()

    def _update_note(self) -> None:
        if self._range is not None:
            first, last = self._range
            text = (f"기상 자료가 있는 {first:%m-%d %H:%M} ~ {last:%m-%d %H:%M} 안에서 고를 수 있습니다. "
                    "자료가 끝난 뒤는 마지막 값으로 계산합니다.")
        else:
            text = "저녁(17시 전후)에 시작하면 일몰 후 효과를 볼 수 있습니다."
        self.note.setText(text)

    def apply(self, o: ScenarioOverrides) -> None:
        """화면 값을 시나리오 변경 목록에 넣는다."""
        o.set("daylight", "enabled", 1 if self.enabled.isChecked() else 0)
        o.set("daylight", "night_walk_factor", round(self.night_walk.value() / 100.0, 2))
        o.set("daylight", "heli_day_only", 1 if self.heli_day_only.isChecked() else 0)
        o.set("time", "start_datetime", self.start_time.dateTime().toString(FORMAT))

    def _update_enabled(self) -> None:
        on = self.enabled.isChecked()
        self.night_walk.setEnabled(on)
        self.heli_day_only.setEnabled(on)


def _qt(value: datetime) -> QDateTime:
    return QDateTime(QDate(value.year, value.month, value.day), QTime(value.hour, value.minute))
