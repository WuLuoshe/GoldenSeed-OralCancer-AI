import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent
DOWNLOAD = ROOT / '一键获取项目.bat'
START = ROOT / '一键启动前端.bat'


def run(script, profile, env=None):
    variables = os.environ.copy()
    variables.update(USERPROFILE=str(profile), GIT_TERMINAL_PROMPT='0')
    variables.update(env or {})
    return subprocess.run(['cmd', '/d', '/c', str(script)], input='\n', text=True,
                          encoding='utf-8', errors='replace', env=variables,
                          capture_output=True, timeout=90)


class Smoke(unittest.TestCase):
    def test_both_scripts_exist(self):
        self.assertTrue(DOWNLOAD.is_file())
        self.assertTrue(START.is_file())

    def test_non_repository_is_not_overwritten(self):
        with tempfile.TemporaryDirectory(prefix='oral 测试 ') as d:
            target = pathlib.Path(d) / 'GoldenSeed-OralCancer-AI'
            target.mkdir()
            (target / 'keep.txt').write_text('keep')
            result = run(DOWNLOAD, d)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((target / 'keep.txt').read_text(), 'keep')
            self.assertIn('不是有效的 Git 项目', result.stdout)

    def test_missing_git_and_node(self):
        with tempfile.TemporaryDirectory(prefix='oral ') as d:
            env = {'PATH': str(pathlib.Path(os.environ['SystemRoot']) / 'System32')}
            download = run(DOWNLOAD, d, env)
            start = run(START, d, env)
            self.assertNotEqual(download.returncode, 0)
            self.assertIn('未找到 Git', download.stdout)
            self.assertNotEqual(start.returncode, 0)
            self.assertIn('未找到 Node.js', start.stdout)

    def test_network_failure_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory(prefix='oral ') as d:
            env = {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.proxy',
                   'GIT_CONFIG_VALUE_0': 'http://127.0.0.1:9'}
            result = run(DOWNLOAD, d, env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('下载失败', result.stdout)
            self.assertNotIn('获取成功', result.stdout)

    def test_authentication_failure_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory(prefix='oral ') as d:
            env = {'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': str(pathlib.Path(d) / 'empty-gitconfig'),
                   'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'credential.helper',
                   'GIT_CONFIG_VALUE_0': '', 'GIT_ASKPASS': '', 'SSH_ASKPASS': ''}
            result = run(DOWNLOAD, d, env)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('下载失败', result.stdout)
            self.assertNotIn('获取成功', result.stdout)

    def test_real_clone_update_and_dirty_protection(self):
        with tempfile.TemporaryDirectory(prefix='oral 测试 ') as d:
            target = pathlib.Path(d) / 'GoldenSeed-OralCancer-AI'
            first = run(DOWNLOAD, d)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertEqual(subprocess.check_output(['git', '-C', str(target), 'branch', '--show-current'], text=True).strip(),
                             'feature/fe-round01-final-fixes')
            second = run(DOWNLOAD, d)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            before = subprocess.check_output(['git', '-C', str(target), 'rev-parse', 'HEAD'], text=True).strip()
            offline = run(DOWNLOAD, d, {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.proxy',
                                        'GIT_CONFIG_VALUE_0': 'http://127.0.0.1:9'})
            self.assertNotEqual(offline.returncode, 0)
            self.assertIn('更新失败', offline.stdout)
            self.assertEqual(subprocess.check_output(['git', '-C', str(target), 'rev-parse', 'HEAD'], text=True).strip(), before)
            changed = target / 'frontend' / 'package.json'
            original = changed.read_bytes()
            changed.write_bytes(original + b'\n')
            third = run(DOWNLOAD, d)
            self.assertNotEqual(third.returncode, 0)
            self.assertIn('未提交', third.stdout)
            self.assertEqual(changed.read_bytes(), original + b'\n')
            changed.write_bytes(original)
            new_file = target / 'teammate-notes.txt'
            new_file.write_text('do not overwrite', encoding='utf-8')
            fourth = run(DOWNLOAD, d)
            self.assertNotEqual(fourth.returncode, 0)
            self.assertIn('未提交', fourth.stdout)
            self.assertEqual(new_file.read_text(encoding='utf-8'), 'do not overwrite')


if __name__ == '__main__':
    unittest.main()
