"""플레이어와 NPC의 제작 원본 경로를 원장 및 채택 기록과 대조한다."""
from hashlib import sha256
from pathlib import Path
import re
import unittest

import yaml


WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
BASELINE_SOURCE_ROOT = WORKFLOW_REPOSITORY_ROOT / 'baseline'
LEGACY_NPC_ROOT = BASELINE_SOURCE_ROOT / 'npc'
NPC_INDEX = BASELINE_SOURCE_ROOT / 'npc-main.md'
KEY_FIGURES_ROOT = BASELINE_SOURCE_ROOT / 'npc-key-figures'
GUILD_ROOT = BASELINE_SOURCE_ROOT / 'npc-guild'
LEGACY_ROLE_ROOT = BASELINE_SOURCE_ROOT / 'npc-roles'
COMPANION_ROOT = BASELINE_SOURCE_ROOT / 'npc-companions'
TEMPORARY_SHEET_INDEX = BASELINE_SOURCE_ROOT / 'temporary-sheets-main.md'
TEMPORARY_COMPANIONS = {
    'kiran': 'fbc5419070467d6372d938737b201d53adc16ea6d6a30fc6fd6a999f33755ef9',
    'yeoul': '30c73abc544cd11d465e8e5e74b595b1cf916f5c8c56ec5f13143a487b8776cb',
}
PRIVATE_DIRECTORIES = {'review', 'revisions', 'history'}
REVISION_NAME = re.compile(r'(?:^|-)r[0-9]+(?:[.-]|$)')
SHEET_DIRECTORY = 'sprite-sheets'
NPC_DOMAIN_ROOTS = (
    COMPANION_ROOT,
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
EDEN_ID = 'eden'
EDEN_ART = NAMED_MINOR_ROOT / EDEN_ID / 'four-directions'
MIGRATED_MINOR_IDS = {
    EDEN_ID, 'eric', 'nabi', 'olga', 'aldo', 'jack', 'vincent', 'oliver', 'toma', 'greg', 'ren', 'jeff',
}
# 장면 전용 원화와 과거 시안은 역할별 제작 기록에서만 추적한다.
SCENE_RECORDS = {
    EXTRAS_BY_ROLE['주민'] / 'prisoner': 'cs-garam-ep00-prisoner',
    EXTRAS_BY_ROLE['여행자'] / 'injured-traveler': 'cs-garam-ep00-injured-traveler',
    EXTRAS_BY_ROLE['여행자'] / 'witness-four-directions': 'cs-garam-ep02-witness-four-directions',
    EXTRAS_BY_ROLE['담당자'] / 'intake-four-directions': 'cs-garam-ep02-intake-four-directions',
}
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
    EDEN_ID: NAMED_MINOR_ROOT / EDEN_ID,
}


class BaselineSourcePathTests(unittest.TestCase):
    def test_baseline_excludes_private_revisions_even_when_git_ignored(self):
        """생성 직후의 미추적 후보도 잡기 위해 Git 색인과 별개로 검사한다."""
        candidates = [
            path.relative_to(BASELINE_SOURCE_ROOT).as_posix()
            for path in BASELINE_SOURCE_ROOT.rglob('*')
            if REVISION_NAME.search(path.name) or path.name in PRIVATE_DIRECTORIES
        ]
        self.assertEqual(sorted(candidates), [])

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
                self.assertEqual(record['adopted_from'], revision)
                source = directory / record['path']
                self.assertTrue(source.resolve(strict=True).is_relative_to(directory))
                self.assertEqual(sha256(source.read_bytes()).hexdigest(), sheet['sha256'])
                self.assertEqual(record['sha256'], sheet['sha256'])

    def test_temporary_companion_sheets_match_adopted_revisions(self):
        """임시 시트만 등록한 동행자도 채택본과 교체 목록이 모두 있어야 한다."""
        index = TEMPORARY_SHEET_INDEX.read_text(encoding='utf-8')
        for actor in TEMPORARY_COMPANIONS:
            with self.subTest(actor=actor):
                root = COMPANION_ROOT / actor
                sheets = root / SHEET_DIRECTORY
                main = sheets / f'{actor}-idle-down-right-main.png'
                self.assertFalse(sheets.is_symlink())
                self.assertTrue(main.resolve(strict=True).is_relative_to(root))
                self.assertEqual(sha256(main.read_bytes()).hexdigest(), TEMPORARY_COMPANIONS[actor])
                link = main.relative_to(BASELINE_SOURCE_ROOT).as_posix()
                rows = [row for row in index.splitlines() if f']({link})' in row]
                self.assertEqual(len(rows), 1)
                self.assertIn(f'`character.{actor}.idle`', rows[0])

    def test_npc_directories_match_approved_references(self):
        sources = {**MINOR_MOTION_SOURCES, **SUPPORTING_MOTION_SOURCES}
        for root in NPC_DOMAIN_ROOTS:
            self.assertFalse(root.is_symlink())
            directories = [p for p in root.iterdir() if p.is_dir()]
            self.assertTrue(directories, root)
            for directory in directories:
                self.assertFalse(directory.is_symlink())
                if root == COMPANION_ROOT and directory.name in TEMPORARY_COMPANIONS:
                    # 정식 인물 기록이 추가되면 아래의 일반 검증을 그대로 적용한다.
                    if {item.name for item in directory.iterdir()} == {SHEET_DIRECTORY}:
                        continue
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
                    self.assertTrue(current_image_path.is_relative_to(npc_directory))
                    if (character_id == EDEN_ID
                            and current_reference_data is current_manifest_data['four_directions_reference']):
                        art = yaml.safe_load((EDEN_ART / 'manifest.yaml').read_text(encoding='utf-8'))
                        self.assertEqual(current_image_path, EDEN_ART / art['path'])
                        self.assertEqual(art['sha256'], current_reference_data['sha256'])
                        review = current_manifest_data['field_motion_review']
                        self.assertEqual(review['source_sheet'], current_reference_data['path'])
                        self.assertEqual(review['source_sheet_sha256'], art['sha256'])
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

        # 검수본과 등록 초상화가 참조하는 파일은 이관된 역할별 폴더에서 검증한다.
        expected = {
            'npc-extras-villager/prisoner/character-prisoner-four-directions-v1.png': '5d6c636e5802ccb28554e223ef7831d640a2bb9925aa8e80096d1fad676974ff',
            'npc-extras-villager/prisoner/character-prisoner-face-front-square-v1.png': '339d443298bc465a3bc2619619270ea41d4545c1421a927b52135113503765d5',
            'npc-extras-traveler/injured-traveler/character-injured-traveler-four-directions-v1.png': '87646313a25375e4ec7f01275c3eb68a6c17ff1addd60d8e53cb1f308690673e',
        }
        for path, digest in expected.items():
            self.assertEqual(sha256((BASELINE_SOURCE_ROOT / path).read_bytes()).hexdigest(), digest)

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

    def unique_owner_row(self, table, owner):
        rows = [row for row in table.splitlines() if row.startswith(f'| {owner} |')]
        self.assertEqual(len(rows), 1, owner)
        return rows[0]

    def test_minor_index_links_to_each_exclusive_source_once(self):
        self.assertFalse(RETIRED_MINOR_ALIAS.exists() or RETIRED_MINOR_ALIAS.is_symlink())
        index = MINOR_INDEX.read_text(encoding='utf-8')
        # 전체 색인에는 이관 내역만 허용하고 등급별 명부와 같은 인물·원화를 가리키는지 확인한다.
        overview, migration = index.split('## 전용 원화 이관', 1)
        migrated = set()
        for root in MINOR_ROOTS:
            catalog = root / 'README.md'
            self.assertIn(f']({root.name}/{catalog.name})', overview)
            listing = catalog.read_text(encoding='utf-8')
            for record in root.glob('*/manifest.yaml'):
                actor = record.parent.name
                with self.subTest(character=actor):
                    data = yaml.safe_load(record.read_text(encoding='utf-8'))
                    owner = data['exclusive_to']
                    if actor == EDEN_ID:
                        record = EDEN_ART / 'manifest.yaml'
                        data = yaml.safe_load(record.read_text(encoding='utf-8'))
                        self.assertEqual(data['exclusive_to'], owner)
                    link = record.relative_to(root).as_posix()
                    self.assertEqual(listing.count(f']({link})'), 1)
                    listed = self.unique_owner_row(listing, owner)
                    self.assertIn(f']({link})', listed)
                    self.assertNotIn(f'| {owner} |', overview)
                    if actor not in MIGRATED_MINOR_IDS:
                        self.assertNotIn(f'| {owner} |', migration)
                        continue
                    migrated.add(actor)
                    entry = self.unique_owner_row(migration, owner)
                    image = record.parent / data['path']
                    for source in (record, image):
                        self.assertIn(f']({source.relative_to(BASELINE_SOURCE_ROOT).as_posix()})', entry)
                    self.assertIn(f']({image.relative_to(root).as_posix()})', listed)
        self.assertEqual(migrated, MIGRATED_MINOR_IDS)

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

        for directory in SCENE_RECORDS:
            self.assertTrue((directory / 'manifest.yaml').is_file(), directory)

    def assert_shared_appearance(self, directory, role_section):
        record = directory / 'manifest.yaml'
        with self.subTest(appearance=record.parent.name):
            data = yaml.safe_load(record.read_text(encoding='utf-8'))
            self.assertNotIn('exclusive_to', data)
            image = (record.parent / data['path']).resolve(strict=True)
            self.assertTrue(image.is_relative_to(record.parent))
            self.assertEqual(sha256(image.read_bytes()).hexdigest(), data['sha256'])
            link = image.relative_to(BASELINE_SOURCE_ROOT).as_posix()
            if directory in SCENE_RECORDS:
                self.assertEqual(data['reference_id'], SCENE_RECORDS[directory])
                listing = (directory.parent / 'README.md').read_text(encoding='utf-8')
                self.assertEqual(listing.count(f']({directory.name}/manifest.yaml)'), 1)
                self.assertNotIn(f'](../{link})', role_section)
            else:
                self.assertEqual(role_section.count(f'](../{link})'), 1)

    def test_default_player_sheet_paths(self):
        player_ledger_path = WORKFLOW_REPOSITORY_ROOT / 'ledger/baselines/player-garam.yaml'
        player_sheet_entries = yaml.safe_load(player_ledger_path.read_text(encoding='utf-8'))['sheets']
        self.assertTrue(player_sheet_entries)
        for current_sheet_entry in player_sheet_entries:
            current_sheet_path = (BASELINE_SOURCE_ROOT / current_sheet_entry[0]).resolve()
            self.assertTrue(current_sheet_path.is_relative_to(BASELINE_SOURCE_ROOT / 'player/garam/sprite-sheets'))
            self.assertTrue(current_sheet_path.is_file(), current_sheet_path)
