import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import official_install


class OfficialInstallTests(unittest.TestCase):
    def test_download_hash_mismatch_is_refused(self):
        with patch.object(official_install, 'urlopen', return_value=io.BytesIO(b'unexpected')):
            with self.assertRaisesRegex(ValueError, '해시'):
                official_install._read_installer()

    def test_install_uses_official_defaults_and_pinned_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            logger, run = Mock(), Mock()
            with patch.object(Path, 'home', return_value=root), \
                 patch.object(official_install.os, 'geteuid', return_value=1000), \
                 patch.object(official_install, '_read_installer', return_value=b'fixture'), \
                 patch.object(official_install, '_verify_install') as verify:
                official_install.prepare_official_install(root / 'workspace', logger, run)
            command = run.call_args.args[0]
            self.assertNotIn('--dir', command)
            self.assertNotIn('--hermes-home', command)
            self.assertIn('--non-interactive', command)
            self.assertEqual(command[command.index('--commit') + 1], official_install.OFFICIAL_REVISION)
            verify.assert_called_once_with(root)

    def test_incomplete_existing_install_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / '.hermes/hermes-agent'
            source.mkdir(parents=True)
            (source / 'partial').write_text('preserve')
            run = Mock()
            with patch.object(Path, 'home', return_value=root), \
                 patch.object(official_install.os, 'geteuid', return_value=1000), \
                 patch.object(official_install, '_verify_install', side_effect=ValueError('incomplete')):
                with self.assertRaisesRegex(ValueError, '미완료'):
                    official_install.prepare_official_install(root / 'workspace', Mock(), run)
            run.assert_not_called()
            self.assertEqual((source / 'partial').read_text(), 'preserve')

    def test_existing_verified_install_is_not_modified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.hermes/hermes-agent').mkdir(parents=True)
            run = Mock()
            with patch.object(Path, 'home', return_value=root), \
                 patch.object(official_install.os, 'geteuid', return_value=1000), \
                 patch.object(official_install, '_verify_install') as verify:
                official_install.prepare_official_install(root / 'workspace', Mock(), run)
            verify.assert_called_once_with(root)
            run.assert_not_called()

    def test_root_execution_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(official_install.os, 'geteuid', return_value=0):
            with self.assertRaisesRegex(ValueError, '일반 사용자'):
                official_install.prepare_official_install(Path(directory), Mock(), Mock())

    def test_verification_checks_record_and_command_version(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / '.hermes/hermes-agent'
            executable = source / '.hermes/bin/hermes'
            executable.parent.mkdir(parents=True)
            executable.write_text('#!/bin/sh\n')
            executable.chmod(0o700)
            marker = source / '.hermes-bootstrap-complete'
            marker.write_text(json.dumps({'pinnedCommit': official_install.OFFICIAL_REVISION}))
            with patch.object(official_install, 'verify_hermes_source_checkout') as source_check, \
                 patch.object(official_install.subprocess, 'run', return_value=Mock(stdout='upstream ' + official_install.OFFICIAL_REVISION[:8])) as version:
                official_install._verify_install(home)
                source_check.assert_called_once_with(source, prepared=False, revision=official_install.OFFICIAL_REVISION)
                self.assertEqual(version.call_args.args[0], [str(executable), '--version'])
                marker.write_text(json.dumps({'pinnedCommit': '0' * 40}))
                with self.assertRaises(ValueError):
                    official_install._verify_install(home)

    def test_update_plan_uses_verified_install_and_never_runs_update(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with patch.object(official_install, '_verify_install') as verify, \
                 patch.object(official_install.subprocess, 'run', return_value=Mock(stdout='Update plan:\n  Install: git')) as run:
                self.assertIn('Install: git', official_install.describe_official_update(home))
            verify.assert_called_once_with(home)
            self.assertEqual(run.call_args.args[0], [str(home / '.hermes/hermes-agent/.hermes/bin/hermes'), 'update', '--plan'])
            self.assertEqual(run.call_args.kwargs['env']['HOME'], str(home))
            self.assertNotIn('HERMES_HOME', run.call_args.kwargs['env'])

    def test_update_plan_fails_closed_on_unverified_or_empty_output(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            with patch.object(official_install, '_verify_install', side_effect=ValueError('invalid')), \
                 patch.object(official_install.subprocess, 'run') as run:
                with self.assertRaises(ValueError):
                    official_install.describe_official_update(home)
                run.assert_not_called()
            with patch.object(official_install, '_verify_install'), \
                 patch.object(official_install.subprocess, 'run', return_value=Mock(stdout='  ')):
                with self.assertRaisesRegex(ValueError, '비어'):
                    official_install.describe_official_update(home)
