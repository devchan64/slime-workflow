"""공식 설치의 YAML 편집기·프로젝트 API로 임시 프로필만 변경한다."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from workflow.domains.hermes_agent.runtime_integrity import chat_runtime_mounts

ROOT = Path(__file__).resolve().parents[2]


class HermesConfigureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (Path.home() / '.hermes/hermes-agent').is_dir():
            raise unittest.SkipTest('공식 Hermes 미설치')
        mounts = chat_runtime_mounts()
        if len(mounts) < 6:
            raise unittest.SkipTest('공식 모드 전용')
        cls.source, cls.python = mounts[1], Path(mounts[4]) / 'bin/python'

    def run_case(self, case):
        code = """
import os, runpy, sys
from pathlib import Path
sys.path[:0] = sys.argv[1:3]
from hermes_cli import projects_db
import hermes_yaml
home = Path.home()/'.hermes'
home.mkdir(mode=0o700)
os.umask(0o077)
app = runpy.run_path('scripts/configure-hermes.py')
def configure(**kwargs):
    app['configure'](home, **kwargs)
env, cfg = home/'.env', home/'config.yaml'
db = home/'projects.db'
""" + case
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([self.python, '-I', '-B', '-c', code, self.source, str(ROOT)],
                                    env={'HOME':temp,'PATH':os.environ['PATH']}, cwd=ROOT,
                                    capture_output=True, text=True, timeout=25)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('sk-test-preserve', result.stdout)

    def test_plan_fresh_install_and_repeat(self):
        self.run_case("""
configure()
assert not list(home.iterdir())
configure(apply=True)
key=env.read_text()
assert len(key.strip().split('=')[1])==64
assert env.stat().st_mode & 0o777 == 0o600
doc=hermes_yaml.safe_load(cfg.read_text())
assert doc['model']['default']=='qwen3.8-27b-local' and doc['display']['language']=='ko'
assert (home/'locales/ko.desktop.yaml').is_file()
assert len(doc['skills']['external_dirs'])==1 and 'mcp_servers' not in doc
mtime=cfg.stat().st_mtime_ns
configure(apply=True)
assert cfg.stat().st_mtime_ns==mtime and key==env.read_text()
assert not (home/'slime-config-backups').exists()
with projects_db.connect_closing(db) as c:
    projects=projects_db.list_projects(c)
    assert len(projects)==1 and projects[0].name=='ws_slime'
    assert projects_db.get_active_id(c)==projects[0].id
""")

    def test_preserve_settings_backup_and_active_project(self):
        self.run_case("""
cfg.write_text('# keep me\\nskills:\\n  external_dirs: [/custom]\\ndisplay: {compact: true}\\nmcp_servers: {slime-hermes: {command: other}}\\n')
env.write_text('OPENAI_API_KEY=sk-test-preserve')
original=cfg.read_bytes()
with projects_db.connect_closing(db) as c:
    other=projects_db.create_project(c,name='other',folders=[str(home)])
    projects_db.set_active(c,other)
configure(apply=True,mcp=True)
doc=hermes_yaml.safe_load(cfg.read_text())
assert doc['display']['compact'] and doc['skills']['external_dirs'][0]=='/custom'
assert doc['mcp_servers']['slime-hermes']['command']=='other'
assert '# keep me' in cfg.read_text() and env.read_text().startswith('OPENAI_API_KEY=sk-test-preserve\\n')
backup,=(home/'slime-config-backups').iterdir()
assert (backup/'config.yaml').read_bytes()==original
assert (backup/'.env').read_text()=='OPENAI_API_KEY=sk-test-preserve'
with projects_db.connect_closing(db) as c:
    assert projects_db.get_active_id(c)==other
""")

    def test_refuse_conflicts_before_writes(self):
        self.run_case("""
for value in ('fallback_providers: [external]', 'model: {api_key: sk-test-preserve}'):
    cfg.write_text(value)
    try: configure(apply=True)
    except app['ConfigError']: pass
    else: raise AssertionError('unsafe model')
    assert cfg.read_text()==value and not env.exists() and not db.exists()
cfg.write_text('{}')
with projects_db.connect_closing(db) as c:
    projects_db.create_project(c,name='ws_slime',folders=[str(home)])
try: configure(apply=True)
except app['ConfigError']: pass
else: raise AssertionError('overlapping project')
assert not env.exists() and not (home/'locales').exists() and cfg.read_text()=='{}'
""")

    def test_conflicting_locale_key_and_symlink_are_not_overwritten(self):
        self.run_case("""
locale=home/'locales/ko.desktop.yaml'
locale.parent.mkdir()
locale.write_text('custom translation')
try: configure(apply=True)
except app['ConfigError']: pass
else: raise AssertionError('locale overwrite')
assert locale.read_text()=='custom translation' and not cfg.exists()
locale.write_bytes((app['DEFAULTS']/'locales/ko.desktop.yaml').read_bytes())
env.write_text('SLIME_QWEN_API_KEY=invalid')
try: configure(apply=True)
except app['ConfigError']: pass
else: raise AssertionError('invalid token')
assert env.read_text()=='SLIME_QWEN_API_KEY=invalid' and not cfg.exists()
cfg.symlink_to(env)
try: configure(apply=True)
except app['ConfigError']: pass
else: raise AssertionError('config symlink')
assert cfg.is_symlink() and not db.exists()
""")

    def test_optional_mcp_registration(self):
        self.run_case("""
from unittest.mock import patch
with patch('os.access',return_value=True):
    configure(apply=True,mcp=True)
doc=hermes_yaml.safe_load(cfg.read_text())
entry=doc['mcp_servers']['slime-hermes']
assert entry['command'].endswith('/.local/hermes-mcp/bin/python')
assert entry['args']==[str(app['ROOT']/'mcp/hermes_server.py')]
assert entry['env']=={'AGENT_HUB_AGENT':'hermes'}
""")
