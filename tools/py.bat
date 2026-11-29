@echo off
rem Runs python from the ONE shared project environment, creating it on first use.
rem   - installs uv (the Python package manager) if this PC doesn't have it
rem   - uv then installs Python 3.12 + every package from uv.lock (only what's missing, so later runs are instant)
rem   - the ~3 GB CUDA torch (training only) is skipped on PCs without an NVIDIA GPU
rem Override the GPU guess with: set DF_GPU=on  or  set DF_GPU=off
setlocal
set "DF_ROOT=%~dp0.."
where uv >nul 2>nul || call :install_uv || exit /b 1

set "DF_GROUPS="
if /i "%DF_GPU%"=="off" set "DF_GROUPS=--no-group train"
if not defined DF_GPU (
  where nvidia-smi >nul 2>nul || set "DF_GROUPS=--no-group train"
)
if not exist "%DF_ROOT%\.venv\Scripts\python.exe" (
  echo First run: setting up Python and packages. This takes a few minutes once, then never again.
)
uv run --frozen %DF_GROUPS% --project "%DF_ROOT%" python -B %*
exit /b %ERRORLEVEL%

:install_uv
echo uv is not installed. Installing it from astral.sh (official installer) ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul && exit /b 0
echo Could not install uv. Install it by hand from https://docs.astral.sh/uv/ and run this again.
exit /b 1
