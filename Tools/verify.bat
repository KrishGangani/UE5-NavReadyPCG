@echo off
rem P08 NavReadyPCG - quick verification in one queue job: build both targets and run every NavReadyPCG automation test.
rem No packaging and no benchmark run (s5_checks.bat does those): this only answers "does it build clean, do the tests pass".
rem Run it through the machine-wide queue, never directly.
setlocal
set "HERE=%~dp0"

call :step verify-build-editor "%HERE%build.bat" NavReadyPCGEditor Development
if %ERRORLEVEL% neq 0 exit /b %ERRORLEVEL%
call :step verify-build-game "%HERE%build.bat" NavReadyPCG Development
if %ERRORLEVEL% neq 0 exit /b %ERRORLEVEL%
call :step verify-unit-tests "%HERE%run_tests.bat" NavReadyPCG
if %ERRORLEVEL% neq 0 exit /b %ERRORLEVEL%
echo [verify] all checks passed
exit /b 0

rem :step <name> <command and any number of arguments>, collected with shift (%2 ... %9 reach only eight).
:step
set "STEPNAME=%~1"
set "STEPCMD="
:collect
shift
if "%~1"=="" goto run
set STEPCMD=%STEPCMD% %1
goto collect
:run
echo [verify] %STEPNAME% start %DATE% %TIME%
echo [verify] %STEPNAME% command:%STEPCMD%
call %STEPCMD%
set "RC=%ERRORLEVEL%"
echo [verify] %STEPNAME% end %DATE% %TIME% exit=%RC%
exit /b %RC%
