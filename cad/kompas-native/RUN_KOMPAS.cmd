@echo off
chcp 65001 >nul
pushd "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    python build_kompas_parts.py
) else (
    py -3 build_kompas_parts.py
)
if errorlevel 1 (
    echo.
    echo Создание деталей НЕ завершено. Проверьте build-report.json в папке output.
    echo Для запуска нужны Python 3, pywin32 и установленный КОМПАС-3D на Windows.
    echo Если pywin32 отсутствует, его можно установить командой: py -3 -m pip install pywin32
)
popd
pause
