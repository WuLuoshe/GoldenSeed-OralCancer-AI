"""Exercise an actual local-remote fast-forward followed by a real npm install/start."""
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

from test_onboarding import DOWNLOAD, START, run
from test_round2 import BRANCH, git

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
try:
    urllib.request.urlopen('http://127.0.0.1:5173/', timeout=2)
    raise SystemExit('Port 5173 is already in use')
except (OSError, urllib.error.URLError):
    pass


def launch(profile, answer, expected_install):
    env = os.environ.copy()
    env['USERPROFILE'] = str(profile)
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(['cmd', '/d', '/c', str(START)], stdin=subprocess.PIPE,
                             stdout=log, stderr=subprocess.STDOUT, env=env)
        try:
            p.stdin.write(answer.encode())
            p.stdin.flush()
            end = time.monotonic() + 240
            while time.monotonic() < end:
                if p.poll() is not None:
                    raise RuntimeError(f'Launcher stopped early: {p.returncode}')
                try:
                    with urllib.request.urlopen('http://127.0.0.1:5173/', timeout=2) as response:
                        if response.status == 200 and '口腔智护' in response.read().decode('utf-8'):
                            break
                except (OSError, urllib.error.URLError):
                    pass
                time.sleep(1)
            else:
                raise TimeoutError('Vite did not start')
        finally:
            subprocess.run(['taskkill', '/pid', str(p.pid), '/t', '/f'],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p.wait(timeout=20)
            log.seek(0)
            text = log.read().decode('utf-8', errors='replace')
        if ('正在按项目锁定的版本安装依赖' in text) != expected_install:
            raise AssertionError('Unexpected dependency installation behavior: ' + text[-1200:])
        print('PASS: HTTP 200; installation:', expected_install, flush=True)


with tempfile.TemporaryDirectory(prefix='oral update start ') as temporary:
    root = pathlib.Path(temporary)
    remote, author, profile = root / 'remote.git', root / 'author', root / 'profile'
    env = os.environ.copy()
    env['GIT_TERMINAL_PROMPT'] = '0'
    subprocess.run(['git', 'clone', '--bare', '--branch', BRANCH,
                    'https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI.git', str(remote)],
                   env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    git('clone', '--branch', BRANCH, remote, author)
    git('config', 'user.name', 'Test', cwd=author)
    git('config', 'user.email', 'test@example.invalid', cwd=author)
    profile.mkdir()
    script = root / 'download.bat'
    script.write_bytes(DOWNLOAD.read_bytes().replace(
        b'https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI.git', remote.as_posix().encode()))
    initial = run(script, profile)
    if initial.returncode:
        raise RuntimeError(initial.stdout + initial.stderr)
    launch(profile, '', True)
    frontend = profile / 'GoldenSeed-OralCancer-AI' / 'frontend'
    lock = author / 'frontend' / 'package-lock.json'
    data = json.loads(lock.read_text(encoding='utf-8'))
    data['x-oralcare-local-test'] = 'changed-lockfile'
    lock.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    git('add', 'frontend/package-lock.json', cwd=author)
    git('commit', '-m', 'test lockfile update', cwd=author)
    git('push', 'origin', BRANCH, cwd=author)
    result = run(script, profile)
    if result.returncode or '已安全更新' not in result.stdout:
        raise RuntimeError(result.stdout + result.stderr)
    env = os.environ.copy()
    env['USERPROFILE'] = str(profile)
    refused = subprocess.run(['cmd', '/d', '/c', str(START)], input='N\n\n', text=True,
                             encoding='utf-8', errors='replace', env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    if refused.returncode == 0 or '依赖锁文件' not in refused.stdout:
        raise RuntimeError('Declined dependency update was not safely stopped')
    launch(profile, 'Y\n', True)
    marker = (frontend / 'node_modules' / '.oralcare-lock-sha256').read_text().strip()
    expected = hashlib.sha256((frontend / 'package-lock.json').read_bytes()).hexdigest()
    if marker != expected:
        raise AssertionError('Installed dependency marker does not match updated lockfile')
    launch(profile, '', False)
    print('PASS: remote update, lock change, decline, approved reinstall and repeat start')
