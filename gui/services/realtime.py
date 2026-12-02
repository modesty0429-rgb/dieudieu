"""
실시간 연동: 관공서 PC ↔ 등산객 휴대폰 (12단계)

QR·문자 대신, 무료 공개 알림 서비스 ntfy(https://ntfy.sh)의 "채널(topic)"로 주고받는다.
가입·서버·API 키가 필요 없고, 같은 채널을 구독한 휴대폰에 1~2초 안에 전달된다.

    산마다 채널 두 개
      <접두어>-<산>-fire    PC → 휴대폰 : 산불 경보 (발화 지점·시각·날씨)  — 링크와 같은 글 "m=…&fire=…&t=…&w=…"
                                         경보 해제는 "m=<산>&clear=1"
      <접두어>-<산>-hikers  휴대폰 → PC : 등산객 위치·상태 (JSON 한 줄, 등산객이 허락했을 때만)

    휴대폰은 산 지도를 열면 그 산의 경보 채널을 자동으로 구독한다. (긴급재난문자처럼)
    PC 는 경보를 보낸 뒤 그 산의 등산객 채널을 듣고, 받은 위치를 지도에 보여 주고 대피 계산의 등산객 팀으로 쓸 수 있다.

ntfy 는 최근 메시지를 12시간 저장하므로, 경보 뒤에 앱을 연 휴대폰도 since=6h 로 받아 온다.
공개 서비스라 채널 이름을 아는 사람은 누구나 보낼 수 있다 (시연용: 추측하기 어려운 접두어 사용).
접두어·서버는 환경 변수 DIEUDIEU_CHANNEL / DIEUDIEU_NTFY 로 바꿀 수 있다. (휴대폰 앱 js/realtime.js 와 같아야 함)

Qt 와 상관없는 부분(채널 이름, 보내기, 받은 글 해석, 위치 → 등산객 팀)만 모았다. 받기 스레드는 views/live_hikers.py.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Iterator

import numpy as np

from services import hiker_setup as hs
from services import mountain_builder

NTFY_SERVER = os.environ.get("DIEUDIEU_NTFY", "https://ntfy.sh").rstrip("/")
CHANNEL_PREFIX = os.environ.get("DIEUDIEU_CHANNEL", "dieudieu-wf7k")
HIKER_MAX_AGE_MIN = 30          # 이보다 오래 소식이 없는 휴대폰은 지도에서 뺀다
FIRE_SINCE = "6h"               # 휴대폰이 앱을 열 때 받아 오는 지난 경보 범위

STATUS_LABELS = {"wait": "대기", "evac": "대피 중", "done": "대피 완료", "stuck": "고립·구조 필요"}


def fire_topic(mountain: str) -> str:
    return f"{CHANNEL_PREFIX}-{mountain}-fire"


def hiker_topic(mountain: str) -> str:
    return f"{CHANNEL_PREFIX}-{mountain}-hikers"


class RealtimeError(Exception):
    """보내기·받기 실패 (화면에 그대로 보여 줄 한국어 메시지)"""


# ----------------------------------------------------------------------
# 보내기
# ----------------------------------------------------------------------
def publish(topic: str, body: str, title: str | None = None, priority: int = 3,
            tags: str | None = None, timeout_sec: float = 10.0) -> dict:
    """채널에 글 하나를 보낸다. ntfy 가 돌려준 메시지 정보(id, time …)를 돌려준다."""
    request = urllib.request.Request(f"{NTFY_SERVER}/{topic}", data=body.encode("utf-8"), method="POST")
    # 머리글(header)은 ASCII 만 되므로 한글 제목은 RFC 2047 형식으로 감싼다
    if title:
        request.add_header("Title", _encode_header(title))
    request.add_header("Priority", str(priority))
    if tags:
        request.add_header("Tags", tags)
    try:
        with urllib.request.urlopen(request, timeout=timeout_sec) as response:
            return json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        raise RealtimeError(f"알림 서버가 거절했습니다 (HTTP {error.code}). 잠시 뒤 다시 보내세요.") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RealtimeError(f"알림 서버({NTFY_SERVER})에 연결하지 못했습니다. 인터넷 연결을 확인하세요. ({error})") from error


def _encode_header(text: str) -> str:
    if text.isascii():
        return text
    import base64
    return "=?UTF-8?B?" + base64.b64encode(text.encode("utf-8")).decode("ascii") + "?="


def clear_body(mountain: str) -> str:
    """경보 해제 글"""
    return f"m={mountain}&clear=1"


# ----------------------------------------------------------------------
# 받기 (ntfy 의 /json 스트림: 한 줄에 JSON 하나)
# ----------------------------------------------------------------------
@dataclass
class ChannelMessage:
    id: str
    time: datetime          # 서버가 받은 시각
    text: str


def parse_stream_line(line: str | bytes) -> ChannelMessage | None:
    """스트림 한 줄 → 메시지. keepalive·open 같은 다른 이벤트나 틀린 줄은 None"""
    if isinstance(line, bytes):
        line = line.decode("utf-8", errors="replace")
    line = line.strip()
    if not line:
        return None
    try:
        data = json.loads(line)
    except json.JSONDecodeError:
        return None
    if data.get("event") != "message" or "message" not in data:
        return None
    return ChannelMessage(str(data.get("id", "")), datetime.fromtimestamp(int(data.get("time", 0))), str(data["message"]))


def stream_url(topic: str, since: str) -> str:
    return f"{NTFY_SERVER}/{topic}/json?since={since}"


def read_stream(topic: str, since: str, timeout_sec: float = 75.0) -> Iterator[ChannelMessage]:
    """
    채널을 듣는다 (연결이 끊길 때까지 메시지를 하나씩 돌려줌). ntfy 는 45초마다 keepalive 를 보내므로
    timeout_sec 동안 아무것도 안 오면 끊긴 것으로 보고 RealtimeError. 다시 연결은 부르는 쪽이 한다.
    """
    try:
        with urllib.request.urlopen(stream_url(topic, since), timeout=timeout_sec) as response:
            for line in response:
                message = parse_stream_line(line)
                if message is not None:
                    yield message
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise RealtimeError(f"알림 서버 연결이 끊겼습니다 ({error})") from error


# ----------------------------------------------------------------------
# 등산객 위치 (휴대폰 → PC)
# ----------------------------------------------------------------------
@dataclass
class HikerReport:
    device: str             # 휴대폰마다 정한 짧은 번호 (이름·전화번호는 보내지 않음)
    people: int
    speed_kmh: float
    lat: float
    lon: float
    accuracy_m: float
    status: str             # wait / evac / done / stuck
    source: str             # gps / demo
    exit_name: str
    eta_min: float | None
    time: datetime          # 서버가 받은 시각

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def name(self) -> str:
        return f"폰{self.device}"


def parse_hiker(message: ChannelMessage) -> HikerReport | None:
    """휴대폰이 보낸 위치 글(JSON) → HikerReport. 틀린 글은 None (공개 채널이라 아무 글이나 올 수 있음)"""
    try:
        data = json.loads(message.text)
        lat, lon = float(data["lat"]), float(data["lon"])
        device = re.sub(r"[^0-9a-zA-Z]", "", str(data["id"]))[:8]
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
    if not device or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    eta = data.get("eta")
    return HikerReport(
        device=device,
        people=max(1, min(50, int(_number(data.get("n"), 1)))),
        speed_kmh=max(0.5, min(8.0, _number(data.get("sp"), hs.DEFAULT_SPEED_KMH))),
        lat=lat, lon=lon,
        accuracy_m=max(0.0, _number(data.get("acc"), 0.0)),
        status=str(data.get("st", "wait")) if str(data.get("st")) in STATUS_LABELS else "wait",
        source="gps" if data.get("src") == "gps" else "demo",
        exit_name=str(data.get("exit", ""))[:30],
        eta_min=_number(eta, None) if eta is not None else None,
        time=message.time,
    )


def _number(value, fallback):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return number if np.isfinite(number) else fallback


def latest_reports(reports: list[HikerReport], now: datetime | None = None,
                   max_age_min: float = HIKER_MAX_AGE_MIN) -> list[HikerReport]:
    """휴대폰마다 가장 최근 위치만, 오래된 것은 뺌. 받은 순서대로"""
    now = now or datetime.now()
    latest: dict[str, HikerReport] = {}
    for report in reports:
        old = latest.get(report.device)
        if old is None or report.time >= old.time:
            latest[report.device] = report
    return [r for r in latest.values() if (now - r.time).total_seconds() <= max_age_min * 60]


def report_cell(mountain_id: str, report: HikerReport) -> tuple[float, float]:
    """위경도 → 이 산 지도의 칸 (실수)"""
    spec = mountain_builder.grid_spec(mountain_builder.find_mountain(mountain_id))
    x, y = mountain_builder.latlon_to_grid(np.array([report.lat]), np.array([report.lon]), spec)
    return float(x[0]), float(y[0])


def reports_to_teams(mountain_id: str, reports: list[HikerReport], nodes, edges,
                     map_size: tuple[int, int]) -> tuple[list[hs.TeamSpec], list[str]]:
    """
    받은 휴대폰 위치 → 대피 계산용 등산객 팀. 가장 가까운 등산로 위로 옮긴다 (C 엔진은 등산로에서 출발).
    지도 밖·등산로에서 360 m 넘게 떨어진 휴대폰, 이미 대피를 마친 휴대폰은 빼고 그 이유를 돌려준다.
    """
    teams: list[hs.TeamSpec] = []
    skipped: list[str] = []
    width, height = map_size
    for report in reports:
        if report.status == "done":
            skipped.append(f"{report.name}: 이미 대피 완료")
            continue
        x, y = report_cell(mountain_id, report)
        if not (0 <= x < width and 0 <= y < height):
            skipped.append(f"{report.name}: 지도 밖")
            continue
        snap = hs.snap_to_trail(nodes, edges, x, y)
        if snap is None:
            skipped.append(f"{report.name}: 등산로에서 너무 멂")
            continue
        if len(teams) >= hs.MAX_TEAMS:
            skipped.append(f"{report.name}: 팀은 {hs.MAX_TEAMS}개까지")
            continue
        teams.append(hs.TeamSpec(report.name, report.people, round(report.speed_kmh, 1), snap.node_id, snap.x, snap.y))
    return teams, skipped
