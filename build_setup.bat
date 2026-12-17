@echo off
setlocal

echo [1/5] Installing PySide6 and PyInstaller...
python -m pip install --upgrade -r requirements.txt pyinstaller
if errorlevel 1 goto :error

if not exist "icon.ico" (
    echo Generating branded icon.ico...
    python -m pip install Pillow
    if errorlevel 1 goto :error
    python generate_icon.py
    if errorlevel 1 goto :error
)

echo.
echo [2/5] Running automated self-tests (all 141 test groups)...
python -W error::SyntaxWarning -W error::DeprecationWarning launcher.py --self-test
if errorlevel 1 goto :error
set QT_QPA_PLATFORM=offscreen
python launcher.py --gui-smoke-test
set "SMOKE_RC=%ERRORLEVEL%"
set QT_QPA_PLATFORM=
if not "%SMOKE_RC%"=="0" goto :error

echo.
echo [3/5] Compiling slim, fast-startup launcher with PyInstaller (--optimize 2)...
python -m PyInstaller --noconsole --onedir --clean --noconfirm --optimize 2 --icon="icon.ico" --add-data "icon.ico;." --collect-submodules gamesbai --hidden-import PySide6.QtCore --hidden-import PySide6.QtGui --hidden-import PySide6.QtWidgets --hidden-import PySide6.QtSvg --hidden-import PySide6.QtNetwork --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtWebChannel --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQuickWidgets --exclude-module PySide6.QtQuick3D --exclude-module PySide6.QtQuickControls2 --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtMultimediaWidgets --exclude-module PySide6.Qt3DCore --exclude-module PySide6.Qt3DRender --exclude-module PySide6.Qt3DInput --exclude-module PySide6.Qt3DLogic --exclude-module PySide6.Qt3DExtras --exclude-module PySide6.Qt3DAnimation --exclude-module PySide6.QtCharts --exclude-module PySide6.QtDataVisualization --exclude-module PySide6.QtGraphs --exclude-module PySide6.QtPdf --exclude-module PySide6.QtPdfWidgets --exclude-module PySide6.QtPrintSupport --exclude-module PySide6.QtSql --exclude-module PySide6.QtTest --exclude-module PySide6.QtBluetooth --exclude-module PySide6.QtNfc --exclude-module PySide6.QtPositioning --exclude-module PySide6.QtLocation --exclude-module PySide6.QtSensors --exclude-module PySide6.QtSerialPort --exclude-module PySide6.QtRemoteObjects --exclude-module PySide6.QtScxml --exclude-module PySide6.QtStateMachine --exclude-module PySide6.QtTextToSpeech --exclude-module PySide6.QtWebSockets --exclude-module PySide6.QtXml --exclude-module PySide6.QtDesigner --exclude-module PySide6.QtHelp --exclude-module PySide6.QtUiTools --exclude-module PySide6.QtDBus --exclude-module PySide6.QtConcurrent --exclude-module PySide6.QtAxContainer --exclude-module PySide6.QtOpenGLWidgets --exclude-module PySide6.QtSpatialAudio --exclude-module PySide6.QtHttpServer --exclude-module PySide6.QtGrpc --exclude-module PySide6.QtProtobuf --exclude-module PIL --exclude-module tkinter --exclude-module _tkinter --exclude-module unittest --exclude-module pydoc --exclude-module doctest --exclude-module pdb --exclude-module bdb --exclude-module sqlite3 --exclude-module xmlrpc --exclude-module ftplib --exclude-module imaplib --exclude-module poplib --exclude-module smtplib --exclude-module turtle --exclude-module turtledemo --exclude-module lib2to3 --exclude-module setuptools --exclude-module pip --exclude-module ensurepip --exclude-module venv --exclude-module pytest --exclude-module numpy --exclude-module scipy --exclude-module matplotlib --exclude-module pandas --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module wx --name "GamesBaiLauncher" launcher.py
if errorlevel 1 goto :error

echo.
echo [4/5] Trimming unused Qt6 translations, software OpenGL, and extra plugins...
set "QTDIR=dist\GamesBaiLauncher\_internal\PySide6"
if exist "%QTDIR%\translations" rmdir /s /q "%QTDIR%\translations"
if exist "%QTDIR%\qml" rmdir /s /q "%QTDIR%\qml"
if exist "%QTDIR%\include" rmdir /s /q "%QTDIR%\include"
if exist "%QTDIR%\typesystems" rmdir /s /q "%QTDIR%\typesystems"
if exist "%QTDIR%\glue" rmdir /s /q "%QTDIR%\glue"
if exist "%QTDIR%\examples" rmdir /s /q "%QTDIR%\examples"
for %%F in (
    opengl32sw.dll d3dcompiler_47.dll
    Qt6Quick*.dll Qt6Qml*.dll Qt6Pdf*.dll Qt6Multimedia*.dll Qt6Web*.dll
    Qt6Designer*.dll Qt6Sql*.dll Qt63D*.dll Qt6Charts*.dll Qt6VirtualKeyboard*.dll
    Qt6ShaderTools*.dll Qt6TextToSpeech*.dll Qt6Positioning*.dll Qt6Sensors*.dll
    Qt6Bluetooth*.dll Qt6RemoteObjects*.dll Qt6WebSockets*.dll Qt6PrintSupport*.dll
    Qt6Xml*.dll Qt6DataVisualization*.dll Qt6Graphs*.dll Qt6Help*.dll Qt6OpenGLWidgets*.dll Qt6SpatialAudio*.dll Qt6HttpServer*.dll Qt6Grpc*.dll Qt6Protobuf*.dll Qt6Labs*.dll Qt6Test*.dll
) do (
    if exist "%QTDIR%\%%F" del /f /q "%QTDIR%\%%F" 2>nul
)
for %%P in (
    sqldrivers texttospeech multimedia position sensors sceneparsers renderers
    qmltooling generic platforminputcontexts designer geoservices canbus
    assetimporters geometryloaders networkinformation tls printsupport webview
) do (
    if exist "%QTDIR%\plugins\%%P" rmdir /s /q "%QTDIR%\plugins\%%P"
)
powershell -NoProfile -Command "$sz = (Get-ChildItem -Recurse 'dist\GamesBaiLauncher' | Measure-Object -Property Length -Sum).Sum / 1MB; Write-Host ('Optimized portable folder size: {0:N1} MB' -f $sz)"

echo.
echo [5/5] Packaging standalone Setup.exe with Inno Setup...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"

if "%ISCC%"=="" (
    echo Inno Setup 6 not found. Optimized portable build is ready in dist\GamesBaiLauncher\GamesBaiLauncher.exe
    pause
    exit /b 0
)

"%ISCC%" installer.iss
if errorlevel 1 goto :error

echo.
echo ========================================================
echo SUCCESS! Optimized v7.5.2 standalone installer created at:
echo   %CD%\Output\GamesBaiLauncher_Setup.exe
echo ========================================================
pause
exit /b 0

:error
echo.
echo Build failed. Check the error message above.
pause
exit /b 1
