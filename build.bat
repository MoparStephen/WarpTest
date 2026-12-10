@echo off
rem Build WarpTest (warptest.cof, cd_app.cof, NUON.CD)
cd /d "%~dp0"
gmake clean
gmake
