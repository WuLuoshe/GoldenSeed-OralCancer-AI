import hashlib
import os
import pathlib
import subprocess
import tempfile
import unittest

from test_onboarding import DOWNLOAD, START, run

BRANCH = 'feature/fe-round01-final-fixes'


def git(*args, cwd=None):
    return subprocess.run(['git', *map(str, args)], cwd=cwd, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


class IncrementalTests(unittest.TestCase):
    def test_fast_forward_no_change_and_personal_branch(self):
        with tempfile.TemporaryDirectory(prefix='oral update ') as temporary:
            root = pathlib.Path(temporary)
            remote, author, profile = root / 'remote.git', root / 'author', root / '用户 profile'
            git('init', '--bare', remote)
            git('clone', remote, author)
            git('config', 'user.name', 'Test', cwd=author)
            git('config', 'user.email', 'test@example.invalid', cwd=author)
            git('checkout', '-b', BRANCH, cwd=author)
            (author / 'frontend').mkdir()
            (author / 'frontend' / 'package.json').write_text('{}')
            (author / '.gitignore').write_text('frontend/冲突文件.txt\n', encoding='utf-8')
            git('add', 'frontend/package.json', '.gitignore', cwd=author)
            git('commit', '-m', 'base', cwd=author)
            git('push', '-u', 'origin', BRANCH, cwd=author)
            profile.mkdir()
            # Test copy points to the disposable local remote; production URL stays unchanged.
            script = root / 'download.bat'
            content = DOWNLOAD.read_bytes().replace(
                b'https://github.com/WuLuoshe/GoldenSeed-OralCancer-AI.git',
                remote.as_posix().encode('utf-8'))
            script.write_bytes(content)
            first = run(script, profile)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            target = profile / 'GoldenSeed-OralCancer-AI'
            second = run(script, profile)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertIn('已经是最新版本', second.stdout)
            self.assertIn(BRANCH, second.stdout)
            (author / 'frontend' / 'new.txt').write_text('new')
            git('add', 'frontend/new.txt', cwd=author)
            git('commit', '-m', 'advance', cwd=author)
            git('push', 'origin', BRANCH, cwd=author)
            latest = git('rev-parse', 'HEAD', cwd=author).stdout.strip()
            updated = run(script, profile)
            self.assertEqual(updated.returncode, 0, updated.stdout + updated.stderr)
            self.assertEqual(git('rev-parse', 'HEAD', cwd=target).stdout.strip(), latest)
            self.assertIn(latest[:7], updated.stdout)
            self.assertEqual((target / 'frontend' / 'new.txt').read_text(), 'new')
            ignored = target / 'frontend' / '冲突文件.txt'
            ignored.write_text('personal ignored file')
            (author / 'frontend' / '冲突文件.txt').write_text('upstream file')
            git('add', '-f', 'frontend/冲突文件.txt', cwd=author)
            git('commit', '-m', 'add ignored path', cwd=author)
            git('push', 'origin', BRANCH, cwd=author)
            protected = run(script, profile)
            self.assertNotEqual(protected.returncode, 0, protected.stdout + protected.stderr)
            self.assertEqual(ignored.read_text(), 'personal ignored file')
            self.assertEqual(git('rev-parse', 'HEAD', cwd=target).stdout.strip(), latest)
            git('config', 'user.name', 'Test', cwd=target)
            git('config', 'user.email', 'test@example.invalid', cwd=target)
            (target / 'personal.txt').write_text('local commit')
            git('add', 'personal.txt', cwd=target)
            git('commit', '-m', 'local work', cwd=target)
            local_head = git('rev-parse', 'HEAD', cwd=target).stdout.strip()
            diverged = run(script, profile)
            self.assertNotEqual(diverged.returncode, 0)
            self.assertEqual(git('rev-parse', 'HEAD', cwd=target).stdout.strip(), local_head)
            self.assertEqual(ignored.read_text(), 'personal ignored file')
            git('switch', '-c', 'personal-work', cwd=target)
            blocked = run(script, profile)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertEqual(git('branch', '--show-current', cwd=target).stdout.strip(), 'personal-work')
            self.assertEqual(git('rev-parse', 'HEAD', cwd=target).stdout.strip(), local_head)

    def test_changed_lockfile_requires_permission_before_reinstall(self):
        with tempfile.TemporaryDirectory(prefix='oral lock ') as temporary:
            root = pathlib.Path(temporary)
            frontend = root / 'GoldenSeed-OralCancer-AI' / 'frontend'
            vite = frontend / 'node_modules' / '.bin' / 'vite.cmd'
            vite.parent.mkdir(parents=True)
            vite.write_text('@exit /b 0')
            (frontend / 'package.json').write_text('{}')
            lock = frontend / 'package-lock.json'
            lock.write_text('{"version": 2}')
            marker = frontend / 'node_modules' / '.oralcare-lock-sha256'
            marker.write_text(hashlib.sha256(b'{"version": 1}').hexdigest())
            env = os.environ.copy()
            env['USERPROFILE'] = str(root)
            result = subprocess.run(['cmd', '/d', '/c', str(START)], input='N\n\n', text=True,
                                    encoding='utf-8', errors='replace', env=env,
                                    capture_output=True, timeout=30)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('依赖锁文件', result.stdout)
            self.assertTrue(vite.is_file())
            self.assertEqual(marker.read_text(), hashlib.sha256(b'{"version": 1}').hexdigest())


if __name__ == '__main__':
    unittest.main()
