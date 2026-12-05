@echo off
echo Start Chrome with remote debugging so MakerWorld login can be reused.
echo Close other Chrome windows first if this fails.
start "" "%ProgramFiles%\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\Google\Chrome\User Data"
echo CDP: http://127.0.0.1:9222
