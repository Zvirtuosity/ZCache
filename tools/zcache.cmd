@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
if "%~1"=="probe" (
    shift
    goto :run_probe
)

where python >nul 2>nul && (python "%SCRIPT_DIR%zcache_cli.py" %* & exit /b %ERRORLEVEL%)
where py >nul 2>nul && (py "%SCRIPT_DIR%zcache_cli.py" %* & exit /b %ERRORLEVEL%)
where uv >nul 2>nul && (uv run python "%SCRIPT_DIR%zcache_cli.py" %* & exit /b %ERRORLEVEL%)
echo ERROR: Python 3 runtime not found. Install Python 3.8+ or uv. 1>&2
exit /b 1

:run_probe
where python >nul 2>nul && (python "%SCRIPT_DIR%zcache_probe.py" %1 %2 %3 %4 & exit /b %ERRORLEVEL%)
where py >nul 2>nul && (py "%SCRIPT_DIR%zcache_probe.py" %1 %2 %3 %4 & exit /b %ERRORLEVEL%)
where uv >nul 2>nul && (uv run python "%SCRIPT_DIR%zcache_probe.py" %1 %2 %3 %4 & exit /b %ERRORLEVEL%)
echo ERROR: Python 3 runtime not found. Install Python 3.8+ or uv. 1>&2
exit /b 1
