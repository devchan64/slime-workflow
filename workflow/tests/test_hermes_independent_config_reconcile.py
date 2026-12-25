import json
from pathlib import Path
import shutil
import tempfile
import unittest

import yaml

from workflow.domains.hermes_agent.independent_config_reconcile import preview_config_update
from workflow.domains.hermes_agent.runtime_home import apply_runtime_defaults


class IndependentConfigReconcileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home, self.defaults = self.root / 'home', self.root / 'defaults'
        self.defaults.mkdir()
        self.template = self.defaults / 'config.yaml'
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: 1}\n')
        self.assertEqual(apply_runtime_defaults(self.home, self.defaults)['status'], 'applied')

    def test_three_way_candidate_preserves_operator_values_without_exposing_them(self):
        config = self.home / 'config.yaml'
        config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: 2}\nsecret: operator-secret-value\n')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: new, temperature: 1}\n')
        before = config.read_bytes()
        result = preview_config_update(self.home, self.defaults)
        self.assertEqual(result['state'], 'prepared')
        self.assertFalse(result['applied'])
        self.assertEqual(result['updated_paths'], [['model', 'name']])
        self.assertNotIn('operator-secret-value', json.dumps(result))
        candidate = self.home / '.slime-config-proposals' / (result['candidate_sha256'] + '.yaml')
        self.assertEqual(candidate.stat().st_mode & 0o777, 0o600)
        merged = yaml.safe_load(candidate.read_text())
        self.assertEqual(merged['model'], {'name': 'new', 'temperature': 2})
        self.assertEqual(merged['secret'], 'operator-secret-value')
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual(preview_config_update(self.home, self.defaults), result)

    def test_same_key_conflict_has_paths_only_and_preserves_files(self):
        config = self.home / 'config.yaml'
        config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: operator-secret, temperature: 1}\n')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: new-secret, temperature: 1}\n')
        before = config.read_bytes()
        result = preview_config_update(self.home, self.defaults)
        self.assertEqual(result['state'], 'conflict')
        self.assertEqual(result['paths'], [['model', 'name']])
        self.assertNotIn('secret', json.dumps(result))
        self.assertFalse((self.home / '.slime-config-proposals').exists())
        self.assertEqual(config.read_bytes(), before)

    def test_missing_baseline_only_recovers_from_exact_known_file(self):
        shutil.rmtree(self.home / '.slime-baselines')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: new, temperature: 1}\n')
        self.assertEqual(preview_config_update(self.home, self.defaults)['state'], 'prepared')
        shutil.rmtree(self.home / '.slime-baselines')
        (self.home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: local}\n')
        self.assertEqual(preview_config_update(self.home, self.defaults)['reason'], 'baseline_unavailable')

    def test_duplicate_keys_and_unsafe_policy_do_not_prepare_candidate(self):
        self.template.write_text('desktop: {auto_continue: {enabled: false, enabled: true}}\n')
        self.assertEqual(preview_config_update(self.home, self.defaults)['reason'], 'invalid_yaml')
        self.template.write_text('desktop: {auto_continue: {enabled: true}}\nmodel: {name: old, temperature: 1}\n')
        self.assertEqual(preview_config_update(self.home, self.defaults)['reason'], 'candidate_policy_invalid')
        self.assertFalse((self.home / '.slime-config-proposals').exists())

    def test_key_deletion_and_boolean_integer_conflict_are_distinct(self):
        (self.home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: true}\n')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: 2}\n')
        self.assertEqual(preview_config_update(self.home, self.defaults)['paths'], [['model', 'temperature']])
        (self.home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: 1}\n')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old}\n')
        result = preview_config_update(self.home, self.defaults)
        self.assertEqual(result['updated_paths'], [['model', 'temperature']])
        candidate = self.home / '.slime-config-proposals' / (result['candidate_sha256'] + '.yaml')
        self.assertNotIn('temperature', yaml.safe_load(candidate.read_text())['model'])

    def test_user_deletion_conflicts_with_upstream_edit(self):
        config = self.home / 'config.yaml'
        config.write_text('desktop: {auto_continue: {enabled: false}}\n')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: new, temperature: 1}\n')
        result = preview_config_update(self.home, self.defaults)
        self.assertEqual(result['state'], 'conflict')
        self.assertEqual(result['paths'], [['model']])
        self.assertFalse((self.home / '.slime-config-proposals').exists())

    def test_local_only_change_does_not_create_candidate(self):
        (self.home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: mine, temperature: 1}\n')
        result = preview_config_update(self.home, self.defaults)
        self.assertEqual(result['state'], 'unchanged')
        self.assertEqual(result['reason'], 'no_upstream_change')
        self.assertFalse((self.home / '.slime-config-proposals').exists())

    def test_null_is_distinct_from_deleted_key(self):
        from workflow.domains.hermes_agent.independent_config_reconcile import merge_config_sources

        config_merge_result = merge_config_sources(b'key: old', b'key: null', b'{}')
        self.assertEqual(config_merge_result.conflicting_config_paths, [['key']])
        with self.assertRaises(ValueError):
            config_merge_result.encode_candidate_bytes()

    def test_list_edits_are_atomic_and_type_sensitive(self):
        from workflow.domains.hermes_agent.independent_config_reconcile import merge_config_sources

        config_merge_result = merge_config_sources(b'items: [1, 2]', b'items: [true, 2]', b'items: [1, 3]')
        self.assertEqual(config_merge_result.conflicting_config_paths, [['items']])
        self.assertEqual(config_merge_result.updated_config_paths, [])

    def test_matching_edits_preserve_local_values_without_reporting_updates(self):
        from workflow.domains.hermes_agent.independent_config_reconcile import merge_config_sources

        config_merge_result = merge_config_sources(
            b'key: old', b'key: new\nlocal: private-value', b'key: new'
        )
        self.assertEqual(config_merge_result.updated_config_paths, [])
        self.assertEqual(config_merge_result.conflicting_config_paths, [])
        self.assertNotIn('private-value', repr(config_merge_result))
        self.assertEqual(config_merge_result.encode_candidate_bytes(), b'key: new\nlocal: private-value\n')

    def test_combined_path_limit_blocks_candidate_before_writing(self):
        from workflow.domains.hermes_agent import independent_config_reconcile as config_reconcile_module
        from unittest.mock import patch

        (self.home / 'config.yaml').write_text(
            'desktop: {auto_continue: {enabled: false}}\nmodel: {name: local, temperature: 1}\n'
        )
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: new, temperature: 2}\n')
        with patch.object(config_reconcile_module, 'MAX_CHANGED_PATHS', 1):
            candidate_preview_result = preview_config_update(self.home, self.defaults)
        self.assertEqual(candidate_preview_result['state'], 'blocked')
        self.assertEqual(candidate_preview_result['reason'], 'too_many_changed_paths')
        self.assertFalse((self.home / '.slime-config-proposals').exists())
