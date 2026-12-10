@echo off
setlocal
echo ========================================================
echo   GamesBai Launcher v6.9.0 - GitHub Release Publisher
echo ========================================================
echo.
set /p REPO_URL="Paste your empty GitHub repo URL (e.g. https://github.com/YOURNAME/GamesBai-Launcher.git): "
if "%REPO_URL%"=="" (
    echo No repository URL entered. Exiting.
    pause
    exit /b 1
)

if not exist ".git" (
    git init
    git branch -M main
)

git add .
git commit -m "Release GamesBai Launcher v6.9.0"
git remote remove origin 2>nul
git remote add origin "%REPO_URL%"
git push -u origin main
if errorlevel 1 goto :error

git tag -f v6.9.0
git push -f origin v6.9.0
if errorlevel 1 goto :error

echo.
echo ========================================================
echo PUSHED! GitHub Actions is now automatically testing,
echo compiling GamesBaiLauncher_Setup.exe, and publishing your
echo v6.9.0 GitHub Release! Check the "Actions" tab on GitHub.
echo ========================================================
pause
exit /b 0

:error
echo.
echo Git push failed. Make sure Git is installed and you are signed in (e.g. via gh auth login or Git Credential Manager).
pause
exit /b 1
