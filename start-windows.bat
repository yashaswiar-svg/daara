@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" launch.py
  goto done
)
for %%V in (3.12 3.13 3.11) do (
  py -%%V -V >nul 2>&1
  if not errorlevel 1 (
    py -%%V launch.py
    goto done
  )
)
python launch.py
:done
if errorlevel 1 (
  echo Install 64-bit Python 3.12 and check README.md if setup failed.
  pause
)
