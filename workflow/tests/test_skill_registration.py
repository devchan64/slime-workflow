import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import yaml
from workflow.common import skill_registration as setup


class SkillRegistrationTests(unittest.TestCase):
    def setUp(self):
        temporary_config_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_config_directory.cleanup)
        self.test_home_directory = Path(temporary_config_directory.name)
        test_skill_directory = self.test_home_directory / "repo"
        test_skill_directory.mkdir()
        for skill_group_name in ("shared", "codex-antigravity", *setup.SUPPORTED_AGENT_NAMES):
            shutil.copytree(setup.SKILL_ROOT_DIRECTORY / skill_group_name, test_skill_directory / skill_group_name)
        shutil.copy(setup.SKILL_ROOT_DIRECTORY / "targets.json", test_skill_directory)
        registration_config_data = patch.multiple(setup, SKILL_ROOT_DIRECTORY=test_skill_directory, USER_HOME_DIRECTORY=self.test_home_directory)
        registration_config_data.start()
        self.addCleanup(registration_config_data.stop)
        self.skill_source_directory = test_skill_directory / "shared/hermes-instruct"
        self.skill_link_path = self.test_home_directory / ".codex/skills/hermes-instruct"

    def test_hermes_rejects_codex_antigravity_group_before_any_setup(self):
        targets = setup.SKILL_ROOT_DIRECTORY / "targets.json"
        config = json.loads(targets.read_text())
        config["hermes"].append("codex-antigravity")
        targets.write_text(json.dumps(config))

        with self.assertRaisesRegex(ValueError, "codex-antigravity"):
            setup.manage_skill_registration("setup")
        self.assertFalse(self.skill_link_path.is_symlink())
        self.assertFalse((self.test_home_directory / ".hermes/config.yaml").exists())

    def test_register_and_repeat(self):
        hermes_config_path = self.test_home_directory / ".hermes/config.yaml"
        hermes_config_path.parent.mkdir()
        hermes_config_path.write_text("skills:\n  external_dirs:\n    - /official\n# keep\n")
        antigravity_config_path = self.test_home_directory / ".gemini/config/skills.json"
        antigravity_config_path.parent.mkdir(parents=True)
        antigravity_config_path.write_text('{"entries":[{"path":"/other"}]}')
        self.assertEqual(setup.manage_skill_registration("setup"), 0)
        self.assertEqual(setup.manage_skill_registration("check"), 0)
        self.assertEqual(setup.manage_skill_registration("setup"), 0)
        self.assertTrue(self.skill_link_path.is_symlink())
        self.assertIn("/official", yaml.safe_load(hermes_config_path.read_text())["skills"]["external_dirs"])
        self.assertIn("# keep", hermes_config_path.read_text())
        self.assertEqual(len(json.loads(antigravity_config_path.read_text())["entries"]), 4)

    def test_conflict_preserves_local_file(self):
        shutil.copytree(self.skill_source_directory, self.skill_link_path)
        self.assertEqual(setup.manage_skill_registration("setup"), 1)
        self.assertFalse(self.skill_link_path.is_symlink())
        self.assertFalse((self.test_home_directory / ".gemini").exists())

    def test_scoped_registration_ignores_content_changes(self):
        self.assertEqual(setup.manage_skill_registration("check", "codex"), 1)
        self.assertFalse(self.skill_link_path.parent.exists())
        self.assertEqual(setup.manage_skill_registration("setup", "codex", self.skill_source_directory.name), 0)
        self.assertEqual(len(list(self.skill_link_path.parent.iterdir())), 1)
        with (self.skill_source_directory / "SKILL.md").open("a") as stream:
            stream.write("edit")
        self.assertEqual(setup.manage_skill_registration("check", "codex", self.skill_source_directory.name), 0)
        self.assertTrue((self.skill_link_path / "SKILL.md").read_text().endswith("edit"))
        with self.assertRaises(ValueError):
            setup.manage_skill_registration("setup", "hermes", "unknown")

    def test_stale_link(self):
        self.assertEqual(setup.manage_skill_registration("setup", "codex"), 0)
        self.skill_source_directory.rename(self.test_home_directory / "retired")
        self.assertEqual(setup.manage_skill_registration("check", "codex"), 1)
        self.assertTrue(self.skill_link_path.is_symlink())

    def test_folder_scope(self):
        self.assertEqual(setup.manage_skill_registration("setup", "hermes", self.skill_source_directory.name), 1)
        self.assertFalse((self.test_home_directory / ".hermes").exists())

    def test_other_link(self):
        self.skill_link_path.parent.mkdir(parents=True)
        self.skill_link_path.symlink_to(self.test_home_directory / "absent")
        self.assertEqual(setup.manage_skill_registration("setup"), 1)
        self.assertTrue(self.skill_link_path.is_symlink())
