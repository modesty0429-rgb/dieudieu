@echo off
chcp 65001 >nul
rem ============================================================
rem  make_submission.bat — 과제 제출용 zip 만들기
rem    make_app.bat 으로 앱(dist\WildfireResponse)을 먼저 만든 뒤 실행한다.
rem    결과: dist\C언어 프로그램 소스코드 16팀-20261904_20261919.zip  (zip 안 폴더: 산불 대피 안내 시스템, 개발용 파일·API 키는 빼고, 실행파일·소스·자료를 넣음)
rem ============================================================
setlocal
cd /d "%~dp0"
set "PY="
if exist .venv_app\Scripts\python.exe set "PY=.venv_app\Scripts\python.exe"
if not defined PY (
    where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [오류] Python 을 찾을 수 없습니다. make_app.bat 을 먼저 실행하세요.
    pause
    exit /b 1
)
%PY% tools\make_submission.py
pause
endlocal
