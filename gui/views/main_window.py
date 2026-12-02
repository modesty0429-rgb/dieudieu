"""
메인 창

    ┌─────────────────────────────────────────────────────────┐
    │ 엔진 상태: [INFO] ...                       [■■■■□□ 60%] │  ← C 엔진 stdout 실시간 표시
    ├──────────────┬──────────────────────────────────────────┤
    │ 시나리오      │ [지도][진화][통계][리포트][로그]│ 대피 안내   │
    │ 설정 패널     │   지도 (MapView)               │ (오른쪽     │
    │ (왼쪽 도킹)   │   ▶ ━━━━●━━━ T+120분 (15:00)  │  도킹)      │
    └──────────────┴───────────────────────────────┴────────────┘

실행 흐름: 설정 패널 "실행" → 시나리오 파일 저장 → C 엔진 실행(별도 스레드)
          → stdout 한 줄씩 상태 표시 → 끝나면 summary.json 읽기 → 지도 애니메이션 재생
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QDockWidget, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QSizePolicy,
                               QMessageBox, QProgressBar, QTabWidget, QVBoxLayout, QWidget)

import theme
from services import app_config
from services.engine_runner import EngineLine, EngineRunner
from services.result_loader import SimulationResult, load_result, load_scenario_preview
from services.scenario_writer import ScenarioOverrides, write_scenario
from views.evacuation_view import EvacuationView
from views.log_console import LogConsole
from views.map_view import MapView
from views.playback_bar import PlaybackBar
from views.report_view import ReportView
from views.stats_view import StatsView
from views.suppression_view import SuppressionView
from views.scenario_panel import ScenarioPanel


class EngineStatusBar(QFrame):
    """화면 맨 위: C 엔진의 최신 출력 한 줄과 진행률"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("infoBar")
        self.label = QLabel("대기 중")
        self.label.setObjectName("statusText")
        # 긴 메시지(오류 경로 등)가 창 최소 너비를 키워 화면 밖으로 밀어내지 않게: 너비를 따르지 않고 잘라 보여 줌
        self.label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.label.setMinimumWidth(1)          # 0 은 "지정 안 함"이라 글 길이가 최소 너비가 됨
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFixedWidth(220)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.addWidget(QLabel("엔진 상태:"))
        layout.addWidget(self.label, 1)
        layout.addWidget(self.progress)

    def show_line(self, line: EngineLine) -> None:
        if line.tag == "TEXT" or not line.text.strip():
            return                         # 콘솔 지도·표는 상단에 표시하지 않음
        color = theme.LOG_COLORS.get(line.tag, theme.TEXT)
        self.label.setStyleSheet(f"color: {color};")
        self.label.setText(f"[{line.tag}] {line.text}")
        self.label.setToolTip(self.label.text())          # 잘린 부분은 마우스를 올려 전체 확인
        if line.percent >= 0:
            self.progress.setValue(line.percent)

    def show_message(self, text: str, color: str = theme.TEXT) -> None:
        self.label.setStyleSheet(f"color: {color};")
        self.label.setText(text)
        self.label.setToolTip(text)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("산불 확산 예측 및 등산객 대피 안내 시스템")
        self.resize(1400, 900)
        screen = QGuiApplication.primaryScreen()
        if screen is not None:                   # 노트북처럼 화면이 작으면 화면 안에 맞춤
            area = screen.availableGeometry()
            self.resize(min(1400, area.width()), min(900, area.height()))
        self.result: SimulationResult | None = None
        self.preview = None                      # 실행 전 지도 (시나리오 파일에서 읽음)
        self.runner = EngineRunner(self)
        from services.realtime_listener import HikerListener
        self.live_listener = HikerListener(self)     # (12단계) 등산객 휴대폰 실시간 위치
        self.live_reports: list = []
        self.live_timer = QTimer(self)               # 오래 소식 없는 휴대폰을 지도에서 빼기 위해 30초마다 다시 그림
        self.live_timer.timeout.connect(self._refresh_live)
        self.live_timer.start(30_000)

        self._build_widgets()
        self._build_menu()
        self._connect_signals()
        self._load_initial_data()

    # ------------------------------------------------------------------
    # 화면 구성
    # ------------------------------------------------------------------
    def _build_widgets(self) -> None:
        self.status_bar = EngineStatusBar()
        self.map_view = MapView()
        self.playback = PlaybackBar()
        self.log_console = LogConsole()

        map_tab = QWidget()
        map_layout = QVBoxLayout(map_tab)
        map_layout.addWidget(self.map_view, 1)
        map_layout.addWidget(self.playback)

        self.tabs = QTabWidget()
        self.suppression_view = SuppressionView()
        self.tabs.addTab(map_tab, "🗺 지도")
        self.stats_view = StatsView()
        self.report_view = ReportView()
        self.tabs.addTab(self.suppression_view, "🚒 진화 전략")
        self.tabs.addTab(self.stats_view, "📈 통계")
        self.tabs.addTab(self.report_view, "📝 리포트")
        self.tabs.addTab(self.log_console, "📄 엔진 로그")
        # 리포트에 넣을 화면 (저장할 때 캡처)
        self.report_view.capture_sources = {
            "map": lambda: self.map_view,
            "suppression": lambda: self.suppression_view if self.result and self.result.suppression else None,
            "stats": lambda: self.stats_view,
        }

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self.status_bar)
        layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)

        self.panel = ScenarioPanel()
        dock = QDockWidget("시나리오 설정", self)
        dock.setWidget(self.panel)
        dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

        self.evacuation_view = EvacuationView()
        evac_dock = QDockWidget("🚶 대피 안내", self)
        evac_dock.setWidget(self.evacuation_view)
        evac_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable)
        evac_dock.setMinimumWidth(380)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, evac_dock)

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("파일")
        open_action = QAction("결과 불러오기 (summary.json)...", self)
        open_action.triggered.connect(self._open_result_dialog)
        folder_action = QAction("결과 폴더 열기", self)
        folder_action.triggered.connect(self._open_output_folder)
        quit_action = QAction("종료", self)
        quit_action.triggered.connect(self.close)
        mobile_action = QAction("📡 휴대폰으로 산불 경보 보내기 (실시간)...", self)
        mobile_action.triggered.connect(self._open_mobile_dialog)
        file_menu.addAction(open_action)
        file_menu.addAction(folder_action)
        file_menu.addSeparator()
        file_menu.addAction(mobile_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu("도움말")
        about_action = QAction("프로그램 정보", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _connect_signals(self) -> None:
        self.panel.run_requested.connect(self.run_simulation)
        self.panel.stop_requested.connect(self.runner.stop)
        self.panel.scenario_changed.connect(self.load_preview)
        self.panel.season_preview_changed.connect(self._on_season_preview)
        self.panel.ignition_changed.connect(self._on_ignition_changed)
        self.map_view.cell_clicked.connect(self._on_map_clicked)
        self.panel.hiker_group.teams_changed.connect(self._on_teams_changed)
        self.panel.hiker_group.pick_mode_changed.connect(self._on_pick_mode)
        self.panel.hiker_group.live_toggled.connect(self._on_live_toggled)
        self.panel.hiker_group.live_import_requested.connect(self._import_live_hikers)
        self.live_listener.report_received.connect(self._on_live_report)
        self.live_listener.state_changed.connect(self._on_live_state)
        self.playback.time_changed.connect(self.map_view.set_time)
        self.playback.time_changed.connect(self.evacuation_view.update_time)
        self.playback.time_changed.connect(self.suppression_view.update_time)
        self.playback.time_changed.connect(self.stats_view.set_time)
        self.evacuation_view.source_changed.connect(self.map_view.set_evacuation)
        self.evacuation_view.hiker_selected.connect(self.map_view.highlight_hiker)
        self.runner.line_received.connect(self._on_engine_line)
        self.runner.finished.connect(self._on_engine_finished)

    def _load_initial_data(self) -> None:
        """시작할 때: 기본 시나리오 지도를 보여 주고, 이전 실행 결과가 있으면 불러온다."""
        self.load_preview(self.panel.current_scenario())
        previous = app_config.OUTPUT_DIR / app_config.GUI_SCENARIO_NAME / "summary.json"
        if not previous.exists():
            previous = app_config.OUTPUT_DIR / app_config.DEFAULT_SCENARIO.stem / "summary.json"
        if previous.exists() and self._result_matches_scenario(previous, self.panel.current_scenario()):
            self.load_result_file(previous, autoplay=False)

    @staticmethod
    def _result_matches_scenario(summary_path: Path, scenario_path: Path) -> bool:
        """이전 결과가 지금 고른 산(같은 지형 파일)의 것인가. 다른 산의 결과를 띄우지 않기 위함"""
        import json

        from services.scenario_writer import read_ini
        try:
            grid = json.loads(summary_path.read_text(encoding="utf-8"))["grid"]
            value = read_ini(scenario_path).get("map", "elevation_file", fallback="").split("#")[0].strip()
        except (OSError, ValueError, KeyError):
            return False
        if not value:
            return False
        theirs = grid.get("elevation_file", "")
        return bool(theirs) and (scenario_path.parent / value).resolve() == app_config.resolve_engine_path(theirs)

    # ------------------------------------------------------------------
    # 동작
    # ------------------------------------------------------------------
    def load_preview(self, scenario_path: Path) -> None:
        """시나리오 파일만 읽어 지도·등산로·발화 지점을 보여 준다."""
        try:
            preview = load_scenario_preview(scenario_path)
        except (OSError, ValueError, KeyError) as error:
            self.status_bar.show_message(f"시나리오 미리보기 실패: {error}", theme.ERROR)
            return
        self.preview = preview
        self.panel.hiker_group.load(preview.nodes, preview.edges, preview.hikers)   # (10단계) 등산객 팀
        if self.live_listener.running and self.live_listener.mountain != self._current_mountain():
            self.panel.hiker_group.live_button.setChecked(False)     # 다른 산으로 바꾸면 위치 받기 끔
        self._show_preview(preview)
        self.panel.emit_season_preview()          # 계절을 골라 둔 채 산을 바꿔도 그 산의 계절 지도로
        self.status_bar.show_message(f"시나리오 '{preview.name}' 지도 ({preview.width}×{preview.height}칸)")

    def _show_preview(self, preview, keep_view: bool = False) -> None:
        """실행 전 화면: 지도·등산로·등산객·발화 지점 (결과는 지움). keep_view: 지도 확대 상태 유지"""
        self.result = None
        self.map_view.set_map(preview, keep_view)
        self.evacuation_view.set_data(None, preview)
        self.suppression_view.set_data(None, None)
        self.stats_view.set_result(None)
        self.report_view.set_result(None)
        self.panel.set_map_size(preview.width, preview.height)
        self._on_ignition_changed(self.panel.ignition_x.value(), self.panel.ignition_y.value())
        self.playback.set_sun_provider(None)
        self.playback.set_range(0.0, preview.start_time)

    def _on_teams_changed(self) -> None:
        """(10단계) 등산객 팀을 바꾸면 지도 미리보기에 바로 반영 (지도에서 찍은 곳은 등산로를 나눠 새 지점)"""
        if getattr(self, "preview", None) is None:
            return
        try:
            nodes, edges, hikers = self.panel.hiker_group.layout_for_preview()
        except ValueError as error:
            self.status_bar.show_message(str(error), theme.ERROR)
            return
        current = self.map_view.map or self.preview
        preview = replace(self.preview, nodes=nodes, edges=edges, hikers=hikers,
                          season=current.season, snow_line_m=current.snow_line_m)
        had_result = self.result is not None
        self._show_preview(preview, keep_view=True)       # 팀 위치를 찍어도 확대한 지도가 그대로
        total = sum(h.people for h in hikers)
        note = " (이전 결과는 지웠습니다. 다시 실행하세요)" if had_result else ""
        self.status_bar.show_message(f"등산객 {len(hikers)}팀, {total}명{note}")

    def _on_map_clicked(self, x: int, y: int) -> None:
        """지도 클릭: 위치 찍기 모드면 등산객 팀 위치, 아니면 발화 지점"""
        group = self.panel.hiker_group
        if group.picking:
            message = group.place_at(x, y)
            self.status_bar.show_message(message)
        else:
            self.panel.set_ignition(x, y)

    def _on_pick_mode(self, on: bool) -> None:
        if on:
            self.status_bar.show_message("📍 지도의 등산로(점선)를 클릭해 팀 위치를 정하세요. 발화 지점은 바뀌지 않습니다.")

    # ------------------------------------------------------------------
    # (12단계) 휴대폰 실시간 연동: 등산객 위치 받기
    # ------------------------------------------------------------------
    def _current_mountain(self) -> str | None:
        from services import mountain_builder
        return mountain_builder.scenario_mountain_id(self.panel.current_scenario())

    def _on_live_toggled(self, on: bool) -> None:
        mountain = self._current_mountain()
        if on and mountain is None:
            self.status_bar.show_message("실제 산 시나리오에서만 휴대폰 위치를 받을 수 있습니다.", theme.ERROR)
            self.panel.hiker_group.live_button.setChecked(False)
            return
        if on:
            if self.live_listener.mountain != mountain:
                self.live_reports = []
            self.live_listener.start(mountain)
        else:
            self.live_listener.stop()
        self._refresh_live()

    def start_live_hikers(self) -> None:
        """경보를 보내면 그 산 등산객 위치 받기를 자동으로 켠다"""
        self.panel.hiker_group.live_button.setChecked(True)
        if self.live_listener.mountain != self._current_mountain():
            self._on_live_toggled(True)

    def _on_live_state(self, text: str) -> None:
        self.live_state = text
        self._refresh_live()

    def _on_live_report(self, report) -> None:
        if report is None or self.live_listener.mountain != self._current_mountain():
            return
        self.live_reports.append(report)
        self._refresh_live()
        if report.status == "stuck":
            self.status_bar.show_message(f"🆘 {report.name} ({report.people}명): 안전한 대피 경로 없음 → 구조 필요", theme.ERROR)

    def _refresh_live(self) -> None:
        """받은 휴대폰 위치를 지도와 등산객 팀 상자에 보여 준다"""
        from services import realtime
        group = self.panel.hiker_group
        mountain = self._current_mountain()
        if not group.live_button.isChecked() or mountain is None or mountain != self.live_listener.mountain:
            self.map_view.set_live_hikers([])
            group.set_live_summary("", False)
            return
        latest = realtime.latest_reports(self.live_reports)
        self.live_reports = latest
        colors = {"wait": theme.ALERT_COLORS["NONE"], "evac": theme.ALERT_COLORS["PREPARE"],
                  "done": "#9aa0a6", "stuck": theme.ALERT_COLORS["ISOLATED"]}
        spots = []
        for r in latest:
            x, y = realtime.report_cell(mountain, r)
            spots.append((x, y, f"📱{r.name[1:]} {r.people}명 {r.status_label}", colors.get(r.status, "#ffffff")))
        self.map_view.set_live_hikers(spots)
        counts = {key: sum(1 for r in latest if r.status == key) for key in realtime.STATUS_LABELS}
        people = sum(r.people for r in latest)
        text = getattr(self, "live_state", "")
        if latest:
            parts = [f"{realtime.STATUS_LABELS[k]} {n}" for k, n in counts.items() if n]
            last = max(r.time for r in latest)
            text = (f"📱 휴대폰 {len(latest)}대, {people}명 ({', '.join(parts)}) · 마지막 {last:%H:%M:%S}"
                    + (f"\n{text}" if text.startswith("⚠") else ""))
        group.set_live_summary(text, any(r.status != "done" for r in latest))

    def _import_live_hikers(self) -> None:
        """받은 휴대폰 위치 → 등산객 팀 (다음 실행의 대피 계산에 사용)"""
        from services import realtime
        mountain = self._current_mountain()
        if mountain is None or getattr(self, "preview", None) is None:
            return
        group = self.panel.hiker_group
        teams, skipped = realtime.reports_to_teams(mountain, realtime.latest_reports(self.live_reports),
                                                   group.nodes, group.edges, (self.preview.width, self.preview.height))
        note = f" (뺀 휴대폰: {', '.join(skipped)})" if skipped else ""
        if not teams:
            self.status_bar.show_message(f"팀으로 바꿀 수 있는 휴대폰 위치가 없습니다{note}", theme.ERROR)
            return
        group.set_teams(teams)
        self.status_bar.show_message(f"📱 받은 휴대폰 위치로 등산객 {len(teams)}팀을 만들었습니다. ▶ 실행으로 대피를 계산하세요.{note}")

    def _open_mobile_dialog(self) -> None:
        """(11·12단계) 관제: 지금 발화 지점·날씨를 휴대폰으로 (실시간 경보, 예비로 링크·QR)"""
        try:
            from views.mobile_dialog import MobileDialog
            dialog = MobileDialog(self.panel, self)
            dialog.alert_sent.connect(lambda _m: self.start_live_hikers())
            dialog.exec()
        except Exception as error:           # noqa: BLE001 — 아무 반응 없이 끝나지 않게 오류를 보여 준다
            import traceback
            traceback.print_exc()
            QMessageBox.warning(self, "휴대폰으로 보내기", f"창을 열지 못했습니다:\n{type(error).__name__}: {error}\n\n"
                                "명령 창(터미널)에 자세한 오류가 있습니다.")

    def _on_season_preview(self, season, snow_line_m: float) -> None:
        """(9단계) 왼쪽에서 계절을 고르면 바로 지도 색을 바꿔 보여 준다. (다음 실행 결과도 같은 계절)"""
        self.map_view.set_season(season, snow_line_m)

    def load_result_file(self, summary_path: Path, autoplay: bool = True) -> bool:
        """summary.json 을 읽어 지도에 결과를 붙이고 재생을 준비한다."""
        try:
            result = load_result(summary_path)
        except (OSError, ValueError, KeyError) as error:
            self.status_bar.show_message(f"결과 읽기 실패: {error}", theme.ERROR)
            self.log_console.append_gui_message(f"결과 읽기 실패: {summary_path} ({error})")
            return False
        self.result = result
        self.map_view.set_result(result)
        conservative = result.montecarlo.evacuation if result.montecarlo is not None else None
        self.evacuation_view.set_data(result.evacuation, result.map, conservative)
        self.suppression_view.set_data(result.suppression, result.map)
        self.stats_view.set_result(result)
        self.report_view.set_result(result)
        self.panel.set_map_size(result.map.width, result.map.height)
        self.playback.set_sun_provider(result.sun_at if result.daylight else None)   # (8단계) 시계 옆 해·달
        self.playback.set_range(result.end_time, result.map.start_time)   # 시각 0 으로 → 표 갱신
        r = result.summary["result"]
        self.status_bar.show_message(
            f"결과 '{result.map.name}': 피해 {r['burned_area_ha']:.1f} ha, 비화 {r['spot_fires']}회, "
            f"최대 확산 속도 {r['max_spread_rate_m_min']:.1f} m/분", theme.SUCCESS)
        if autoplay:
            self.playback.play()
        return True

    def run_simulation(self, base_path: Path, overrides: ScenarioOverrides) -> None:
        """설정 패널의 값으로 시나리오 파일을 만들고 C 엔진을 실행한다."""
        if self.runner.is_running():
            return
        try:
            scenario_path = write_scenario(base_path, overrides)
        except OSError as error:
            self.status_bar.show_message(f"시나리오 저장 실패: {error}", theme.ERROR)
            return
        self.log_console.append_gui_message(f"시나리오 저장: {scenario_path}")
        self.playback.pause()
        if self.runner.start(scenario_path, self.panel.run_mode()):   # evac 또는 optimize
            self.panel.set_running(True)
            self.status_bar.progress.setValue(0)

    # ------------------------------------------------------------------
    # 엔진 시그널
    # ------------------------------------------------------------------
    def _on_engine_line(self, line: EngineLine) -> None:
        self.log_console.append_line(line)
        self.status_bar.show_line(line)

    def _on_engine_finished(self, code: int, result_path: str) -> None:
        self.panel.set_running(False)
        expected = app_config.OUTPUT_DIR / app_config.GUI_SCENARIO_NAME / "summary.json"
        if code == 0 and (not result_path or not Path(result_path).exists()) and expected.exists():
            result_path = str(expected)       # 엔진이 알려 준 경로를 못 읽어도 GUI 가 정한 결과 폴더에서 찾음
        if code == 0 and result_path:
            self.status_bar.progress.setValue(100)
            before = (self.panel.ignition_x.value(), self.panel.ignition_y.value())
            if self.load_result_file(Path(result_path)) and self.result.map.ignitions:
                x, y = self.result.map.ignitions[0][0], self.result.map.ignitions[0][1]
                if (x, y) != before:      # 겨울에 눈 위 발화 지점을 엔진이 눈 아래 숲으로 옮긴 경우
                    self.panel.set_ignition(x, y)
                    self.status_bar.show_message(
                        f"발화 지점 {before}이 눈 덮인 곳이라 가장 가까운 눈 없는 숲 ({x}, {y})으로 옮겨 계산했습니다.",
                        theme.SUCCESS)
        else:
            self.status_bar.show_message(
                f"엔진이 오류로 끝났습니다 (종료 코드 {code}). '엔진 로그' 탭에서 [ERROR] 줄을 확인하세요.",
                theme.ERROR)
            self.tabs.setCurrentWidget(self.log_console)

    def _on_ignition_changed(self, x: int, y: int) -> None:
        self.map_view.set_ignitions([(x, y, 0.0)])

    # ------------------------------------------------------------------
    # 메뉴
    # ------------------------------------------------------------------
    def _open_result_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "결과 불러오기", str(app_config.OUTPUT_DIR),
                                              "summary.json (summary.json);;JSON (*.json)")
        if path:
            self.load_result_file(Path(path))

    def _open_output_folder(self) -> None:
        folder = self.result.output_dir if self.result is not None else app_config.OUTPUT_DIR
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _show_about(self) -> None:
        QMessageBox.about(self, "프로그램 정보",
                          "산불 확산 예측 및 등산객 대피 안내 시스템\n\n"
                          "C 계산 엔진(wildfire.exe) + Python GUI(PySide6, PyQtGraph)\n"
                          "C언어기초 팀 프로젝트")

    def closeEvent(self, event) -> None:
        self.live_listener.stop()
        self.runner.stop()
        self.runner.wait(3000)
        super().closeEvent(event)
