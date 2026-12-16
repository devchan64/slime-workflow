import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.runtime_home import apply_runtime_defaults, stage_runtime_skills, validate_runtime_policy


class HermesRuntimeHomeTests(unittest.TestCase):
    def test_default_mcp_entry_is_disabled_for_installed_hermes(self):
        import os
        import subprocess
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        python = runtime / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        program = '''from ruamel.yaml import YAML
from tools.mcp_tool_common import mcp_server_enabled
import sys
config = YAML(typ="safe").load(open(sys.argv[1]))
entry = config["mcp_servers"]["slime-readonly"]
assert entry["command"] == "/runtime/.venv/bin/python"
assert entry["args"] == ["/control/slime-readonly-server.py"]
assert not mcp_server_enabled(entry)
'''
        result = subprocess.run([str(python), '-c', program,
                                 str(workspace / 'workflow/domains/hermes_agent/runtime_defaults/config.yaml')],
                                cwd=runtime, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'),
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])

    def test_install_update_and_preserve_operator_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            defaults, home = root / 'defaults', root / 'home'
            defaults.mkdir()
            template = defaults / 'config.yaml'
            template.write_text('agent: {max_turns: 20}\n')
            self.assertEqual(apply_runtime_defaults(home, defaults)['status'], 'applied')
            self.assertEqual(apply_runtime_defaults(home, defaults)['status'], 'unchanged')
            template.write_text('agent: {max_turns: 30}\n')
            self.assertEqual(apply_runtime_defaults(home, defaults)['reason'], 'update_requires_reconciliation')
            self.assertEqual((home / 'config.yaml').read_text(), 'agent: {max_turns: 20}\n')
            (home / 'config.yaml').write_text('operator: true\n')
            template.write_text('agent: {max_turns: 40}\n')
            self.assertEqual(apply_runtime_defaults(home, defaults)['reason'], 'modified_file')
            self.assertEqual((home / 'config.yaml').read_text(), 'operator: true\n')

    def test_file_created_after_inspection_is_not_replaced(self):
        from workflow.domains.hermes_agent import runtime_home
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / 'home'
            original = runtime_home._write_new
            def concurrent_create(path, data):
                if path.name == 'config.yaml':
                    path.write_text('operator: true\n')
                return original(path, data)
            with patch.object(runtime_home, '_write_new', side_effect=concurrent_create):
                result = apply_runtime_defaults(home)
            self.assertEqual(result['reason'], 'concurrent_file_creation')
            self.assertEqual((home / 'config.yaml').read_text(), 'operator: true\n')

    def test_unmanaged_missing_and_symlink_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            defaults, home = root / 'defaults', root / 'home'
            defaults.mkdir()
            home.mkdir()
            (defaults / 'config.yaml').write_text('default: true\n')
            config = home / 'config.yaml'
            config.write_text('existing: true\n')
            self.assertEqual(apply_runtime_defaults(home, defaults)['reason'], 'unmanaged_file')
            config.unlink()
            apply_runtime_defaults(home, defaults)
            config.unlink()
            self.assertEqual(apply_runtime_defaults(home, defaults)['reason'], 'managed_file_missing')
            target = root / 'target'
            target.write_text('protected')
            config.symlink_to(target)
            with self.assertRaises(OSError):
                apply_runtime_defaults(home, defaults)
            self.assertEqual(target.read_text(), 'protected')

    def test_stage_skills_keeps_local_and_modified_files(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace, home = root / 'workspace', root / 'home'
            skills = workspace / 'workflow/domains/hermes_agent/skills'
            for name in ('alpha', 'beta'):
                (skills / name).mkdir(parents=True)
                (skills / name / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: test\n---\ncontent\n')
            (skills / 'registry.json').write_text(json.dumps({'version': 1, 'skills': [
                {'name': 'alpha', 'terms': ['alpha']}, {'name': 'beta', 'terms': ['beta']}]}))
            (home / 'skills/beta').mkdir(parents=True)
            (home / 'skills/beta/SKILL.md').write_text('user skill')
            result = stage_runtime_skills(home, workspace)
            self.assertEqual(result['alpha']['status'], 'applied')
            self.assertEqual(result['beta']['reason'], 'local_skill_collision')
            staged = home / 'slime-managed-skills/alpha/SKILL.md'
            staged.write_text('operator change')
            self.assertEqual(stage_runtime_skills(home, workspace)['alpha']['reason'], 'modified_file')
            self.assertEqual(staged.read_text(), 'operator change')
            self.assertEqual((home / 'skills/beta/SKILL.md').read_text(), 'user skill')

    def test_current_registry_is_staged(self):
        workspace = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / 'home'
            result = stage_runtime_skills(home, workspace)
            self.assertIn('generation-request', result)
            self.assertTrue(all(item['status'] == 'applied' for item in result.values()))
            self.assertEqual(
                (home / 'slime-managed-skills/generation-request/SKILL.md').read_bytes(),
                (workspace / 'workflow/domains/hermes_agent/skills/generation-request/SKILL.md').read_bytes())

    def test_runtime_policy_requires_explicit_false_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            apply_runtime_defaults(home)
            self.assertEqual(validate_runtime_policy(home), {'auto_continue': False})
            config = home / 'config.yaml'
            for text in ('desktop: {}\n', 'desktop: {auto_continue: {enabled: true}}\n',
                         'desktop: {auto_continue: {enabled: "false"}}\n',
                         'desktop: {auto_continue: {enabled: false, enabled: true}}\n'):
                with self.subTest(text=text):
                    config.write_text(text)
                    with self.assertRaises(ValueError):
                        validate_runtime_policy(home)
