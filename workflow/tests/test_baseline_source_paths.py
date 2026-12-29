"""플레이어와 NPC의 제작 원본 경로를 원장 및 채택 기록과 대조한다."""
from hashlib import sha256
from pathlib import Path
import unittest

import yaml


WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BASELINE_SOURCE_ROOT = WORKFLOW_REPOSITORY_ROOT / 'baseline'
LEGACY_NPC_ROOT = BASELINE_SOURCE_ROOT / 'npc'
NPC_INDEX = BASELINE_SOURCE_ROOT / 'npc-main.md'
KEY_FIGURES_ROOT = BASELINE_SOURCE_ROOT / 'npc-key-figures'
GUILD_ROOT = BASELINE_SOURCE_ROOT / 'npc-guild'
LEGACY_ROLE_ROOT = BASELINE_SOURCE_ROOT / 'npc-roles'
PROLOGUE_ROOT = BASELINE_SOURCE_ROOT / 'character-story' / 'garam' / 'ep00-prologue'
NPC_DOMAIN_ROOTS = (
    BASELINE_SOURCE_ROOT / 'npc-companions',
    KEY_FIGURES_ROOT,
    BASELINE_SOURCE_ROOT / 'npc-regional',
    GUILD_ROOT,
)
NAMED_MINOR_ROOT = BASELINE_SOURCE_ROOT / 'npc-minor'
MINOR_INDEX = BASELINE_SOURCE_ROOT / 'npc-minor-main.md'
RETIRED_MINOR_ALIAS = BASELINE_SOURCE_ROOT / 'named-minor'
REGIONAL_REGULAR_ROOT = BASELINE_SOURCE_ROOT / 'npc-minor-regular'
REGIONAL_CONDITIONAL_ROOT = BASELINE_SOURCE_ROOT / 'npc-minor-conditional'
MINOR_ROOTS = (
    NAMED_MINOR_ROOT,
    REGIONAL_REGULAR_ROOT,
    REGIONAL_CONDITIONAL_ROOT,
)
SUPPORTING_ROOT = BASELINE_SOURCE_ROOT / 'npc-supporting'
RETIRED_SUPPORTING_ALIAS = BASELINE_SOURCE_ROOT / 'supporting'
JULIAN_SOURCE = SUPPORTING_ROOT / 'julian'
JULIAN_LEGACY_FILES = (
    'character-jiwan-face-front-square-v1.png',
    'character-jiwan-four-directions-v1.png',
    'jiwan-front-right-512x768-v1.png',
)
YUNA_ID = 'yuna'
YUNA_SOURCE = SUPPORTING_ROOT / YUNA_ID
YUNA_LEGACY_LINKS = KEY_FIGURES_ROOT / YUNA_ID
YUNA_REFERENCED_FILES = {
    'character-yuna-four-directions-v1.png',
    'character-yuna-face-front-square-v1.png',
    'character-yuna-field-walk-quarter-512x768-v1.png',
}
EXTRAS_CATALOG = BASELINE_SOURCE_ROOT / 'npc-catalog' / 'extras-main.md'
EXTRAS_BY_ROLE = {
    '주민': BASELINE_SOURCE_ROOT / 'npc-extras-villager',
    '여행자': BASELINE_SOURCE_ROOT / 'npc-extras-traveler',
    '운송인': BASELINE_SOURCE_ROOT / 'npc-extras-carrier',
    '일꾼': BASELINE_SOURCE_ROOT / 'npc-extras-worker',
    '담당자': BASELINE_SOURCE_ROOT / 'npc-extras-staff',
    '경비': BASELINE_SOURCE_ROOT / 'npc-extras-guard',
    '무장조': BASELINE_SOURCE_ROOT / 'npc-extras-fighter',
}
RETIRED_EXTRAS_ROOTS = (BASELINE_SOURCE_ROOT / 'extras', BASELINE_SOURCE_ROOT / 'npc-extras')
EXCLUSIVE_ROOTS = (SUPPORTING_ROOT, *MINOR_ROOTS)
BATTLE_ONLY_NPC = 'guild-novice'
ILLUSTRATION_SCOPE = 'illustration'
ILLUSTRATION_ONLY_FIGURES = {
    'manwol': ('만월', 'r3'),
    'galpi': ('갈피', 'r2'),
}
RETIRED_WALK_NPCS = {'mire', 'raon'}
SHARED_MINOR_ACTOR = 'eden'
SHARED_ARTWORK = 'shared'
SUPPORTING_MOTION_SOURCES = {
    YUNA_ID: YUNA_SOURCE,
    'mael': SUPPORTING_ROOT / 'mael',
    'jiwan': JULIAN_SOURCE,
}
MINOR_MOTION_SOURCES = {
    'daon': REGIONAL_REGULAR_ROOT / 'daon',
    'roen': REGIONAL_REGULAR_ROOT / 'roen',
    'mora': REGIONAL_REGULAR_ROOT / 'mora',
    'mugyeom': REGIONAL_REGULAR_ROOT / 'bruno',
    'seorin': REGIONAL_REGULAR_ROOT / 'seorin',
    'dren': REGIONAL_CONDITIONAL_ROOT / 'dren',
    'barden': REGIONAL_CONDITIONAL_ROOT / 'barden',
    'dami': NAMED_MINOR_ROOT / 'dami',
    SHARED_MINOR_ACTOR: NAMED_MINOR_ROOT / SHARED_MINOR_ACTOR,
}


class BaselineSourcePathTests(unittest.TestCase):
    def test_illustration_figures_match_approved_full_body_art(self):
        """동작 입력이 없는 삽화 전용 인물도 다른 배역의 등록 상태와 독립적으로 검사한다."""
        index = NPC_INDEX.read_text(encoding='utf-8')
        for character_id, (owner, revision) in ILLUSTRATION_ONLY_FIGURES.items():
            with self.subTest(npc=character_id):
                directory = KEY_FIGURES_ROOT / character_id
                record = yaml.safe_load((directory / 'manifest.yaml').read_text(encoding='utf-8'))
                self.assertEqual(record['character_id'], character_id)
                self.assertEqual(record['exclusive_to'], owner)
                self.assertEqual(record['reference_scope'], ILLUSTRATION_SCOPE)
                self.assertEqual(record['status'], 'user_approved')
                self.assertIn(f'](npc-key-figures/{character_id}/README.md)', index)

                sheet = record['four_directions_reference']
                stem = f'character-{character_id}-four-directions'
                self.assertEqual(sheet['path'], f'{stem}-main.png')
                self.assertEqual(record['path'], sheet['path'])
                self.assertEqual(record['adopted_from'], f'review/{stem}-{revision}.png')
                for path in (record['path'], record['adopted_from']):
                    source = directory / path
                    self.assertTrue(source.resolve().is_relative_to(directory))
                    self.assertEqual(sha256(source.read_bytes()).hexdigest(), sheet['sha256'])
                self.assertEqual(record['sha256'], sheet['sha256'])

    def test_npc_directories_match_approved_references(self):
        sources = {**MINOR_MOTION_SOURCES, **SUPPORTING_MOTION_SOURCES}
        for root in NPC_DOMAIN_ROOTS:
            self.assertFalse(root.is_symlink())
            directories = [p for p in root.iterdir() if p.is_dir()]
            self.assertTrue(directories, root)
            for directory in directories:
                self.assertFalse(directory.is_symlink())
                # 개명 후에도 기존 에셋 출처는 등록 ID를 사용한다.
                manifest = yaml.safe_load((directory / 'manifest.yaml').read_text(encoding='utf-8'))
                character_id = manifest['character_id']
                self.assertNotIn(character_id, sources)
                sources[character_id] = directory

        self.assertFalse(LEGACY_NPC_ROOT.exists() or LEGACY_NPC_ROOT.is_symlink())
        index = NPC_INDEX.read_text(encoding='utf-8')
        for directory in sources.values():
            self.assertFalse(directory.is_symlink())
            record = (directory / 'README.md').relative_to(BASELINE_SOURCE_ROOT)
            self.assertIn(f']({record.as_posix()})', index)
            self.assertTrue((BASELINE_SOURCE_ROOT / record).is_file())

        for character_id, npc_directory in sources.items():
            with self.subTest(npc=npc_directory.name):
                current_manifest_data = yaml.safe_load((npc_directory / 'manifest.yaml').read_text(encoding='utf-8'))
                self.assertEqual(current_manifest_data['character_id'], character_id)
                current_image_references = []
                if character_id == BATTLE_ONLY_NPC:
                    current_image_references.append(current_manifest_data['combat_side_reference'])
                elif character_id in ILLUSTRATION_ONLY_FIGURES:
                    self.assertEqual(current_manifest_data['reference_scope'], ILLUSTRATION_SCOPE)
                else:
                    motion_inputs = current_manifest_data['field_motion_inputs']
                    current_image_references.append(motion_inputs['idle'])
                    if character_id in RETIRED_WALK_NPCS:
                        self.assertEqual(current_manifest_data['retired_field_walk_source']['status'], 'deleted')
                    if character_id not in RETIRED_WALK_NPCS or 'walk' in motion_inputs:
                        current_image_references.append(motion_inputs['walk'])
                if current_manifest_data.get('reference_scope') != 'field_motion_only':
                    current_image_references.append(current_manifest_data['four_directions_reference'])
                for reference_field_name in ('face_reference', 'field_motion_source'):
                    if current_manifest_data.get(reference_field_name):
                        current_image_references.append(current_manifest_data[reference_field_name])
                for current_reference_data in current_image_references:
                    current_image_path = (npc_directory / current_reference_data['path']).resolve()
                    # 이든의 4방향 전신만 공용이다. 초상화와 동작 입력은 인물 폴더에 둔다.
                    if (character_id == SHARED_MINOR_ACTOR
                            and current_reference_data is current_manifest_data['four_directions_reference']):
                        self.assertIn(current_image_path.parent.parent, EXTRAS_BY_ROLE.values())
                        shared_record = current_image_path.parent / 'manifest.yaml'
                        shared = yaml.safe_load(shared_record.read_text(encoding='utf-8'))
                        self.assertEqual(shared['path'], current_image_path.name)
                        self.assertEqual(shared['sha256'], current_reference_data['sha256'])
                        self.assertEqual(current_manifest_data['field_motion_review']['source_sheet'],
                                         current_reference_data['path'])
                    else:
                        self.assertTrue(current_image_path.is_relative_to(npc_directory))
                    self.assertEqual(sha256(current_image_path.read_bytes()).hexdigest(), current_reference_data['sha256'])

    def test_yuna_registered_sources_resolve_to_supporting_art(self):
        self.assertFalse(YUNA_LEGACY_LINKS.exists() or YUNA_LEGACY_LINKS.is_symlink())
        for name in YUNA_REFERENCED_FILES:
            source = YUNA_SOURCE / name
            self.assertTrue(source.is_file())
            self.assertFalse(source.is_symlink())

    def test_registered_guild_images_and_historical_role_sources(self):
        self.assertFalse(LEGACY_ROLE_ROOT.exists() or LEGACY_ROLE_ROOT.is_symlink())
        for path in (
            'guild-novice/character-guild-novice-four-directions-main.png',
            'guild-novice/character-guild-novice-spear-ready-main.png',
        ):
            source = GUILD_ROOT / path
            self.assertTrue(source.is_file())
            self.assertFalse(source.is_symlink())

        # 검수본과 등록 초상화가 참조하는 파일은 프롤로그 폴더에서 검증한다.
        expected = {
            'prisoner/character-prisoner-four-directions-v1.png': '5d6c636e5802ccb28554e223ef7831d640a2bb9925aa8e80096d1fad676974ff',
            'prisoner/character-prisoner-face-front-square-v1.png': '339d443298bc465a3bc2619619270ea41d4545c1421a927b52135113503765d5',
            'injured-traveler/character-injured-traveler-four-directions-v1.png': '87646313a25375e4ec7f01275c3eb68a6c17ff1addd60d8e53cb1f308690673e',
        }
        for path, digest in expected.items():
            self.assertEqual(sha256((PROLOGUE_ROOT / path).read_bytes()).hexdigest(), digest)

    def test_exclusive_art_stays_in_its_character_directory(self):
        owners = set()
        for root in EXCLUSIVE_ROOTS:
            self.assertFalse(root.is_symlink())
            category = root.name
            directories = [entry for entry in root.iterdir() if entry.is_dir()]
            self.assertTrue(directories)
            for directory in directories:
                with self.subTest(category=category, character=directory.name):
                    self.assertFalse(directory.is_symlink())
                    main = yaml.safe_load((directory / 'manifest.yaml').read_text(encoding='utf-8'))
                    if directory == MINOR_MOTION_SOURCES[SHARED_MINOR_ACTOR]:
                        self.assertEqual(main['artwork_type'], SHARED_ARTWORK)
                        self.assertNotIn('exclusive_to', main)
                        continue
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

    def test_minor_index_links_to_each_exclusive_source_once(self):
        self.assertFalse(RETIRED_MINOR_ALIAS.exists() or RETIRED_MINOR_ALIAS.is_symlink())
        index = MINOR_INDEX.read_text(encoding='utf-8')
        for root in MINOR_ROOTS:
            catalog = root / 'README.md'
            self.assertIn(f']({root.name}/{catalog.name})', index)
            listing = catalog.read_text(encoding='utf-8')
            for record in root.glob('*/manifest.yaml'):
                with self.subTest(character=record.parent.name):
                    data = yaml.safe_load(record.read_text(encoding='utf-8'))
                    # 이든은 동작과 초상화만 일반 단역 폴더에 보관한다.
                    if record.parent == MINOR_MOTION_SOURCES[SHARED_MINOR_ACTOR]:
                        continue
                    link = record.relative_to(root).as_posix()
                    self.assertEqual(listing.count(f']({link})'), 1)
                    self.assertIn(f"| {data['exclusive_to']} |", listing)
                    self.assertNotIn(f"| {data['exclusive_to']} |", index)

    def test_supporting_sources_use_current_paths_without_aliases(self):
        for retired in [RETIRED_SUPPORTING_ALIAS, *(JULIAN_SOURCE / name for name in JULIAN_LEGACY_FILES)]:
            self.assertFalse(retired.exists() or retired.is_symlink(), retired)
        for image in JULIAN_SOURCE.glob('*.png'):
            self.assertFalse(image.is_symlink(), image)

    def test_shared_appearances_resolve_in_flat_npc_storage(self):
        for retired in RETIRED_EXTRAS_ROOTS:
            self.assertFalse(retired.exists() or retired.is_symlink())

        catalog = EXTRAS_CATALOG.read_text(encoding='utf-8')
        appearances = set()
        for role, root in EXTRAS_BY_ROLE.items():
            self.assertFalse(root.is_symlink())
            role_section = catalog.split(f'## {role}\n', 1)[1].split('\n## ', 1)[0]
            directories = [entry for entry in root.iterdir() if entry.is_dir()]
            self.assertTrue(directories, root)
            for directory in directories:
                self.assertNotIn(directory.name, appearances)
                appearances.add(directory.name)
                self.assertFalse(directory.is_symlink())
                self.assert_shared_appearance(directory, role_section)

    def assert_shared_appearance(self, directory, role_section):
        record = directory / 'manifest.yaml'
        with self.subTest(appearance=record.parent.name):
            data = yaml.safe_load(record.read_text(encoding='utf-8'))
            self.assertNotIn('exclusive_to', data)
            image = (record.parent / data['path']).resolve(strict=True)
            self.assertTrue(image.is_relative_to(record.parent))
            self.assertEqual(sha256(image.read_bytes()).hexdigest(), data['sha256'])
            link = image.relative_to(BASELINE_SOURCE_ROOT).as_posix()
            self.assertEqual(role_section.count(f'](../{link})'), 1)

    def test_default_player_sheet_paths(self):
        player_ledger_path = WORKFLOW_REPOSITORY_ROOT / 'ledger/baselines/player-garam.yaml'
        player_sheet_entries = yaml.safe_load(player_ledger_path.read_text(encoding='utf-8'))['sheets']
        self.assertTrue(player_sheet_entries)
        for current_sheet_entry in player_sheet_entries:
            current_sheet_path = (BASELINE_SOURCE_ROOT / current_sheet_entry[0]).resolve()
            self.assertTrue(current_sheet_path.is_relative_to(BASELINE_SOURCE_ROOT / 'player/garam/sprite-sheets'))
            self.assertTrue(current_sheet_path.is_file(), current_sheet_path)
