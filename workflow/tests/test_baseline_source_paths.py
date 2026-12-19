"""플레이어와 NPC의 제작 원본 경로를 원장 및 채택 기록과 대조한다."""
from hashlib import sha256
from pathlib import Path
import unittest

import yaml


WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BASELINE_SOURCE_ROOT = WORKFLOW_REPOSITORY_ROOT / 'baseline'


class BaselineSourcePathTests(unittest.TestCase):
    def test_npc_directories_match_approved_references(self):
        npc_source_root = BASELINE_SOURCE_ROOT / 'npc'
        npc_directories = [entry for entry in npc_source_root.iterdir() if entry.is_dir()]
        self.assertTrue(npc_directories)
        for npc_directory in npc_directories:
            with self.subTest(npc=npc_directory.name):
                current_manifest_data = yaml.safe_load((npc_directory / 'manifest.yaml').read_text(encoding='utf-8'))
                self.assertEqual(current_manifest_data['character_id'], npc_directory.name)
                current_motion_inputs = current_manifest_data['field_motion_inputs']
                current_image_references = [current_motion_inputs['idle'], current_motion_inputs['walk']]
                if current_manifest_data.get('reference_scope') != 'field_motion_only':
                    current_image_references.append(current_manifest_data['four_directions_reference'])
                for reference_field_name in ('face_reference', 'field_motion_source'):
                    if current_manifest_data.get(reference_field_name):
                        current_image_references.append(current_manifest_data[reference_field_name])
                for current_reference_data in current_image_references:
                    current_image_path = (npc_directory / current_reference_data['path']).resolve()
                    self.assertTrue(current_image_path.is_relative_to(npc_directory))
                    self.assertEqual(sha256(current_image_path.read_bytes()).hexdigest(), current_reference_data['sha256'])

    def test_default_player_sheet_paths(self):
        player_ledger_path = WORKFLOW_REPOSITORY_ROOT / 'ledger/baselines/player-default.yaml'
        player_sheet_entries = yaml.safe_load(player_ledger_path.read_text(encoding='utf-8'))['sheets']
        self.assertTrue(player_sheet_entries)
        for current_sheet_entry in player_sheet_entries:
            current_sheet_path = (BASELINE_SOURCE_ROOT / current_sheet_entry[0]).resolve()
            self.assertTrue(current_sheet_path.is_relative_to(BASELINE_SOURCE_ROOT / 'player/default/sprite-sheets'))
            self.assertTrue(current_sheet_path.is_file(), current_sheet_path)
