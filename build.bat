@echo off
setlocal

set "GAME=%~1"
if "%GAME%"=="" set "GAME=C:\Program Files (x86)\Steam\steamapps\common\Project Gorgon"

set "PROJECT=%~dp0PGSpeedOverlay.csproj"
set "OUT=%~dp0bin\Release\net6.0\PGSpeedOverlay.dll"
set "DEST=%GAME%\BepInEx\plugins\PGSpeedOverlay"
set "CONFIGDEST=%GAME%\BepInEx\config\com.pgmods.speedoverlay.cfg"
set "CONFIGSRC=%~dp0com.pgmods.speedoverlay.cfg"

echo ============================================================
echo PG Speed Overlay 0.3.0 - build
echo ============================================================
echo Game: "%GAME%"
echo.

for %%F in (
  "%GAME%\BepInEx\core\BepInEx.Core.dll"
  "%GAME%\BepInEx\core\BepInEx.Unity.IL2CPP.dll"
  "%GAME%\BepInEx\core\Il2CppInterop.Runtime.dll"
  "%GAME%\BepInEx\interop\Il2Cppmscorlib.dll"
  "%GAME%\BepInEx\interop\UnityEngine.CoreModule.dll"
  "%GAME%\BepInEx\interop\UnityEngine.InputLegacyModule.dll"
  "%GAME%\BepInEx\interop\UnityEngine.IMGUIModule.dll"
  "%GAME%\BepInEx\interop\UnityEngine.TextRenderingModule.dll"
) do (
  if not exist "%%~F" (
    echo [MISS] %%~F
    set "MISSING=1"
  ) else (
    echo [ OK ] %%~nxF
  )
)

if defined MISSING (
  echo.
  echo [ERROR] Required BepInEx/interop assemblies are missing.
  exit /b 1
)

echo.
echo Building...
dotnet build "%PROJECT%" -c Release -p:GameDir="%GAME%"
if errorlevel 1 exit /b 1

if not exist "%DEST%" mkdir "%DEST%"
copy /Y "%OUT%" "%DEST%\PGSpeedOverlay.dll" >nul

echo.
echo [ OK ] Installed DLL:
echo "%DEST%\PGSpeedOverlay.dll"

if not exist "%CONFIGDEST%" (
  copy /Y "%CONFIGSRC%" "%CONFIGDEST%" >nul
  echo [ OK ] Installed default config:
  echo "%CONFIGDEST%"
) else (
  echo [SKIP] Existing config preserved:
  echo "%CONFIGDEST%"
)

echo.
echo Controls:
echo   HOME  = show/hide overlay
echo   ALT+M = reload com.pgmods.speedoverlay.cfg without restarting the game
echo.
echo Drag the overlay with the left mouse button.
endlocal
