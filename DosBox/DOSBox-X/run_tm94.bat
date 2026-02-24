@echo off
cls
echo Launching Tactical Manager 94 using DOSBox-X...
echo.

dosbox-x.exe -c "mount C ..\..\TacManag" -c "C:" -c "TACTMAN.EXE" -c "exit"