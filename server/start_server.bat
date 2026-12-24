@echo off
cd /d "%~dp0"
echo IF DAY LAN server - TCP 8765 / UDP 8766
echo Press Ctrl+C to stop.
python ifday_server.py --host 0.0.0.0 --port 8765
pause
