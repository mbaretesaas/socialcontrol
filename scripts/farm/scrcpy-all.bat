@echo off
set "SCRCPY=%~dp0..\..\vendor\scrcpy\scrcpy.exe"
if not exist "%SCRCPY%" set "SCRCPY=scrcpy.exe"
set "W=220"

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=0   --window-y=0   -s 0J52719I3510012B
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=260 --window-y=0   -s 0J52719I35100309
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=520 --window-y=0   -s 0J52719I3510037C
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=780 --window-y=0   -s 0J52719I351003F1
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=0   --window-y=570 -s 0J52719I35100405
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=260 --window-y=570 -s 0J52719I3510062B
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=520 --window-y=570 -s 0J52719I351008D5
ping -n 3 127.0.0.1 >nul

start "" "%SCRCPY%" --stay-awake --window-width=%W% --window-x=780 --window-y=570 -s 0J52719I35100CA0

echo 8 ventanas de scrcpy abiertas en cuadricula 4x2.
pause
