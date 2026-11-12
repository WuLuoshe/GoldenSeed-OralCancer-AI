import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

from test_onboarding import START

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
# This smoke test uses a separately cloned fixture and stops only its own process tree.
profile = pathlib.Path(sys.argv[1]).resolve()
frontend = profile / 'GoldenSeed-OralCancer-AI' / 'frontend'
installed = len(sys.argv) > 2 and sys.argv[2] == '--installed'
if not (frontend / 'package-lock.json').is_file() or (frontend / 'node_modules').exists() != installed:
    raise SystemExit('Fixture dependency state does not match selected test mode')
try:
    urllib.request.urlopen('http://127.0.0.1:5173/', timeout=2)
    raise SystemExit('Port 5173 already occupied; refusing to test the wrong server')
except (OSError, urllib.error.URLError):
    pass
env = os.environ.copy()
env['USERPROFILE'] = str(profile)
with tempfile.TemporaryFile() as output:
    process = subprocess.Popen(['cmd', '/d', '/c', str(START)], stdin=subprocess.DEVNULL,
                               stdout=output, stderr=subprocess.STDOUT, env=env)
    try:
        end = time.monotonic() + 240
        while time.monotonic() < end:
            if process.poll() is not None:
                raise RuntimeError(f'Launcher exited early: {process.returncode}')
            try:
                response = urllib.request.urlopen('http://127.0.0.1:5173/', timeout=2)
                html = response.read().decode('utf-8')
                if response.status == 200 and '口腔智护' in html:
                    if not (frontend / 'node_modules' / '.bin' / 'vite.cmd').is_file():
                        raise RuntimeError('Missing installed Vite')
                    print('PASS: Vite is installed and the frontend served HTTP 200')
                    break
            except (OSError, urllib.error.URLError):
                pass
            time.sleep(1)
        else:
            raise TimeoutError('Server did not start in time')
    finally:
        subprocess.run(['taskkill', '/pid', str(process.pid), '/t', '/f'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        process.wait(timeout=20)
        output.seek(0)
        log = output.read().decode('utf-8', errors='replace')
        print(log[-3000:])
        if installed and '正在按项目锁定的版本安装依赖' in log:
            raise RuntimeError('Installed dependencies were unnecessarily reinstalled')
        if not installed and '正在按项目锁定的版本安装依赖' not in log:
            raise RuntimeError('Fresh install did not run')
