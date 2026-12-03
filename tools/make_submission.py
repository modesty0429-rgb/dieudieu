"""
과제 제출용 zip 만들기:  python tools/make_submission.py   (Windows 에서는 make_submission.bat)

    dist/C언어 프로그램 소스코드 16팀-20261904_20261919.zip
      산불 대피 안내 시스템/
        처음 읽어 주세요.txt      실행·컴파일 방법 (tools/app/처음 읽어 주세요.txt)
        실행파일/                  make_app.bat 으로 만든 앱 (dist/WildfireResponse, Python 없이 실행)
        c_core/ (bin/wildfire.exe 포함), gui/, mobile/, data/, config/, tools/(빌드 도구만), output/
        실행.bat, make_app.bat, README.md, docs/images/

넣지 않는 것 (개발용·개인 자료)
  - 개발 기록·설계 문서(docs/*.md, docs/prompts), CLAUDE.md, git·GitHub Pages 설정
  - 자동 테스트·줄 수 세기·시험 도구 (tools/run_tests.py 등), 이 스크립트
  - 실행 결과(output), 캐시(__pycache__), 가상환경, 원본 자료(data/raw), 내려받은 기상 자료(kma_*.csv)
  - API 키 (config/api_keys.ini) — 양식(api_keys.example.ini)만 넣음

README 의 개발 문서 링크는 zip 안에 없으므로 GitHub 저장소 주소로 바꿔 넣는다.
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP = "산불 대피 안내 시스템"                                   # zip 안의 최상위 폴더 이름
ZIP_NAME = "C언어 프로그램 소스코드 16팀-20261904_20261919.zip"   # 제출 파일 이름
REPO_URL = "https://github.com/modesty0429-rgb/dieudieu/blob/main/"
APP_DIR = ROOT / "dist" / "WildfireResponse"
ENGINE_EXE = ROOT / "c_core" / "bin" / "wildfire.exe"
GUIDE = ROOT / "tools" / "app" / "처음 읽어 주세요.txt"

# 넣을 것: 폴더는 통째로(아래 제외 규칙 적용), 파일은 하나씩
INCLUDE_DIRS = ["c_core/src", "c_core/include", "gui", "mobile", "data/mountains", "data/scenarios",
                "data/weather", "tools/app"]
INCLUDE_FILES = ["c_core/build.bat", "c_core/build.sh", "config/api_keys.example.ini", "실행.bat", "make_app.bat",
                 "README.md", "tools/build_wasm.sh", "tools/build_mobile.py"]

# 어디서든 빼는 것
EXCLUDE_PARTS = {"__pycache__", ".vs", "_cache", "raw"}
EXCLUDE_NAMES = {"package.json",                       # 휴대폰 앱 자동 테스트(node)용
                 "gui_custom.ini", "gui_trails.txt", "gui_hikers.txt", "api_keys.ini", "error.log",
                 "Thumbs.db", ".DS_Store", ".gitkeep", "처음 읽어 주세요.txt"}
EXCLUDE_PATTERNS = [re.compile(r"^_test_.*"), re.compile(r"^kma_.*\.csv$"), re.compile(r".*\.pyc$")]

# 실행파일(묶은 앱)에서 빼는 것: 결과·개인 설정
APP_EXCLUDE_DIRS = {"output"}

# 교수님 PC 에서 실행·컴파일에 꼭 필요한 것 (zip 을 다 만든 뒤 확인)
REQUIRED = ["처음 읽어 주세요.txt", "README.md", "실행.bat", "make_app.bat",
            "c_core/build.bat", "c_core/src/main.c", "c_core/include/wf_types.h",
            "gui/main.py", "gui/requirements.txt", "tools/app/requirements_app.txt", "tools/app/wildfire_app.spec",
            "data/scenarios/fuel_models.csv", "data/scenarios/season_presets.ini", "data/mountains/mountains.json",
            "data/weather/sample_spring_dry.csv", "config/api_keys.example.ini",
            "mobile/index.html", "mobile/engine/wildfire.wasm"]
REQUIRED_WITH_APP = ["실행파일/WildfireResponse.exe", "실행파일/c_core/bin/wildfire.exe",
                     "실행파일/data/scenarios/mountain_bukhansan.ini", "c_core/bin/wildfire.exe"]


def excluded(rel: Path) -> bool:
    if any(part in EXCLUDE_PARTS for part in rel.parts):
        return True
    if rel.name in EXCLUDE_NAMES:
        return True
    return any(p.match(rel.name) for p in EXCLUDE_PATTERNS)


def source_files() -> list[Path]:
    files: set[Path] = set()
    for folder in INCLUDE_DIRS:
        for path in (ROOT / folder).rglob("*"):
            rel = path.relative_to(ROOT)
            if path.is_file() and not excluded(rel):
                files.add(rel)
    for name in INCLUDE_FILES:
        if (ROOT / name).is_file():
            files.add(Path(name))
    # 화면 그림은 README 에 쓰인 것만
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for image in set(re.findall(r"docs/images/[\w.-]+", readme)):
        if (ROOT / image).is_file():
            files.add(Path(image))
    return sorted(files)


def app_files() -> list[Path]:
    out = []
    for path in APP_DIR.rglob("*"):
        rel = path.relative_to(APP_DIR)
        if not path.is_file() or (rel.parts and rel.parts[0] in APP_EXCLUDE_DIRS):
            continue
        if rel.name in {"api_keys.ini", "gui_custom.ini", "gui_trails.txt", "gui_hikers.txt", "error.log"}:
            continue
        if any(p.match(rel.name) for p in EXCLUDE_PATTERNS[:2]):
            continue
        out.append(rel)
    return sorted(out)


def readme_for_zip(text: str, present: set[str]) -> str:
    """README 의 상대 링크 중 zip 에 없는 파일은 GitHub 주소로 바꾼다"""
    def fix(match: re.Match) -> str:
        label, target = match.group(1), match.group(2)
        if re.match(r"^[a-z]+://|^#", target):
            return match.group(0)
        path = target.split("#")[0].rstrip("/")
        if path in present or any(p.startswith(path + "/") for p in present):
            return match.group(0)
        return f"[{label}]({REPO_URL}{target})"
    return re.sub(r"\[([^\]]*)\]\(([^)\s]+)\)", fix, text)


def newest_source_time() -> float:
    paths = list((ROOT / "gui").rglob("*.py")) + list((ROOT / "c_core" / "src").glob("*.c")) + \
        list((ROOT / "c_core" / "include").glob("*.h"))
    return max(p.stat().st_mtime for p in paths)


def main() -> int:
    parser = argparse.ArgumentParser(description="과제 제출용 zip 만들기")
    parser.add_argument("--no-app", action="store_true", help="실행파일(묶은 앱) 없이 (Windows 가 아닌 곳에서 만들 때)")
    parser.add_argument("--engine", type=Path, help="c_core/bin/wildfire.exe 대신 넣을 엔진 실행 파일")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / ZIP_NAME)
    args = parser.parse_args()

    problems: list[str] = []
    if not args.no_app:
        if not (APP_DIR / "WildfireResponse.exe").exists():
            print("[오류] dist\\WildfireResponse\\WildfireResponse.exe 가 없습니다. make_app.bat 을 먼저 실행하세요.")
            return 1
        if not ENGINE_EXE.exists():
            print("[오류] c_core\\bin\\wildfire.exe 가 없습니다. make_app.bat 또는 c_core\\build.bat 을 먼저 실행하세요.")
            return 1
        if (APP_DIR / "WildfireResponse.exe").stat().st_mtime < newest_source_time():
            problems.append("실행파일이 소스보다 오래됐습니다. 최신 코드로 make_app.bat 을 다시 실행한 뒤 이 작업을 하세요.")

    sources = source_files()
    engine = args.engine or (ENGINE_EXE if ENGINE_EXE.exists() else None)
    if engine is not None:
        sources.append(Path("c_core/bin/wildfire.exe"))
    entries: list[tuple[str, Path | bytes]] = []
    present = {p.as_posix() for p in sources}
    for rel in sources:
        if rel.as_posix() == "c_core/bin/wildfire.exe":
            entries.append((rel.as_posix(), engine))
        elif rel.as_posix() == "README.md":
            text = readme_for_zip((ROOT / rel).read_text(encoding="utf-8"), present)
            entries.append((rel.as_posix(), text.encode("utf-8")))
        else:
            entries.append((rel.as_posix(), ROOT / rel))
    # 안내문: 묶은 앱이 있으면 [APP] 부분, 없으면 [NOAPP] 부분만. 메모장에서 한글이 깨지지 않게 BOM 을 붙인 UTF-8
    guide = GUIDE.read_text(encoding="utf-8")
    keep, drop = ("NOAPP", "APP") if args.no_app else ("APP", "NOAPP")
    guide = re.sub(rf"\[{drop}\].*?\[/{drop}\]", "", guide, flags=re.S)
    guide = guide.replace(f"[{keep}]", "").replace(f"[/{keep}]", "")
    entries.append(("처음 읽어 주세요.txt", "\ufeff".encode("utf-8") + guide.replace("\n", "\r\n").encode("utf-8")))
    if not args.no_app:
        entries += [(f"실행파일/{rel.as_posix()}", APP_DIR / rel) for rel in app_files()]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.out.exists():
        args.out.unlink()
    with zipfile.ZipFile(args.out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for folder in ("output", "data/trails"):                    # 프로그램이 쓰는 빈 폴더
            zf.writestr(f"{TOP}/{folder}/", b"")
        if not args.no_app:
            zf.writestr(f"{TOP}/실행파일/output/", b"")
        for name, source in entries:
            arcname = f"{TOP}/{name}"
            if isinstance(source, bytes):
                info = zipfile.ZipInfo(arcname, date_time=datetime.now().timetuple()[:6])
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, source)
            else:
                zf.write(source, arcname)

    # 확인: 꼭 필요한 파일, 들어가면 안 되는 파일, 경로 길이
    with zipfile.ZipFile(args.out) as zf:
        names = set(zf.namelist())
        listing = zf.infolist()
    need = REQUIRED + (["c_core/bin/wildfire.exe"] if args.no_app else REQUIRED_WITH_APP)
    missing = [n for n in need if f"{TOP}/{n}" not in names]
    secrets = [n for n in names if n.endswith("api_keys.ini")]
    longest = max(len(n) for n in names)
    size_mb = args.out.stat().st_size / 1024 / 1024
    raw_mb = sum(i.file_size for i in listing) / 1024 / 1024

    print(f"[완성] {args.out}")
    print(f"       파일 {len(listing)}개, 압축 {size_mb:.1f} MB (풀면 {raw_mb:.1f} MB)")
    print(f"       가장 긴 경로 {longest}자 (Windows 경로 한도 260자)")
    if longest + 45 > 250:
        problems.append(f"가장 긴 경로가 {longest}자라, 깊은 폴더에 풀면 Windows 경로 한도에 걸릴 수 있습니다.")
    if missing:
        problems.append("빠진 파일: " + ", ".join(missing))
    if secrets:
        problems.append("API 키 파일이 들어 있습니다: " + ", ".join(secrets))
    for text in problems:
        print(f"[확인 필요] {text}")
    return 1 if missing or secrets else 0


if __name__ == "__main__":
    sys.exit(main())
