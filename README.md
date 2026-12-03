# 산불 확산 예측 및 등산객 대피 안내 시스템

기상 데이터를 받아 산불이 어떻게 번질지 예측하고, 산에 있는 등산객에게 가장 안전한 대피 경로를 안내하며,
방화선·진화 헬기를 어디에 배치하면 피해가 가장 줄어드는지 계산하는 시스템입니다. (C언어기초 팀 프로젝트)

**목표**: ① 기상 상태에 따른 산불 확산 양상 확인 → ② 예측해서 대피로 설정 → ③ 효율적인 산불 진압

| | PC 프로그램 (관공서용) | 휴대폰 앱 (등산객용) |
|---|---|---|
| 누가 | 소방서·산림청·지자체 | 등산객 |
| 하는 일 | 기상 상황에 따른 산불 번짐 예측, 소방 헬기·방화선 배치, 등산객 위치와 대피 경로 파악 | 방문할 산의 지도·등산로를 미리 내려받고, 산불이 나면 내 위치와 불 번짐으로 최적의 대피로 안내 |
| 실행 | `WildfireResponse.exe` (또는 개발 중 `실행.bat`) | 휴대폰 브라우저에서 설치, 인터넷 없이 동작 |

- **C 계산 엔진** (`c_core/`, `wildfire.exe`, 약 10,100줄): 지도 읽기, 확산 시뮬레이션, 대피 경로, 진화 전략, 몬테카를로 등 모든 계산
- **Python** (`gui/`·`tools/`, 약 9,400줄): PC 화면, 애니메이션, 기상청 API, 실제 산 자료(지형·임상도·등산로) 변환
- **JavaScript** (`mobile/`, 약 1,600줄): 휴대폰 화면만. 계산은 같은 C 엔진을 WebAssembly 로 돌림
- 실제 산 6곳: 북한산·설악산·오대산(충남 금산)·지리산·팔공산(전북 장수)·한라산

![PC 화면: 북한산, 발화 280분 뒤 등산객 5팀이 모두 하산](docs/images/gui_map_evacuation.png)

> 설계는 [`docs/PROJECT_SPECIFICATION.md`](docs/PROJECT_SPECIFICATION.md), 계산 모델은 [`docs/model.md`](docs/model.md),
> 발표 자료는 [`docs/presentation_notes.md`](docs/presentation_notes.md), 단계별 기록은 [`docs/CHANGELOG.md`](docs/CHANGELOG.md)

---

## 빠른 시작

**프로그램만 쓸 때 (Python·Visual Studio 필요 없음)**: 배포용 `WildfireResponse.zip` 을 풀고 `WildfireResponse.exe` 를 더블클릭합니다.

**저장소에서 실행할 때**: 저장소 폴더의 **`실행.bat`** 을 더블클릭합니다. (Python 3.12, Visual Studio 2022 필요)
처음 한 번 라이브러리를 설치하고, C 엔진이 없거나 C 코드가 바뀌었으면 자동으로 빌드한 뒤 프로그램을 엽니다.

**배포용 앱 만들기**: 저장소 폴더의 **`make_app.bat`** 을 더블클릭합니다. (몇 분)
`dist\WildfireResponse\WildfireResponse.exe` 와 `dist\WildfireResponse.zip` 이 생깁니다. 확인하려면 명령 창에서
`dist\WildfireResponse\WildfireResponse.exe --selftest` → `dist\WildfireResponse\output\selftest.txt` 에 "결과: 성공".
**과제 제출용 zip**: `make_app.bat` 다음에 **`make_submission.bat`** → `dist\C언어 프로그램 소스코드 16팀-20261904_20261919.zip` (zip 안 폴더 이름 "산불 대피 안내 시스템", 개발용 파일·API 키는 빼고 실행파일·소스·자료를 넣음).
다시 만들 때는 앱을 닫고 실행합니다. 예전 앱 폴더는 새로 만들어지지만, 넣어 둔 API 키(`config\api_keys.ini`)는 자동으로 옮겨 둡니다 (배포용 zip 에는 넣지 않음).

**직접 하려면**: `c_core\build.bat` (일반 명령 창에서도 Visual Studio 를 찾아 빌드) → `python -m pip install -r gui/requirements.txt` → `python gui/main.py`.
자동 테스트는 `python tools/run_tests.py` (102개).

**휴대폰 앱**: 휴대폰 브라우저로 `https://modesty0429-rgb.github.io/dieudieu/mobile/` 을 열고 홈 화면에 추가합니다. (5-2 참고)

**"cl.exe 를 찾을 수 없습니다"가 나오면**: Visual Studio 2022 에 C++ 컴파일러가 없는 경우입니다.
Visual Studio Installer → 수정 → **"C++를 사용한 데스크톱 개발"** 을 체크해 설치한 뒤 다시 실행하세요. (VS Code 는 Visual Studio 가 아닙니다)
설치돼 있는데도 나오면 `vcvars64.bat` 위치를 찾아(예: `where /r "C:\Program Files" vcvars64.bat`) 명령 창에서 `set WF_VCVARS=그 경로` 를 입력한 뒤 같은 창에서 `실행.bat` 을 실행하세요.

---

## 기능

| 기능 | 내용 |
|---|---|
| 산불 확산 예측 | 연료(숲 종류)·경사·바람·습도를 반영한 Rothermel 단순화 모델, 300×300칸(30 m, 9 km × 9 km) 격자에서 1분 단위로 10시간 진행, 비화(불티) |
| 연료 수분 | 기온·습도 → 평형 수분(Simard 1968) → 1시간 지연, 남향 사면 보정 |
| 등산객 대피 | 경보가 나면 모든 팀이 산 아래 등산로 입구(주차장·들머리)로 하산. 등산로 그래프 위에서 "불 도착 시각 − 내가 지나는 시각"(안전 여유)이 가장 큰 경로(다익스트라 변형), 여유가 같으면 연기를 덜 지나는 길. 경사에 따른 보행 속도(Tobler), 5단계 경보(정상·주의·대피준비·즉시대피·고립) |
| 진화 전략 | 점화 트리 + 탐욕법으로 방화선 위치 탐색, 헬기 살수, 대응 없음 / 방화선 / 헬기 / 둘 다 4가지 비교(피해 면적·위험 등산객) |
| 헬기 살수 계획표 | 관공서용: 출동 차수·호기·시각·위경도·"백록담에서 남서쪽 2.7 km" 같은 위치·목적을 표로, CSV 저장 |
| 몬테카를로 | N회 반복(비화·기상 오차) → 연소 확률 지도, 피해 면적 분포, "가장 이른 10%" 기준 보수적 대피 안내 |
| 실제 기상 | 기상청 단기예보 API, 기상청 과거 관측(ASOS) → 엔진 기상 파일. 키가 없으면 직접 입력·계절 평년 날씨·샘플 파일 |
| 실제 산 | 6곳 모두 실제 지형(SRTM 30 m), 산림청 1:5,000 임상도, 산림청 등산로(한라산은 OpenStreetMap) |
| 낮/밤 | 날짜·위치로 해의 높이를 계산 → 일몰 후 등산객은 천천히 걷고(60%), 진화 헬기는 철수. 지도가 시각에 따라 어두워지고 밤에는 불빛이 번져 보임 |
| 사계절 | 기상청 평년값으로 계절별 하루 날씨(봄 건조·강풍, 여름 습함, 가을 건조, 겨울 건조·추위)를 만들고, 겨울엔 해발 600 m 위가 눈에 덮여 불이 못 넘어감. 지도도 봄 진달래·벚꽃·개나리, 여름 초록, 가을 단풍·은행, 겨울 눈·서리·자줏빛 숲으로 바뀜 |
| 📱 휴대폰 앱 | 등산객용 오프라인 대피 안내 앱(설치형 웹앱). **같은 C 엔진을 WebAssembly 로 컴파일해 휴대폰 안에서 인터넷 없이** 확산·대피 경로·경보를 계산. GPS 내 위치, **관제(PC)의 산불 경보를 실시간으로 자동 수신**(예비: 링크·문자·QR), 허락하면 내 위치·대피 상태를 관제로 전송, 바라보는 방향 기준 방향 안내(나침반), 경보가 오르면 알림·진동·경고음 |
| 등산객 팀 | 팀 수 1~10, 팀마다 이름·인원·걷는 속도·위치를 GUI에서 바꿈. 지도에서 등산로 아무 곳이나 찍으면 그 자리에서 출발 |
| GUI | 지도 애니메이션, 대피 안내, 전략 나란히 비교, 헬기 계획표, 통계 그래프, HTML 리포트 저장, ↺ 초기화 |

| | |
|---|---|
| ![진화 전략 비교와 헬기 살수 계획표 (한라산)](docs/images/gui_suppression.png) | ![통계 (북한산)](docs/images/gui_stats.png) |
| ![밤 20:00 (북한산)](docs/images/gui_night.png) | ![PC 관제: 휴대폰으로 보내기](docs/images/gui_mobile_dialog.png) |
| ![휴대폰 앱: 지도·대피 준비·경로 (북한산)](docs/images/mobile_flow.png) | |

---

## 1. 폴더 구조

```
(저장소 폴더)/
├── c_core/            C 계산 엔진
│   ├── include/       헤더 (구조체 정의: wf_types.h)
│   ├── src/           소스 (기능별 26개 파일)
│   ├── build.bat      Windows 빌드 스크립트 (Visual Studio 2022)
│   └── build.sh       macOS/Linux 확인용 빌드 스크립트
├── gui/               Python GUI
│   ├── main.py        시작점
│   ├── views/         화면 (지도, 대피, 진화 전략, 통계, 리포트, 기상 대화상자 ...)
│   └── services/      엔진 실행, 결과 읽기, 시나리오 쓰기, 기상 API, 헬기 계획표, 실제 산 자료 변환
├── mobile/            휴대폰 앱 (HTML·JavaScript, engine/wildfire.wasm = 같은 C 엔진)
├── data/
│   ├── mountains/     실제 산 6곳 (산마다 지형·연료 .asc, 등산로, 등산객, 정보), mountains.json
│   ├── weather/       기상 데이터 (CSV, 샘플), ASOS 관측소 목록
│   ├── scenarios/     산별 시나리오 (.ini), 연료 모델 표, 계절 프리셋, tests/ (오류 확인용)
│   └── raw/           산림청·OSM 원본 자료를 두는 곳 (git 제외)
├── config/            API 키 양식 (api_keys.example.ini)
├── output/            엔진이 저장하는 결과 (git 제외)
├── tools/             run_tests.py (자동 테스트), count_lines.py, build_wasm.sh·build_mobile.py (휴대폰), app/ (exe 묶기)
├── 실행.bat · make_app.bat   PC 프로그램 실행 · 배포용 exe 만들기
└── docs/              설계·모델·발표 자료, 변경 기록, 줄 수, 화면 그림, 프롬프트 기록
```

## 2. 준비물

| 항목 | 버전 | 용도 |
|---|---|---|
| Visual Studio 2022 | "C++를 사용한 데스크톱 개발" 워크로드 | C 엔진 빌드 (MSVC) |
| Python | 3.12 | GUI, 실제 산 자료 변환 |
| Python 패키지 | `python -m pip install -r gui/requirements.txt` (`실행.bat` 이 자동 설치) | numpy, PySide6, pyqtgraph, requests, pillow, qrcode (자료 변환용 pyshp, pyproj, pyarrow) |

## 3. C 엔진 빌드

### 방법 A: build.bat (추천)

1. 저장소의 `c_core` 폴더에서 `build.bat` 을 실행합니다. 일반 명령 창에서도 Visual Studio 를 찾아 컴파일러 환경을 불러옵니다.
   찾지 못하면 시작 메뉴의 **"Developer Command Prompt for VS 2022"** 에서 다시 실행하세요.
2. 그래도 `cl.exe` 를 찾지 못하면 Visual Studio Installer → 수정 → "C++를 사용한 데스크톱 개발"이 설치돼 있는지 확인합니다.

```bat
cd (저장소 폴더)\c_core
build.bat
```

성공하면 `c_core\bin\wildfire.exe` 가 만들어집니다.
사용하는 컴파일 옵션: `/std:c11 /W4 /utf-8 /O2 /D_CRT_SECURE_NO_WARNINGS`

### 방법 B: Visual Studio 빈 프로젝트

1. Visual Studio 2022 → **새 프로젝트 만들기** → **빈 프로젝트**(C++) → 이름 `wildfire`, 위치는 아무 곳이나.
2. 솔루션 탐색기에서 **소스 파일** 우클릭 → **추가 → 기존 항목** → `c_core\src\*.c` 를 모두 선택.
3. **헤더 파일** 우클릭 → **추가 → 기존 항목** → `c_core\include\*.h` 를 모두 선택.
4. 프로젝트 우클릭 → **속성** (위쪽 "구성"을 **모든 구성**, "플랫폼"을 **x64**로 선택한 뒤 아래를 설정)

   | 위치 | 항목 | 값 |
   |---|---|---|
   | C/C++ → 일반 | 추가 포함 디렉터리 | `(저장소 폴더)\c_core\include` (실제 경로) |
   | C/C++ → 일반 | 경고 수준 | 수준 4 (`/W4`) |
   | C/C++ → 일반 | SDL 검사 | 아니요 (`/sdl-`) |
   | C/C++ → 언어 | C 언어 표준 | ISO C11 표준 (`/std:c11`) |
   | C/C++ → 전처리기 | 전처리기 정의 | 맨 앞에 `_CRT_SECURE_NO_WARNINGS;` 추가 |
   | C/C++ → 명령줄 | 추가 옵션 | `/utf-8` |
   | 링커 → 시스템 | 하위 시스템 | 콘솔 (`/SUBSYSTEM:CONSOLE`) |
   | 디버깅 | 명령 인수 | `..\data\scenarios\mountain_bukhansan.ini --mode printmap` |
   | 디버깅 | 작업 디렉터리 | `(저장소 폴더)\c_core` (실제 경로) |

5. **Ctrl+Shift+B** 로 빌드, **Ctrl+F5** 로 실행.

> `/utf-8` 이 없으면 한글 주석·메시지 때문에 경고(C4819)나 글자 깨짐이 생깁니다.
> GUI는 먼저 `c_core\bin\wildfire.exe` 를 찾고, 없으면 `c_core` 폴더 안의 다른 `wildfire.exe`(예: 방법 B의 `x64\Debug`)를 찾아 씁니다.
> Visual Studio 프로젝트를 `c_core` 바깥에 만들었다면 만들어진 exe 를 `c_core\bin\` 으로 복사하세요.

### 문제 해결: "엔진 실행 파일이 없습니다"가 뜰 때

`build.bat` 은 **build.bat 파일이 있는 폴더의 `bin\`** 에 exe 를 만듭니다. 빌드가 성공했는데도 이 오류가 나면 대개 **다른 복사본에서 빌드한 경우**입니다.

- GitHub에서 ZIP으로 받으면 `dieudieu-main\dieudieu-main\` 처럼 폴더가 두 겹이 되기 쉽습니다. 압축을 여러 번 풀었거나 ZIP 안에서 바로 실행하지 않았는지 확인하세요.
- GUI 오류 메시지의 "이 GUI 가 쓰는 c_core 폴더"와, 빌드 끝에 나오는 `[빌드 성공] (경로)\bin\wildfire.exe` 의 경로가 같은지 비교하세요.
- 경로가 같은데도 exe 가 없으면 **백신이 오탐으로 격리**한 경우입니다. 직접 컴파일한 서명 없는 새 exe 는 백신이 의심하는 경우가 많습니다.
  - **Windows Defender**: Windows 보안 → 바이러스 및 위협 방지 → 보호 기록에서 확인·복원
  - **알약 등 다른 백신**: Windows 보호 기록에는 남지 않습니다. 그 백신의 검역소(격리 목록)를 확인하세요.
  - 해결: 빌드 때 탐지 창에서 "치료" 대신 예외·허용을 고르거나, 백신의 예외 설정에 **`c_core` 폴더만** 추가한 뒤 다시 빌드합니다. (드라이브 전체를 예외로 두지 말 것)
  - 엔진(`wildfire.exe`)은 프로젝트 폴더의 파일을 읽고 결과 파일을 쓰기만 하며, 네트워크에 접속하지 않습니다. (기상 API 는 Python GUI 가 담당)

### (참고) macOS / Linux

```bash
cd c_core && ./build.sh
```

## 4. 엔진 실행 (명령줄)

`c_core` 폴더에서 실행합니다.

```
wildfire.exe <시나리오.ini> [--mode 모드] [--out 결과폴더] [--seed 시드] [--step 칸] [--map-every 분]
```

| 옵션 | 설명 |
|---|---|
| `--mode printmap` | 시나리오 요약, 지형 통계, 고도·연료 지도를 콘솔에 출력 |
| `--mode run` | 산불 확산 시뮬레이션 + 결과 저장 (기본값) |
| `--mode evac` | run + 등산객 대피 경로·경보 (`evacuation.json`) |
| `--mode optimize` | evac + 방화선 배치 최적화 + 진화 전략 4가지 비교 (`suppression.json`, 전략별 격자 CSV) |
| `--mode mc` | evac + 몬테카를로 반복 실험 (`mc_summary.json`, `burn_probability.csv`, `arrival_early.csv`, `evacuation_mc.json`) |
| `--mode all` | 위의 모든 계산 |
| `--out <폴더>` | 결과 폴더 지정 (시나리오의 `output_dir` 대신) |
| `--seed <정수>` | 난수 시드 지정 (같은 시드 → 항상 같은 결과) |
| `--step <정수>` | 콘솔 지도에서 몇 칸마다 한 글자를 찍을지 |
| `--map-every <분>` | 이 간격마다 콘솔에 화재 지도 출력 |

종료 코드: `0` 성공, `1` 입력 오류, `2` 메모리 부족, `3` 결과 저장 실패 등 기타

### 4-1. 제공 시나리오 (`data/scenarios/`)

| 파일 | 내용 |
|---|---|
| `mountain_<산>.ini` | **실제 산** 6곳(북한산·설악산·오대산(충남 금산)·지리산·팔공산(전북 장수)·한라산). 봄철 건조한 날, 10시간, 시간별 기상 파일 (7-1 참고) |
| `season_presets.ini` | GUI "계절" 선택 값 (봄·여름·가을·겨울: 대표 날짜, 연료 수분, 눈 경계). 어떤 시나리오든 `[weather] mode = season` + `[season] season = winter`처럼 쓸 수도 있음 |
| `tests/*.ini` | 일부러 틀린 시나리오 5개 (오류 메시지 확인용) |

### 4-2. 실행 예

```bat
bin\wildfire.exe ..\data\scenarios\mountain_bukhansan.ini --mode printmap
bin\wildfire.exe ..\data\scenarios\mountain_bukhansan.ini --mode run --map-every 60
bin\wildfire.exe ..\data\scenarios\mountain_seoraksan.ini --mode evac
bin\wildfire.exe ..\data\scenarios\mountain_jirisan.ini --mode optimize
bin\wildfire.exe ..\data\scenarios\mountain_bukhansan.ini --mode mc
bin\wildfire.exe ..\data\scenarios\mountain_bukhansan.ini --mode all --seed 7 --out ..\output\seed7
```

- **run**: 30분 간격 통계 표와 마지막 시각의 화재 지도(`@` 연소 중, `x` 전소)
- **evac**: 팀별 출발 시각, 산 아래 입구까지의 추천 경로(예: `백운대 → 갈림길39 → … → 들머리14`), 최소 안전 여유, 결과(대피 완료 / 고립)
- **optimize**: 방화선 배치 과정(`방화선 1단계 ...`)과 전략 비교표
- **mc**: 피해 면적 통계, 분포 막대그래프, 기본 / 보수적 대피 비교

### 4-3. 결과 파일 (`output/<시나리오 이름>/`)

| 파일 | 내용 |
|---|---|
| `summary.json` | 시나리오·격자 정보, 최종 피해 면적, 비화 횟수, **이번 실행에서 만든 결과 파일 목록** |
| `arrival_time.csv` / `burnout_time.csv` | 셀별 불 도착·전소 시각(분), 없으면 -1 (한 줄 = 격자 한 행, 첫 줄이 북쪽) |
| `fire_events.csv` | `time_min,x,y,state` — 상태가 바뀐 셀만 시간순 |
| `stats.csv` | 10분 간격 통계 (연소 중 셀, 피해 면적, 최대 확산 속도, 비화, 기상, 연료 수분) |
| `evacuation.json` | 팀별 경로·출발·도착·안전 여유, 1분 간격 위치·경보·남은 시간 |
| `suppression.json`, `suppression_<전략>_*.csv` | 방화선 셀과 배치 단계, 전략별 결과·헬기 살수 기록·격자 |
| `mc_summary.json`, `burn_probability.csv`, `arrival_early.csv`, `evacuation_mc.json` | 몬테카를로 통계, 연소 확률, 보수적 도착 시각, 보수적 대피 |
| `run.log` | 콘솔 로그 사본 |
| `report/` | GUI에서 저장한 리포트 (report.html + PNG) |

### 4-4. 오류 메시지 확인

```bat
bin\wildfire.exe ..\data\scenarios\tests\bad_values.ini --mode printmap
```

`[ERROR] ...bad_values.ini 13번째 줄: [time] time_step_min 의 값 'abc'는 숫자가 아님` 처럼
"몇 번째 줄의 어떤 값이 왜 틀렸는지"를 한꺼번에 알려 주고 종료 코드 1로 끝납니다.

## 5. GUI

| 화면 | 사용법 |
|---|---|
| 맨 위 "엔진 상태" | C 엔진이 출력하는 `[INFO]`, `[PROGRESS]` 줄과 진행률이 실시간으로 표시됨 |
| 왼쪽 "시나리오 설정" | 산(기본 설정), 계절, 발화 지점, 등산객 팀, 기상(시나리오 파일 / 계절 평년 / 직접 입력), 진행 시간, 시드 → **🔥 시뮬레이션 실행** |
| ☁ 실제 기상 데이터 불러오기 | 기상청 단기예보(앞으로) 또는 과거 관측(ASOS, 어제까지)을 받거나(인터넷·API 키 필요), 저장된 기상 파일(샘플 포함)을 골라 시나리오의 기상·시작 시각으로 사용 |
| 왼쪽 "진화 자원" | 방화선 칸 수·완성 시각, 헬기 대수·출동 간격. "진화 전략 비교 포함"을 끄면 확산 + 대피만 계산 (더 빠름) |
| 왼쪽 "낮/밤" | 낮/밤 반영 여부, 시작 시각, 밤 보행 속도, 해가 진 뒤 헬기 출동 중지. 17시 전후로 시작하면 일몰 후 효과를 볼 수 있음 |
| 왼쪽 "몬테카를로" | 반복 실험 포함 여부와 횟수 |
| 지도 탭 | 음영기복 + 연료 색 + 등고선 위에 불(노랑 → 빨강 → 검정), 등산로, 대피소·주차장, 등산객(◆, 경보 색으로 이동), 대피 경로(초록 = 안전, 빨강 = 위험), 발화 지점(★). **지도를 클릭하면 발화 지점이 바뀜**, 마우스를 올리면 셀 정보 |
| 재생 컨트롤 | ▶ 재생 / ⏸ 일시정지, 타임라인 슬라이더, 재생 속도 |
| 오른쪽 "대피 안내" | 팀별 경보 배지, 상태, 남은 시간, 최소 안전 여유, 목적지. 행을 고르면 지도에서 경로 강조. "예측 기준"에서 기본 / 보수적(몬테카를로) 선택 |
| 진화 전략 탭 | 전략 4가지 비교표 + 고른 두 전략을 나란히 재생하는 지도 2개 (방화선 흰 칸, 헬기 살수 하늘색 원) + **헬기 살수 계획표** (줄을 누르면 지도가 그 위치로 이동, CSV 저장) |
| 통계 탭 | 피해 면적·확산 속도·연소 셀·기상·연료 수분 그래프, 몬테카를로 분포, 연소 확률 지도 |
| 리포트 탭 | 결과 요약 미리보기, **리포트 저장** → `output/<이름>/report/report.html` + PNG (브라우저에서 인쇄 → PDF) |
| 엔진 로그 탭 | C 엔진 출력 전체. 엔진이 오류로 끝나면 자동으로 이 탭으로 이동 |
| ↺ 초기화 | 지금 고른 산의 처음 설정(발화 지점·기상·진화 자원·계절·낮밤·등산객 팀)으로 되돌리고 지도의 결과를 지움 |
| 파일 메뉴 | 예전 결과(`summary.json`) 불러오기, 결과 폴더 열기, 📡 휴대폰으로 산불 경보 보내기 (실시간, 예비로 링크·QR) |
| 등산객 팀 → 📡 휴대폰 실시간 위치 받기 | 등산객 앱이 보낸 위치·대피 상태(대피 중·완료·구조 필요)를 지도에 📱로 표시, **받은 위치로 팀 바꾸기** → 실제 등산객 위치로 대피 계산 |

GUI는 설정을 `data/scenarios/gui_custom.ini` 로 저장한 뒤 `c_core` 폴더에서 엔진을 실행하고, 결과는 `output/gui_custom/` 에 저장됩니다.

### 5-1. 기상청 API 키 설정 (실제 기상 데이터를 쓸 때만)

1. 공공데이터포털(data.go.kr)에서 활용 신청합니다. (승인 후 키가 동작하기까지 시간이 걸릴 수 있음)
   - 앞으로의 날씨: **"기상청_단기예보 ((구)_동네예보) 조회서비스"**
   - 과거의 실제 날씨: **"기상청_지상(종관, ASOS) 시간자료 조회서비스"** — 같은 키를 쓰지만 서비스마다 신청해야 합니다
2. `config/api_keys.example.ini` 를 같은 폴더에 `api_keys.ini` 로 복사하고, `service_key =` 뒤에 일반 인증키를 붙여 넣습니다. (Encoding / Decoding 키 모두 가능)
3. `api_keys.ini` 는 `.gitignore` 에 들어 있어 GitHub에 올라가지 않습니다. **키를 코드나 다른 파일에 쓰지 마세요.**

키가 없거나 인터넷이 안 되면 대화상자에서 "저장된 기상 파일 사용"으로 샘플 파일을 고르면 됩니다.

**과거 관측**: 기상 창에서 "과거 관측"을 고르면 산에서 가까운 관측소 3곳(`data/weather/asos_stations.csv`)이 나오고,
날짜·시각·시간 수를 정해 그날의 시간별 기온·습도·풍속·풍향을 받습니다. 어제까지 받을 수 있습니다.
시뮬레이션 시작 시각이 그 날짜로 바뀌므로 계절·낮밤도 그날에 맞춰집니다.

## 5-2. 📱 휴대폰 앱 (등산객용 오프라인 대피 안내)

산에서는 인터넷이 잘 안 잡힌다. 그래서 **지도·등산로·C 엔진을 휴대폰에 저장해 두고, 불이 난 곳(숫자 몇 개)만 받으면 휴대폰이 직접 계산**한다.

| 정보 | 어떻게 아나 | 통신 |
|---|---|---|
| 내 위치 | GPS (인공위성 신호) | 필요 없음 |
| 날짜·시각·계절·낮밤 | 휴대폰 시계 → C 엔진이 계절·일몰 계산 | 필요 없음 |
| 지형·숲·등산로 | 처음 한 번 받아 저장 (서비스 워커) | 처음 한 번만 |
| 불이 난 곳·날씨 | **관제(PC)의 실시간 경보** (산 지도를 열면 그 산의 경보 채널을 자동 구독), 예비로 링크·문자·QR, 또는 연기가 보이는 곳을 지도에서 찍기. 날씨가 없으면 그 계절 평년 날씨 | 잠깐만 |
| 내 위치 보내기 (허락했을 때만) | 위치·인원·대피 상태를 관제로 (이름·전화번호 없이 휴대폰 번호 4자리) | 될 때마다 |
| 확산·대피 경로·경보 | **휴대폰 안의 C 엔진** (`mobile/engine/wildfire.wasm`, C 코드를 그대로 WebAssembly 로 컴파일) | 필요 없음 |

- 주소: `https://modesty0429-rgb.github.io/dieudieu/mobile/` (저장소 **Settings → Pages → Deploy from a branch → main / (root)** 를 한 번 켜야 함)
- 휴대폰에서 열고 **홈 화면에 추가**하면 앱처럼 켜지고, 비행기 모드에서도 열림
- **실시간 연동** (무료 공개 알림 서비스 [ntfy](https://ntfy.sh), 가입·키 필요 없음)
  - 관제(PC): **파일 → 📡 휴대폰으로 산불 경보 보내기 → "이 산 등산객 휴대폰에 경보 보내기"** → 그 산 지도를 연 휴대폰이 1~2초 안에
    경고음과 함께 대피로를 계산 (앱을 나중에 열어도 6시간 안의 경보를 받음). "경보 해제"도 있음
  - 휴대폰: 경보를 처음 받으면 "내 위치를 관제에 보낼까요?"를 물어봄 → 허락하면 위치·대피 상태를 보냄 (⚙ 설정에서 끄기)
  - 채널: `dieudieu-wf7k-<산>-fire`(PC → 휴대폰, 링크와 같은 글), `dieudieu-wf7k-<산>-hikers`(휴대폰 → PC, JSON)
  - 공개 서비스라 채널 이름을 아는 사람은 누구나 보낼 수 있음 (교육용 시연 범위). 실제 서비스라면 인증과 재난문자(셀 방송) 연계 필요
  - 인터넷 없이 시험: `python tools/fake_ntfy.py 8790` → PC 는 `set DIEUDIEU_NTFY=http://<PC IP>:8790`, 휴대폰은 `…/mobile/?ntfy=http://<PC IP>:8790`
- **예비 (알림 서버를 못 쓸 때)**: 같은 창의 "예비" → 링크와 QR 코드. 링크 예:
  `…/mobile/#m=bukhansan&fire=37.64202,126.95745&t=2026-04-05T13:00&w=6,270,25,18` (기상청 인증키는 PC 에만 있음)
- **데모 모드**(산에 있지 않을 때): ▶ 데모 → 지도에서 내 위치 찍기 → 예시 산불 받기(봄철 건조·강풍, 바람 불어오는 쪽 숲) →
  시간 빠르게(×60) → 경보가 주의 → 대피 준비 → 즉시 대피로 오르며 알림·진동·경고음(아이폰은 진동 대신 소리) → "안내대로 걸어서 대피"를 켜면 경로를 따라 이동해 대피 완료
- 다시 만들기: `bash tools/build_wasm.sh` (C 엔진 → wasm, wasi-sdk 자동 다운로드), `python tools/build_mobile.py` (계절별 바탕 지도·산 정보)
- 시험: `node tools/mobile_test.mjs` (자동 테스트에도 포함: 휴대폰 엔진과 PC 엔진의 결과가 9만 칸 모두 같은지 확인)
- 내려받기 크기: 앱 + 엔진 약 0.6 MB, 산 하나 약 1.5 MB

| 파일 | 내용 |
|---|---|
| `mobile/index.html`, `style.css` | 휴대폰 화면 |
| `mobile/js/app.js` | 흐름: 산 자료 → 내 위치 → 불 정보 → 엔진 → 경보·알림 |
| `mobile/js/engine_core.js`, `engine_worker.js` | C 엔진(wasm)을 메모리 속 파일로 실행 (화면이 멈추지 않게 Web Worker) |
| `mobile/js/trails.js` | 내 위치를 등산로에 붙여 출발 지점 만들기 (GUI hiker_setup 과 같은 방법) |
| `mobile/js/status.js` | 지금 시각의 경보 단계(C evac_alert.c 와 같은 기준), 밤 정도, 대피 이동 |
| `mobile/js/fireinfo.js`, `geo.js`, `ini.js`, `fuel.js`, `mapview.js` | 발화 정보 링크, 위경도↔칸, 시나리오 만들기, 숲 찾기, 지도 그리기 |
| `mobile/js/realtime.js` | 실시간 연동: 경보 채널 구독(EventSource), 내 위치 보내기 (PC 쪽은 `gui/services/realtime.py`) |
| `mobile/sw.js`, `manifest.webmanifest` | 오프라인 저장, 홈 화면 앱 |
| `mobile/vendor/browser_wasi_shim/` | WASI 실행 도구 (오픈소스, MIT/Apache-2.0) |

## 6. 자동 테스트

```bash
python tools/run_tests.py
```

북한산을 기준으로 88개를 시험합니다: 엔진 모드별 실행, 오류 시나리오, 재현성(같은 시드 → 같은 결과), 경계 조건(등산객 없음, 진화 자원 0, 불이 안 붙음, 젖은 연료), 대피(전원 하산·연기 회피), 진화 전략·헬기 계획표, 낮밤·계절, 기상 자료, 휴대폰 엔진과 PC 엔진 결과 일치, GUI 도우미.
코드를 고친 뒤에는 이 테스트로 기존 기능이 그대로 동작하는지 확인하세요. (C 엔진을 먼저 빌드해야 함)

## 7. 데이터 만들기·바꾸기

- 산 지도·숲·등산로는 모두 실제 자료로 만듭니다 (7-1).
- **연료 파라미터**는 `data/scenarios/fuel_models.csv`, **계절 프리셋**은 `data/scenarios/season_presets.ini`에 있습니다. 값마다 [근거]/[가정]을 표시했습니다.
- 자동 테스트(`python tools/run_tests.py`)는 북한산을 기준으로 엔진·대피·진화·낮밤·계절·휴대폰 엔진을 시험합니다.

줄 수 집계: `python tools/count_lines.py` → `docs/LINE_COUNT.md`

### 7-1. 실제 산 데이터 (지형 + 산림청 등산로·임상도)

`data/mountains/<산 id>/` 에 9 km × 9 km(300 × 300칸) 데이터가 있습니다. 지도는 **받은 등산로 자료가 있는 곳**에 맞췄습니다.
(오대산·팔공산은 산림청 자료가 이름이 같은 다른 지역 산이라 그 산으로 지도를 만들었고, 북한산은 등산로 자료 두 개가 가장 많이 들어가도록 지도 중심을 정상에서 남쪽으로 약 2 km 옮겼습니다.)
산 목록과 위치는 `data/mountains/mountains.json` (기상청 예보 받기 위치 목록도 여기서 읽음).

| 데이터 | 지금 상태 | 출처 |
|---|---|---|
| 지형 `elev.asc` | **실제 지형** (6개 산 모두 포함) | AWS Terrain Tiles (한국은 SRTM 30 m 기반). 정상 고도 오차 약 1% |
| 연료 `fuel.asc` | **6곳 모두 산림청 임상도 반영** (도엽 20~25장, 지도 100%) | 산림청 1:5,000 임상도 |
| 등산로 `trails.txt` | **6곳 모두 반영** (북한산 174.7 km, 설악산 69.5, 지리산 60.4, 한라산 40.1, 전북 팔공산 8.6, 충남 오대산 4.2) | 산림청 등산로. 한라산은 산림청 자료에 정상 탐방로가 없어 **OpenStreetMap** (© OpenStreetMap contributors) |

GUI 시나리오 칸 아래에 산마다 반영 상태가 표시됩니다.

**① 산림청 자료 받기** (용량이 커서 저장소에 넣지 않습니다. `data/raw/` 에 두면 git이 무시합니다)
- 등산로: 산림청 "산림공간정보서비스" 또는 공공데이터포털에서 **"등산로"** 검색 → 산별 SHP (선 레이어 + 지점(spot) 레이어)
- 임상도: **1:5,000 임상도는 도엽(지도 한 장, 약 2.3 km × 2.8 km) 단위**로 받습니다. 산마다 필요한 도엽 번호(20~25장)는 아래 명령으로 볼 수 있습니다.
  받은 도엽은 한 폴더에 모아 한꺼번에 넣으면 산마다 겹치는 것만 골라 씁니다. 일부만 받으면 받은 곳만 임상도, 나머지는 [임시] 규칙입니다.
- SHP는 `.shp .shx .dbf .prj` 네 파일이 같은 폴더에 있어야 합니다. 받은 그대로 산마다 폴더를 따로 두세요 (`data/raw/설악산/` 등).
- `PMNTN_<산>_<코드>.shp` = 등산로 선, `PMNTN_SPOT_<산>_<코드>.shp` = 지점(시종점·분기점·정상 등)
- **주의: 이름이 같은 산이 여러 곳 있습니다.** (예: 경남 통영 사량도의 "지리산", 전북 장수의 "팔공산") 산 코드 앞 5자리가 시·군·구 코드이니 확인하세요.
  변환 도구가 자료 위치와 정상까지 거리를 알려 줍니다.
- 큰 산(북한산·지리산 등)은 시·군·구별로 파일이 나뉘어 있어, `--lines`·`--spots` 에 여러 파일을 함께 넣습니다.

**② 변환** (저장소 폴더에서, `python -m pip install pyshp pyproj pillow` 먼저)

```bash
python gui/services/forest_import.py fields data/raw/북한산_등산로.shp
```

```bash
python gui/services/forest_import.py trails --id seoraksan --lines data/raw/설악산/PMNTN_설악산_대청봉_428302602.shp --spots data/raw/설악산/PMNTN_SPOT_설악산_대청봉_428302602.shp
```

```bash
python gui/services/forest_import.py sheets
```

```bash
python gui/services/forest_import.py forest --shp data/raw/임상도/*.shp
```

- `fields`: 필드 이름과 예시 값을 보여 줍니다. 이름·종류 필드를 자동으로 못 찾으면 `--name-field`, `--type-field`, `--field` 로 지정
- 좌표계는 `.prj` 를 읽어 자동 판단(산림청 자료는 보통 EPSG:5186/5179). `.prj` 가 없으면 `--crs 5186`
- 임종 코드 → 연료 코드 표는 `data/mountains/forest_fuel_map.csv` (죽림·무립목지·비산림 처리는 [가정]). 산마다 다르게 볼 코드는 `data/mountains/<산>/forest_fuel_map.csv` 로 덮어씀 (예: 한라산)
- 변환하면 `data/scenarios/mountain_<id>.ini` 가 자동으로 다시 만들어져 등산로가 들어갑니다.

**산림청 자료에 등산로가 없을 때 (예: 한라산)**: OpenStreetMap 등산로를 Overture Maps(AWS 공개 자료)에서 받습니다. `python -m pip install pyarrow` 먼저.

```bash
python gui/services/overture_trails.py --id hallasan
```

```bash
python gui/services/forest_import.py trails --id hallasan --lines data/raw/한라산/osm_trails.shp
```

- 오솔길·보행로·계단·임도만 쓰고, 이름에 "비법정"(출입 금지)이 들어간 길은 뺍니다.
- OSM 자료를 쓰면 "© OpenStreetMap contributors" 표시가 필요합니다 (ODbL 라이선스).

**③ 다른 산 추가**: `mountains.json` 에 id·이름·정상·위도/경도를 넣고 (인터넷 필요)

```bash
python gui/services/mountain_builder.py --id 새산id
```

## 8. 문서

| 문서 | 내용 |
|---|---|
| [`docs/PROJECT_SPECIFICATION.md`](docs/PROJECT_SPECIFICATION.md) | 명세서: 구조, 파일 역할, 구조체, 함수 목록, 데이터 형식, 개발 단계, 결정 사항, 구현하며 바뀐 점 |
| [`docs/model.md`](docs/model.md) | 계산 모델: 수식, 단순화한 부분, 근거/가정 구분, 실험 결과 |
| [`docs/presentation_notes.md`](docs/presentation_notes.md) | 발표 자료: 블록 다이어그램, main 순서도, 구조체·주요 함수 설명, 시연 순서, 차별점, 예상 질문 |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | 단계별 작업 기록 |
| [`docs/LINE_COUNT.md`](docs/LINE_COUNT.md) | 언어별·파일별 줄 수 |
| [`docs/forest_sheets.md`](docs/forest_sheets.md) | 산별로 받아야 할 1:5,000 임상도 도엽 번호 |
| `docs/images/` | GUI 화면 그림 |
| `docs/prompts/` | 단계별 요청(프롬프트) 기록 |

## 9. 참고 알고리즘 출처

| 알고리즘 | 사용 위치 | 출처 |
|---|---|---|
| Rothermel 확산 모델 (단순화) | `spread_rate.c` | Rothermel, R.C. (1972). USDA Forest Service Research Paper INT-115 |
| Simard 평형 수분 | `fuel_moisture.c` | Simard, A.J. (1968). The moisture content of forest fuels |
| Horn 경사 계산 | `map_io.c` `compute_slope_aspect` | Horn, B.K.P. (1981). Hill shading and the reflectance map. *Proc. IEEE* 69(1) |
| Bresenham 직선 | `trail_io.c` `add_line_cells` | Bresenham, J.E. (1965). *IBM Systems Journal* 4(1) |
| 너비 우선 탐색(BFS) | `trail_io.c` `check_exits_reachable` | 일반적인 그래프 알고리즘 (자료구조 교과서) |
| 다익스트라 (변형) + 이진 힙 | `evac_route.c`, `pqueue.c` | Dijkstra, E.W. (1959). *Numerische Mathematik* 1 |
| Tobler 보행 함수 | `hiker.c` | Tobler, W. (1993). NCGIA Technical Report 93-1 |
| 탐욕법 + 점화 트리 하위 가치 | `suppression.c` | 일반적인 탐욕 알고리즘·트리 누적 합 (자료구조 교과서) |
| 태양 위치 (일출·일몰) | `daylight.c` `solar_elevation_deg` | NOAA General Solar Position Calculations (Spencer 1971 근사식) |
| 공통 난수 (사건별 난수) | `rng.c` `rng_seed_for_event` | 시뮬레이션 비교 실험의 분산 감소 기법 (common random numbers) |
| 몬테카를로 + 가장 작은 k개 유지(삽입 정렬) | `montecarlo.c` | 일반적인 통계 기법·정렬 알고리즘 |
| xorshift32 난수 | `rng.c` | Marsaglia, G. (2003). Xorshift RNGs. *J. Stat. Software* 8(14) |
| Box-Muller 정규 난수 | `rng.c` | Box, G.E.P. & Muller, M.E. (1958). *Ann. Math. Stat.* 29(2) |
| 기상청 격자 변환 (람베르트 정각원추) | `gui/services/weather_api.py` | 기상청 단기예보 조회서비스 활용가이드 |

외부 코드를 통째로 복사하지 않았으며, 모든 알고리즘은 위 출처의 설명을 바탕으로 직접 구현했습니다.

> 이 프로그램은 교육용 시뮬레이션입니다. 확산 모델이 단순화되어 있고 여러 계수가 가정값이므로 실제 재난 대응 판단에 그대로 쓰면 안 됩니다.
