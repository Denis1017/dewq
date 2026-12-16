@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHON_ARGS="
cd /d "%~dp0"
if defined HELPDESK_PYTHON (
  call :probe "%HELPDESK_PYTHON%"
  if errorlevel 1 goto invalid_explicit
  set "PYTHON_EXE=%HELPDESK_PYTHON%"
  goto launch
)
if exist ".venv\Scripts\python.exe" (
  call :probe ".venv\Scripts\python.exe"
  if errorlevel 1 goto invalid_environment
  set "PYTHON_EXE=.venv\Scripts\python.exe"
  goto launch
)
call :probe py -3.14
if not errorlevel 1 (
  set "PYTHON_EXE=py"
  set "PYTHON_ARGS=-3.14"
  goto launch
)
call :probe python3.14
if not errorlevel 1 (
  set "PYTHON_EXE=python3.14"
  goto launch
)
call :probe python
if not errorlevel 1 (
  set "PYTHON_EXE=python"
  goto launch
)
echo CPython 3.14 was not found. A Windows app alias is not a Python installation. 1>&2
echo Install CPython 3.14 from https://www.python.org/downloads/ and reopen the terminal. 1>&2
echo Or set HELPDESK_PYTHON to the full path of its python.exe and run this script again. 1>&2
exit /b 2

:invalid_explicit
echo HELPDESK_PYTHON does not point to a working CPython 3.14 interpreter. 1>&2
echo Set it to the full path of a CPython 3.14 python.exe. 1>&2
exit /b 2

:invalid_environment
echo The local .venv cannot run CPython 3.14. Recreate it with CPython 3.14. 1>&2
exit /b 2

:launch
call "%PYTHON_EXE%" %PYTHON_ARGS% lab.py %*
exit /b %errorlevel%

:probe
set "PYTHON_OK="
for /f "delims=" %%V in ('call "%~1" %~2 -c "import sys; print('HELPDESK_CPYTHON_314') if sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 14) else None" 2^>nul') do (
  if "%%V"=="HELPDESK_CPYTHON_314" set "PYTHON_OK=1"
)
if defined PYTHON_OK exit /b 0
exit /b 1
