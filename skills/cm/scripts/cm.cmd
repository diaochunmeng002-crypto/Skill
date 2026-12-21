@echo off
setlocal EnableExtensions

set "CM_SCRIPT=%~dp0list-skills.py"
if not defined CM_CATALOG_ROOT if exist "%~dp0..\..\..\AGENTS.md" if exist "%~dp0..\..\..\skills\cm\SKILL.md" set "CM_CATALOG_ROOT=%~dp0..\..\..\skills"

set "CM_PYTHON_EXE="
if defined CM_PYTHON if exist "%CM_PYTHON%" set "CM_PYTHON_EXE=%CM_PYTHON%"
if not defined CM_PYTHON_EXE for /f "delims=" %%P in ('where python 2^>nul') do if not defined CM_PYTHON_EXE set "CM_PYTHON_EXE=%%P"
if not defined CM_PYTHON_EXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "CM_PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined CM_PYTHON_EXE for /d %%D in ("%ProgramFiles%\WindowsApps\OpenAI.CodexPrimaryRuntime.*") do if exist "%%~fD\dependencies\python\python.exe" set "CM_PYTHON_EXE=%%~fD\dependencies\python\python.exe"

if not defined CM_PYTHON_EXE (
  echo cm: Python 3 was not found. Set CM_PYTHON to python.exe. 1>&2
  exit /b 1
)

"%CM_PYTHON_EXE%" "%CM_SCRIPT%" %*
exit /b %ERRORLEVEL%
