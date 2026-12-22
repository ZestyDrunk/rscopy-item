@echo off
rem RSCopy item data site builder (simple GUI)
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%~dp0build_item_site.py"
) else (
  start "" python "%~dp0build_item_site.py"
)
