"""병합용 구조 검사와 기동 정책의 공통 규칙 및 적용 범위를 확인한다."""
from unittest import TestCase
from unittest.mock import patch

import yaml

from workflow.domains.hermes_agent import independent_config_yaml as config_yaml_module

DISABLED_AUTO_CONTINUE = b'desktop: {auto_continue: {enabled: false}}\n'


class IndependentConfigYamlTests(TestCase):
    def test_duplicate_and_non_string_keys_rejected_by_both_loaders(self):
        for invalid_mapping_bytes in (b'nested: {key: 1, key: 2}', b'nested: {1: value}', b'nested: {true: value}'):
            for config_loader_function in (config_yaml_module.load_comparable_config, config_yaml_module.load_runtime_config):
                with self.subTest(mapping=invalid_mapping_bytes, loader=config_loader_function.__name__):
                    with self.assertRaises(ValueError):
                        config_loader_function(DISABLED_AUTO_CONTINUE + invalid_mapping_bytes)

    def test_project_rules_do_not_change_yaml_safe_loader(self):
        self.assertEqual(yaml.safe_load(b'key: 1\nkey: 2'), {'key': 2})

    def test_shared_alias_counts_each_use_without_becoming_a_cycle(self):
        shared_alias_bytes = b'first: &shared [one, two]\nsecond: *shared'
        with patch.object(config_yaml_module, 'MAX_CONFIG_NODES', 7):
            parsed_config_data = config_yaml_module.load_comparable_config(shared_alias_bytes)
            self.assertEqual(parsed_config_data['second'], ['one', 'two'])
        with patch.object(config_yaml_module, 'MAX_CONFIG_NODES', 6):
            with self.assertRaises(ValueError):
                config_yaml_module.load_comparable_config(shared_alias_bytes)

    def test_recursive_alias_cannot_enter_merge(self):
        with self.assertRaises(ValueError):
            config_yaml_module.load_comparable_config(b'cycle: &cycle [*cycle]')

    def test_depth_limit_counts_root_as_zero(self):
        with patch.object(config_yaml_module, 'MAX_CONFIG_DEPTH', 2):
            self.assertEqual(config_yaml_module.load_comparable_config(b'key: [1]'), {'key': [1]})
            with self.assertRaises(ValueError):
                config_yaml_module.load_comparable_config(b'key: [[1]]')

    def test_non_finite_numbers_and_dates_cannot_enter_merge(self):
        for unsupported_value_bytes in (b'.nan', b'.inf', b'-.inf', b'2026-01-01'):
            with self.subTest(value=unsupported_value_bytes), self.assertRaises(ValueError):
                config_yaml_module.load_comparable_config(b'key: ' + unsupported_value_bytes)

    def test_comparison_does_not_require_launch_policy(self):
        self.assertEqual(config_yaml_module.load_comparable_config(b'key: false'), {'key': False})
        for invalid_policy_bytes in (b'key: false', b'desktop: {auto_continue: {enabled: 0}}'):
            with self.subTest(policy=invalid_policy_bytes), self.assertRaises(ValueError):
                config_yaml_module.load_runtime_config(invalid_policy_bytes)

    def test_parse_failure_hides_config_content(self):
        for config_loader_function in (config_yaml_module.load_runtime_config, config_yaml_module.load_comparable_config):
            with self.assertRaises(ValueError) as parse_config_error:
                config_loader_function(b'key: [private-value')
            self.assertNotIn('private-value', str(parse_config_error.exception))
            self.assertIsNone(parse_config_error.exception.__cause__)
