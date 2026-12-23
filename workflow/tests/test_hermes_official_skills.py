import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WORKSPACE = Path(__file__).resolve().parents[2]
SKILLS = WORKSPACE / 'workflow/domains/hermes_agent/official_skills'


class OfficialSkillsTests(unittest.TestCase):
    def test_writer_document_version_rules(self):
        for path in (SKILLS / 'slime-writer-document/SKILL.md', SKILLS.parent / 'skills/writer-document/SKILL.md'):
            with self.subTest(path=path):
                text = path.read_text(encoding='utf-8')
                for rule in ('문서 버전: v1', '문서 버전: main', 'guide-r1.md', 'guide-r2.md', '최대 번호', '개정 이력', '내부 명세 버전',
                             '파일명에 버전이 없어도', '문서 버전: r2', 'guide-v1r2.md', 'scripts/check_design_docs.py'):
                    self.assertIn(rule, text)


    def test_illustration_example_uses_separate_id_and_confirmed_version(self):
        import re
        for path in (WORKSPACE / 'skills/hermes/openai-credit-image-generation/SKILL.md',
                     SKILLS / 'slime-writer-document/references/story-illustration-preparation.md'):
            with self.subTest(path=path):
                text = path.read_text(encoding='utf-8')
                examples = re.findall(r'garam/ep00-prologue/(cs-garam-ep00-art-013)-(v[0-9]+)\.webp', text)
                self.assertEqual(examples, [('cs-garam-ep00-art-013', 'v1')])
                self.assertIn('`image.backend.story.' + examples[0][0] + '`', text)
                self.assertIn('`r1`', text)

    def test_installed_hermes_discovers_external_git_skill(self):
        source = Path.home() / '.hermes/hermes-agent'
        try:
            revision = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'],
                                      capture_output=True, text=True, check=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self.skipTest('공식 Hermes 소스를 확인할 수 없습니다.')
        if revision != '3158e0779add50282a6fa69e16e4eb2a26a9a623':
            self.skipTest('검증 대상 공식 Hermes 리비전이 아닙니다.')
        pythons = list((Path.home() / '.hermes/installs').glob('*/environments/*/venv/bin/python'))
        if len(pythons) != 1:
            self.skipTest('검증 대상 Hermes Python 환경이 유일하지 않습니다.')
        code = '''import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from agent.skill_utils import get_external_skills_dirs, iter_skill_index_files, parse_frontmatter
root = Path(sys.argv[2])
assert root in get_external_skills_dirs()
rows = [parse_frontmatter(p.read_text())[0] for p in iter_skill_index_files(root, "SKILL.md")]
expected = {"slime-workflow", "slime-sprite-sheet-registration", "slime-body-mannequin", "slime-generation-request", "slime-generation-result-lookup", "slime-generator-development", "slime-git-workspace", "slime-history-operations", "slime-map-asset-review", "slime-model-backup-sync", "slime-writer-document", "slime-report-minimax-h3-image", "slime-report-minimax-h3-i2v"}
assert {row.get("name") for row in rows} == expected
assert len(rows) == len(expected) and all(row.get("description") for row in rows)
'''
        with tempfile.TemporaryDirectory(prefix='hermes-skill-test-') as directory:
            home = Path(directory)
            import yaml
            (home / 'config.yaml').write_text(yaml.safe_dump({'skills': {'external_dirs': [str(SKILLS)]}}))
            environment = {**os.environ, 'HERMES_HOME': str(home), 'HOME': str(home), 'PYTHONDONTWRITEBYTECODE': '1'}
            result = subprocess.run([str(pythons[0]), '-B', '-c', code, str(source), str(SKILLS)],
                                    env=environment, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr[-1500:])


if __name__ == '__main__':
    unittest.main()
