"""플레이어와 NPC의 제작 원본 경로를 원장 및 채택 기록과 대조한다."""
from hashlib import sha256
from pathlib import Path
import unittest

import yaml


WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BASELINE_SOURCE_ROOT = WORKFLOW_REPOSITORY_ROOT / 'baseline'
NAMED_MINOR_ROOT = BASELINE_SOURCE_ROOT / 'named-minor'
BATTLE_ONLY_NPC = 'guild-novice'
RETIRED_WALK_NPCS = {'mire', 'raon'}
NPC_COMPATIBILITY_PATHS = {
    'dami': NAMED_MINOR_ROOT / 'dami',
    'eden': NAMED_MINOR_ROOT / 'eden',
}


class BaselineSourcePathTests(unittest.TestCase):
    def test_npc_directories_match_approved_references(self):
        npc_source_root = BASELINE_SOURCE_ROOT / 'npc'
        npc_directories = [entry for entry in npc_source_root.iterdir() if entry.is_dir()]
        self.assertTrue(npc_directories)
        for character_id, source_directory in NPC_COMPATIBILITY_PATHS.items():
            legacy_directory = npc_source_root / character_id
            self.assertTrue(legacy_directory.is_symlink())
            self.assertEqual(legacy_directory.resolve(strict=True), source_directory)
        for npc_directory in npc_directories:
            with self.subTest(npc=npc_directory.name):
                current_manifest_data = yaml.safe_load((npc_directory / 'manifest.yaml').read_text(encoding='utf-8'))
                self.assertEqual(current_manifest_data['character_id'], npc_directory.name)
                source_directory = NPC_COMPATIBILITY_PATHS.get(npc_directory.name, npc_directory)
                current_image_references = []
                if npc_directory.name == BATTLE_ONLY_NPC:
                    current_image_references.append(current_manifest_data['combat_side_reference'])
                else:
                    motion_inputs = current_manifest_data['field_motion_inputs']
                    current_image_references.append(motion_inputs['idle'])
                    if npc_directory.name in RETIRED_WALK_NPCS:
                        self.assertEqual(current_manifest_data['retired_field_walk_source']['status'], 'deleted')
                    if npc_directory.name not in RETIRED_WALK_NPCS or 'walk' in motion_inputs:
                        current_image_references.append(motion_inputs['walk'])
                if current_manifest_data.get('reference_scope') != 'field_motion_only':
                    current_image_references.append(current_manifest_data['four_directions_reference'])
                for reference_field_name in ('face_reference', 'field_motion_source'):
                    if current_manifest_data.get(reference_field_name):
                        current_image_references.append(current_manifest_data[reference_field_name])
                for current_reference_data in current_image_references:
                    current_image_path = (npc_directory / current_reference_data['path']).resolve()
                    self.assertTrue(current_image_path.is_relative_to(source_directory))
                    self.assertEqual(sha256(current_image_path.read_bytes()).hexdigest(), current_reference_data['sha256'])

    def test_exclusive_art_stays_in_its_character_directory(self):
        owners = set()
        for category in ('supporting', 'named-minor'):
            root = BASELINE_SOURCE_ROOT / category
            directories = [entry for entry in root.iterdir() if entry.is_dir()]
            self.assertTrue(directories)
            for directory in directories:
                with self.subTest(category=category, character=directory.name):
                    self.assertFalse(directory.is_symlink())
                    main = yaml.safe_load((directory / 'manifest.yaml').read_text(encoding='utf-8'))
                    owner = main['exclusive_to']
                    self.assertNotIn(owner, owners)
                    owners.add(owner)
                    for record in directory.rglob('manifest.yaml'):
                        data = yaml.safe_load(record.read_text(encoding='utf-8'))
                        self.assertEqual(data['exclusive_to'], owner)
                        reference = data.get('four_directions_reference', data)
                        image = (record.parent / reference['path']).resolve(strict=True)
                        self.assertTrue(image.is_relative_to(directory))
                        self.assertEqual(sha256(image.read_bytes()).hexdigest(), reference['sha256'])

    def test_default_player_sheet_paths(self):
        player_ledger_path = WORKFLOW_REPOSITORY_ROOT / 'ledger/baselines/player-garam.yaml'
        player_sheet_entries = yaml.safe_load(player_ledger_path.read_text(encoding='utf-8'))['sheets']
        self.assertTrue(player_sheet_entries)
        for current_sheet_entry in player_sheet_entries:
            current_sheet_path = (BASELINE_SOURCE_ROOT / current_sheet_entry[0]).resolve()
            self.assertTrue(current_sheet_path.is_relative_to(BASELINE_SOURCE_ROOT / 'player/garam/sprite-sheets'))
            self.assertTrue(current_sheet_path.is_file(), current_sheet_path)
