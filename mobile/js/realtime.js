// ============================================================
// realtime.js — 관제(PC) ↔ 등산객 휴대폰 실시간 연동 (12단계)
//   무료 공개 알림 서비스 ntfy(https://ntfy.sh)의 "채널"로 주고받는다. 가입·서버·키가 필요 없다.
//     <접두어>-<산>-fire    PC → 휴대폰 : 산불 경보 "m=…&fire=…&t=…&w=…" (링크와 같은 글), 해제 "m=<산>&clear=1"
//     <접두어>-<산>-hikers  휴대폰 → PC : 내 위치·대피 상태 (JSON, 등산객이 허락했을 때만)
//   산 지도를 열면 그 산의 경보 채널을 자동으로 구독한다 (긴급재난문자처럼 QR·문자 없이 받음).
//   ntfy 는 최근 메시지를 저장하므로 경보 뒤에 앱을 열어도 6시간 안의 경보를 받는다.
//   인터넷이 끊기면 받지 못하지만, 이미 받은 경보의 계산·안내는 지금처럼 휴대폰 안에서 오프라인으로 한다.
//   접두어·서버는 PC(gui/services/realtime.py)와 같아야 한다. 시험용으로 주소 뒤 ?ntfy=…&channel=… 로 바꿀 수 있다.
// ============================================================

const query = new URLSearchParams(location.search);
export const NTFY = (query.get('ntfy') || 'https://ntfy.sh').replace(/\/$/, '');
export const PREFIX = query.get('channel') || 'dieudieu-wf7k';
const FIRE_SINCE = '6h';
const SETTLE_MS = 400;      // 앱을 열 때 지난 메시지가 한꺼번에 오므로 잠깐 모아서 마지막 것만 처리

export const fireTopic = (mountain) => `${PREFIX}-${mountain}-fire`;
export const hikerTopic = (mountain) => `${PREFIX}-${mountain}-hikers`;

/** 경보 해제 글인가 */
export function isClear(text) {
  return /(^|[#?&])clear=1(&|$)/.test(text || '');
}

/**
 * 산불 경보 채널 듣기.
 *   onMessage({ id, time, text }) : 새 경보·해제 (여러 개가 한꺼번에 오면 가장 최근 것 하나만)
 *   onState('on' | 'connecting' | 'offline')
 */
export class FireChannel {
  constructor(onMessage, onState) {
    this.onMessage = onMessage;
    this.onState = onState;
    this.source = null;
    this.mountain = null;
    this.seen = new Set();
    this.pending = [];
    this.timer = null;
  }

  open(mountain) {
    this.close();
    this.mountain = mountain;
    this.seen = new Set();
    this.connect();
  }

  close() {
    if (this.source) this.source.close();
    this.source = null;
    clearTimeout(this.timer);
    this.pending = [];
  }

  /** 인터넷이 다시 되면 다시 연결 (EventSource 는 스스로도 다시 연결하지만, 끊긴 뒤 멈춘 경우 대비) */
  reconnect() {
    if (!this.mountain) return;
    if (this.source && this.source.readyState !== EventSource.CLOSED) return;
    this.connect();
  }

  connect() {
    if (typeof EventSource === 'undefined') { this.onState('offline'); return; }
    if (!navigator.onLine) { this.onState('offline'); return; }
    this.onState('connecting');
    // 다시 연결해도 같은 주소(since=6h)라 지난 메시지가 또 오므로 id 로 거른다
    const source = new EventSource(`${NTFY}/${fireTopic(this.mountain)}/sse?since=${FIRE_SINCE}`);
    this.source = source;
    source.onopen = () => this.onState('on');
    source.onerror = () => this.onState(navigator.onLine ? 'connecting' : 'offline');
    source.addEventListener('message', (e) => {
      let data;
      try { data = JSON.parse(e.data); } catch (err) { return; }
      if (!data || data.event !== 'message' || this.seen.has(data.id)) return;
      this.seen.add(data.id);
      this.pending.push({ id: data.id, time: new Date((data.time || 0) * 1000), text: data.message || '' });
      clearTimeout(this.timer);
      this.timer = setTimeout(() => this.flush(), SETTLE_MS);
    });
  }

  flush() {
    if (!this.pending.length) return;
    const latest = this.pending.reduce((a, b) => (b.time >= a.time ? b : a));
    this.pending = [];
    this.onMessage(latest);
  }
}

/** 휴대폰마다 한 번 정하는 짧은 번호 (이름·전화번호 대신. 관제 지도에 '📱a1b2' 로 보임) */
export function deviceId() {
  try {
    let id = localStorage.getItem('device');
    if (!id) {
      const bytes = new Uint8Array(2);
      crypto.getRandomValues(bytes);
      id = [...bytes].map((b) => b.toString(16).padStart(2, '0')).join('');
      localStorage.setItem('device', id);
    }
    return id;
  } catch (e) {
    return 'temp';
  }
}

/** 내 위치·대피 상태 보내기. 실패해도(오프라인 등) 조용히 false */
export async function sendLocation(mountain, report) {
  if (!navigator.onLine) return false;
  try {
    const r = await fetch(`${NTFY}/${hikerTopic(mountain)}`, { method: 'POST', body: JSON.stringify(report) });
    return r.ok;
  } catch (e) {
    return false;
  }
}
