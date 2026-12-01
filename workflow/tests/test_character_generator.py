"""캐릭터 화면의 공용 화풍 및 공유 생성 계약."""
import unittest


class CharacterGeneratorTest(unittest.TestCase):
    def test_character_page_resolves_to_archive(self):
        from workflow.common.management_catalog import resolve_management_page_path
        row = {'id': 'character-generator', 'uiMode': 'archive'}
        self.assertEqual(resolve_management_page_path(row), '/management/frame/character-generator/')

