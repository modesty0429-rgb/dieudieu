@echo off
chcp 65001 >nul
rem ============================================================
rem  wildfire.exe 빌드 스크립트 (Windows + Visual Studio 의 C++ 컴파일러 MSVC)
rem  사용법: 이 파일이 있는 c_core 폴더에서  build.bat  실행 (일반 명령 창도 됨: Visual Studio 를 스스로 찾음)
rem ============================================================
setlocal
cd /d "%~dp0"

where cl >nul 2>nul
if errorlevel 1 call :find_visual_studio
where cl >nul 2>nul
if errorlevel 1 (
    echo [오류] cl.exe 를 찾을 수 없습니다. Visual Studio 의 "C++를 사용한 데스크톱 개발"이 설치돼 있는지 확인하세요.
    echo        찾아본 곳: vswhere, "%ProgramFiles%\Microsoft Visual Studio", "%ProgramFiles(x86)%\Microsoft Visual Studio"
    echo        vcvars64.bat 위치를 알면:  set WF_VCVARS=그 파일 경로  를 입력한 뒤 같은 창에서 다시 실행하세요.
    echo        또는 시작 메뉴에서 "Developer Command Prompt for VS" 를 열고 다시 실행하세요.
    exit /b 1
)

if not exist bin mkdir bin

rem  /std:c11   C11 표준          /W4    경고 수준 4 (가장 엄격한 일반 수준)
rem  /utf-8     소스·출력 모두 UTF-8 (한글 주석·메시지)
rem  /D_CRT_SECURE_NO_WARNINGS   fopen 등 보안 경고 끄기
cl /nologo /std:c11 /W4 /utf-8 /O2 /D_CRT_SECURE_NO_WARNINGS /I include src\*.c /Fobin\ /Febin\wildfire.exe
if errorlevel 1 (
    echo.
    echo [빌드 실패] 위의 오류 메시지를 확인하세요.
    exit /b 1
)

if not exist bin\wildfire.exe (
    echo.
    echo [경고] 컴파일은 끝났지만 bin\wildfire.exe 가 없습니다. 백신 프로그램이 격리했는지 확인하세요.
    exit /b 1
)

echo.
echo [빌드 성공] %CD%\bin\wildfire.exe
echo GUI 는 이 폴더의 exe 를 사용합니다. GUI 를 실행하는 저장소 폴더와 같은 곳인지 확인하세요.
echo 실행 예: bin\wildfire.exe ..\data\scenarios\mountain_bukhansan.ini --mode printmap
endlocal
exit /b 0

rem ------------------------------------------------------------
rem  일반 명령 창에서 실행했을 때: Visual Studio 를 찾아 컴파일러 환경(vcvars64)을 불러온다
rem    1) WF_VCVARS 환경 변수로 직접 지정한 vcvars64.bat
rem    2) vswhere (Visual Studio 설치 목록, 미리 보기 버전 포함)
rem    3) 흔한 설치 폴더를 직접 찾기: Program Files 아래 Microsoft Visual Studio\<버전>\<종류>
rem       (vswhere 가 설치를 못 찾는 PC, VS 2022·2026·Build Tools)
rem ------------------------------------------------------------
:find_visual_studio
set "VCVARS="
if defined WF_VCVARS if exist "%WF_VCVARS%" set "VCVARS=%WF_VCVARS%"
if defined VCVARS goto :load_vcvars
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
set "VSDIR="
rem  vswhere 경로의 "(x86)" 괄호가 for 명령을 깨지 않도록, 그 폴더로 들어가 따옴표 없이 실행한다
if not exist "%VSWHERE%" goto :scan_folders
pushd "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer"
for /f "usebackq delims=" %%i in (`vswhere.exe -latest -prerelease -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VSDIR=%%i"
popd
if defined VSDIR if exist "%VSDIR%\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%VSDIR%\VC\Auxiliary\Build\vcvars64.bat"
if defined VCVARS goto :load_vcvars
:scan_folders
for %%r in ("%ProgramFiles%" "%ProgramFiles(x86)%") do for /d %%v in ("%%~r\Microsoft Visual Studio\*") do for /d %%e in ("%%~v\*") do if exist "%%~e\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%%~e\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS exit /b 0
:load_vcvars
echo Visual Studio 컴파일러 환경: %VCVARS%
rem  vcvars64 가 작업 폴더를 바꾸지 않도록 지금 폴더(c_core)를 알려 주고, 끝나면 다시 돌아온다
set "VSCMD_START_DIR=%CD%"
call "%VCVARS%" >nul
cd /d "%~dp0"
exit /b 0
