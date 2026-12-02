"""
"휴대폰으로 산불 경보 보내기" 창 (11·12단계, 관제 역할)

  1) 실시간 경보 (12단계): 이 산의 경보 채널로 보내면, 이 산 지도를 연 모든 등산객 휴대폰이
     1~2초 안에 받아 경고음을 울리고 대피로를 계산한다. (긴급재난문자처럼, QR·문자를 따로 보낼 필요 없음)
     보낸 뒤에는 등산객 휴대폰이 보내는 위치를 PC 지도에서 받는다.
  2) 예비 (11단계): 알림 서버를 쓸 수 없을 때 링크·QR·문자로 전달.

휴대폰은 받은 숫자(발화 지점·시각·날씨)로 휴대폰 안의 C 엔진(WebAssembly)에서 인터넷 없이 계산한다.
"""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTextEdit, QVBoxLayout, QWidget)

import theme
from services import mobile_link, realtime


def qr_pixmap(text: str, size: int = 260) -> QPixmap | None:
    """
    링크 → QR 코드 그림. qrcode 패키지로 칸(검정/흰색) 배열만 만들고, 그림은 Qt 로 직접 그린다.
    (pillow·pypng 같은 그림 도구가 없어도 동작. qrcode 가 없으면 None: 링크만 보여 줌)
    """
    try:
        import qrcode
        qr = qrcode.QRCode(border=2)
        qr.add_data(text)
        qr.make(fit=True)
        matrix = qr.get_matrix()
    except Exception:                       # noqa: BLE001 — QR 을 못 그려도 링크는 보여 준다
        return None
    n = len(matrix)
    scale = max(1, size // n)
    image = QImage(n * scale, n * scale, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    for y, row in enumerate(matrix):
        for x, dark in enumerate(row):
            if dark:
                painter.fillRect(x * scale, y * scale, scale, scale, QColor("black"))
    painter.end()
    return QPixmap.fromImage(image)


class MobileDialog(QDialog):
    alert_sent = Signal(str)          # 경보를 보낸 산 → 등산객 위치 받기를 켬

    def __init__(self, panel, parent=None):
        super().__init__(parent)
        self.panel = panel
        self.message: mobile_link.FireMessage | None = None
        self.setWindowTitle("📡 휴대폰으로 산불 경보 보내기")
        self.setMinimumWidth(560)

        self.now_check = QCheckBox("발화 시각 = 지금 (끄면 설정 패널의 시작 날짜·시각)")
        self.now_check.setChecked(True)
        self.now_check.toggled.connect(self.refresh)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.qr = QLabel()
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.link = QLineEdit()
        self.link.setReadOnly(True)
        self.sms = QTextEdit()
        self.sms.setReadOnly(True)
        self.sms.setFixedHeight(72)
        copy_link = QPushButton("링크 복사")
        copy_link.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.link.text()))
        copy_sms = QPushButton("문자 내용 복사")
        copy_sms.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.sms.toPlainText()))
        close = QPushButton("닫기")
        close.clicked.connect(self.accept)
        note = QLabel("휴대폰 카메라로 QR 을 찍거나, 문자·카카오톡으로 링크를 보내세요. 링크에는 발화 지점·시각·날씨 "
                      "숫자만 들어 있고(기상청 인증키 없음), 계산은 휴대폰이 인터넷 없이 합니다.")
        note.setObjectName("dim")
        note.setWordWrap(True)

        # 1) 실시간 경보
        self.send_button = QPushButton("📡 이 산 등산객 휴대폰에 경보 보내기")
        self.send_button.setStyleSheet("font-weight: bold; padding: 8px;")
        self.send_button.clicked.connect(self.send_alert)
        self.clear_button = QPushButton("경보 해제")
        self.clear_button.setToolTip("휴대폰의 경보를 끕니다 (불이 꺼졌을 때)")
        self.clear_button.clicked.connect(self.send_clear)
        self.send_state = QLabel("아직 경보를 보내지 않았습니다.")
        self.send_state.setWordWrap(True)
        # 보낸 결과·오류 글(최대 3줄) 자리를 미리 잡아 둠 (나중에 글이 길어져도 아래 안내와 겹치지 않게)
        self.send_state.setMinimumHeight(self.send_state.fontMetrics().lineSpacing() * 3 + 4)
        self.send_state.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        live_note = QLabel("이 산 지도를 연 등산객 앱이 1~2초 안에 경보를 받아 경고음을 울리고 대피로를 계산합니다. "
                           "앱을 나중에 연 휴대폰도 6시간 안의 경보를 받습니다. 보낸 뒤에는 등산객이 허락한 휴대폰의 "
                           "위치·대피 상태가 PC 지도에 📱로 표시됩니다. (무료 공개 알림 서비스 ntfy 사용)")
        live_note.setObjectName("dim")
        live_note.setWordWrap(True)
        send_row = QHBoxLayout()
        send_row.addWidget(self.send_button, 1)
        send_row.addWidget(self.clear_button)
        live_box = QGroupBox("실시간 경보")
        live_layout = QVBoxLayout(live_box)
        live_layout.addLayout(send_row)
        live_layout.addWidget(self.send_state)
        live_layout.addWidget(live_note)

        # 2) 예비: 링크·QR·문자 (처음에는 접어 둠)
        self.backup_toggle = QPushButton("▸ 예비: 인터넷 알림이 안 될 때 링크·QR·문자로 보내기")
        self.backup_toggle.setCheckable(True)
        self.backup_toggle.setFlat(True)
        self.backup_toggle.setStyleSheet("text-align: left;")
        self.backup = QWidget()
        backup_layout = QVBoxLayout(self.backup)
        backup_layout.setContentsMargins(0, 0, 0, 0)
        backup_layout.addWidget(self.qr)
        backup_layout.addWidget(QLabel("링크"))
        backup_layout.addWidget(self.link)
        backup_layout.addWidget(QLabel("문자로 보낼 내용"))
        backup_layout.addWidget(self.sms)
        backup_layout.addWidget(note)
        copy_row = QHBoxLayout()
        copy_row.addWidget(copy_link)
        copy_row.addWidget(copy_sms)
        copy_row.addStretch(1)
        backup_layout.addLayout(copy_row)
        self.backup.setVisible(False)
        self.backup_toggle.toggled.connect(self._toggle_backup)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addWidget(self.now_check)
        layout.addWidget(self.info)
        layout.addWidget(live_box)
        layout.addWidget(self.backup_toggle)
        layout.addWidget(self.backup)
        layout.addLayout(buttons)
        self.refresh()

    def _toggle_backup(self, on: bool) -> None:
        self.backup.setVisible(on)
        self.backup_toggle.setText(("▾" if on else "▸") + self.backup_toggle.text()[1:])
        self._fit_height()

    def _fit_height(self) -> None:
        """너비는 그대로 두고, 줄바꿈된 글까지 다 보이는 높이로 맞춘다"""
        layout = self.layout()
        layout.activate()
        height = layout.heightForWidth(self.width()) if layout.hasHeightForWidth() else layout.sizeHint().height()
        self.resize(self.width(), max(height, layout.minimumSize().height()))

    # ------------------------------------------------------------------
    # 실시간 경보 (12단계)
    # ------------------------------------------------------------------
    def _publish(self, body: str, title: str, priority: int, tags: str) -> bool:
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            realtime.publish(realtime.fire_topic(self.message.mountain), body, title, priority, tags)
        except realtime.RealtimeError as error:
            self.send_state.setStyleSheet(f"color: {theme.ERROR};")
            self.send_state.setText(f"⚠ {error}\n아래 '예비'의 링크·QR 로 보낼 수 있습니다.")
            return False
        finally:
            QGuiApplication.restoreOverrideCursor()
            self._fit_height()          # 안내 글이 길어져도 겹치지 않게 창 높이를 맞춤
        return True

    def send_alert(self) -> None:
        if self.message is None:
            return
        m = self.message
        if self._publish(m.query(), f"산불 경보: {m.time:%H:%M} 발화", 5, "fire"):
            self.send_state.setStyleSheet(f"color: {theme.ALERT_COLORS['NONE']};")
            self.send_state.setText(f"✓ {datetime.now():%H:%M:%S} 경보를 보냈습니다 (채널 {realtime.fire_topic(m.mountain)}). "
                                    "등산객 위치 받기를 켰습니다.")
            self._fit_height()
            self.alert_sent.emit(m.mountain)

    def send_clear(self) -> None:
        if self.message is None:
            return
        if self._publish(realtime.clear_body(self.message.mountain), "산불 경보 해제", 3, "white_check_mark"):
            self.send_state.setStyleSheet("")
            self.send_state.setText(f"✓ {datetime.now():%H:%M:%S} 경보 해제를 보냈습니다.")
            self._fit_height()

    def _fire_time(self) -> datetime:
        if self.now_check.isChecked():
            return datetime.now().replace(second=0, microsecond=0)
        group = self.panel.daylight_group
        return datetime.strptime(f"{group.date()} {group.start_time.time().toString('HH:mm')}", "%Y-%m-%d %H:%M")

    def _weather(self, when: datetime):
        p = self.panel
        if p.weather_fixed_radio.isChecked():
            return (p.wind_speed.value(), round(p.wind_dir.value()), round(p.humidity.value()), p.temperature.value())
        if p.weather_override is not None and p.weather_file_radio.isChecked():
            return mobile_link.weather_at(p.weather_override[0], when)     # 기상청에서 받은 실제 날씨
        return None                                                         # 휴대폰이 계절 평년 날씨로 추정

    def refresh(self) -> None:
        p = self.panel
        when = self._fire_time()
        try:
            message = mobile_link.build_message(p.current_scenario(), p.ignition_x.value(), p.ignition_y.value(),
                                                when, self._weather(when))
        except Exception as error:           # noqa: BLE001 — 어떤 오류든 창 안에 보여 준다
            self.info.setText(f"⚠ {error}")
            self.message = None
            self.send_button.setEnabled(False)
            self.clear_button.setEnabled(False)
            self.link.setText("")
            self.sms.setPlainText("")
            self.qr.clear()
            return
        self.message = message
        self.send_button.setEnabled(True)
        self.clear_button.setEnabled(True)
        w = message.weather
        weather_text = (f"바람 {w[0]:g} m/s ({w[1]:g}°), 습도 {w[2]:g}%, 기온 {w[3]:g}℃" if w
                        else "날씨 없음 → 휴대폰이 그 계절 평년 날씨로 추정")
        self.info.setText(f"<b>{message.mountain}</b> · 발화 지점 칸 ({p.ignition_x.value()}, {p.ignition_y.value()}) = "
                          f"{message.lat:.5f}, {message.lon:.5f} · {message.time:%Y-%m-%d %H:%M}<br>{weather_text}")
        self.link.setText(message.link())
        self.sms.setPlainText(message.sms_text())
        pixmap = qr_pixmap(message.link())
        if pixmap is None:
            self.qr.setText("(QR 코드를 그리려면: python -m pip install qrcode)")
        else:
            self.qr.setPixmap(pixmap)
