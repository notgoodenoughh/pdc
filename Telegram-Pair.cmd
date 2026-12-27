@echo off
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 pdc "python -B pdc/bot/bot.py pair"
pause
