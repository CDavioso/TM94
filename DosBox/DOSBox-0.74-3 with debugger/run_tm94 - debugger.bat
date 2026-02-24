@echo off
cls
echo Launching Tactical Manager 94 using DOSBox 0.74-3...
echo.

dosbox-74-3-debug.exe -c "mount C ..\..\TacManag" -c "C:" -c "TACTMAN.EXE" -c "exit"