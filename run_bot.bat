@echo off
cd /d "%~dp0"
echo START > run_log.txt
set PY=
for %%P in ("%USERPROFILE%\anaconda3\python.exe" "%LOCALAPPDATA%\anaconda3\python.exe" "C:\ProgramData\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "C:\ProgramData\miniconda3\python.exe") do if not defined PY if exist %%P set PY=%%~P
if not defined PY set PY=python
echo Using %PY% >> run_log.txt
"%PY%" --version >> run_log.txt 2>&1
"%PY%" -m pip --version >nul 2>nul || "%PY%" -m ensurepip --upgrade >> run_log.txt 2>&1
"%PY%" -m pip install -r requirements.txt >> run_log.txt 2>&1
"%PY%" -m playwright install chromium >> run_log.txt 2>&1
echo ===== RUN ===== >> run_log.txt
"%PY%" main.py run --only greenhouse lever ashby remotive arbeitnow >> run_log.txt 2>&1
echo ===== DONE ===== >> run_log.txt
