"""공급 원문 고정, 논리 회차, 이전 저장 요청 호환성을 검증한다."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from generators.image import common_prompts as catalog
from generators.minimax_h3_image.contracts import validate_request, verify_saved_request


class CommonPromptTests(unittest.TestCase):
    request = dict(action='generate', prompt='house', images=[], width=512, height=512, steps=6, seed=42)

    def test_registered_sources_and_glossary_bindings(self):
        for role, revisions in catalog.REVISIONS.items():
            self.assertEqual(len(set(revisions)), len(revisions))
            for item in revisions:
                self.assertEqual(item.role, role)
                self.assertEqual(item.read()['version'], item.supplier_version)
        self.assertEqual(catalog.STYLE.revision, 'r1')
        self.assertEqual(catalog.GLOSSARY_APPEARANCE.revision, 'r1')
        self.assertEqual(catalog.APPEARANCE.revision, 'r2')
        with self.assertRaisesRegex(ValueError, '무결성'):
            replace(catalog.STYLE, digest='0' * 64).read()

    def test_review_and_adoption_keep_supplier_and_history(self):
        style = catalog.STYLE
        with patch.object(catalog, 'ADOPTIONS', {}):
            candidate = validate_request(self.request)
            self.assertEqual(candidate['common_style']['version'], 'r1')
            self.assertEqual(candidate['common_style']['supplier_version'], '1.5.0')
            for changes in (dict(version='v1'), dict(version='v1r1'), dict(version='r2'),
                            dict(supplier_version='1.3.0'), dict(source=catalog.APPEARANCE.source)):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    verify_saved_request(dict(candidate, common_style={**candidate['common_style'], **changes}))
            for history in ((style,), (style, style)):
                catalog.ADOPTIONS[style.role] = history
                confirmed = validate_request(self.request)
                self.assertEqual(confirmed['common_style']['version'], 'main')
                self.assertEqual(confirmed['prompt_sha256'], candidate['prompt_sha256'])
                verify_saved_request(confirmed)
                verify_saved_request(dict(confirmed, common_style={**confirmed['common_style'], 'version':'v1'}))
                verify_saved_request(dict(candidate, common_style={**candidate['common_style'], 'version':'v1-r1'}))
                verify_saved_request(candidate)
