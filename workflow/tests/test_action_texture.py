import hashlib
import tempfile
import unittest
from pathlib import Path

import yaml
from PIL import Image

from tools import audit_action_texture as audit


class TextureTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.image = Image.new('RGB', (20, 20))

    def test_reference_region_and_signed_differences(self):
        # 12행부터 15행까지, 첫 구간만 흰색과 검은색을 교차한다.
        for y in (12, 14):
            self.image.paste('white', (4, y, 8, y + 1))
        self.image.paste('white', (0, 0, 20, 12))
        result = audit.measure(self.image)
        self.assertEqual(result['box'], (4, 12, 16, 16))
        self.assertEqual(result['zones'], [255, 0, 0])
        self.assertEqual((result['mean'], result['p95']), (85, 255))

    def test_field_replacement(self):
        images = {Path(name): {} for name in ('one-v1.png', 'one-main.png', 'two-v1.png', 'scene-main.png')}
        actual = {path.name: key for path, _, key in audit.current_images(images)}
        self.assertEqual(actual, {'one-main.png': 'one', 'two-v1.png': 'two', 'scene-main.png': None})

    def test_small_input(self):
        with self.assertRaisesRegex(ValueError, '영역 부족'):
            audit.measure(Image.new('RGB', (2, 2)))

    def test_snapshot_preserves_original_and_checks_metadata(self):
        source = self.root / 'example.png'
        self.image.save(source)
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        for expected, size in [('invalid', (20, 20)), (digest, (10, 10))]:
            with self.assertRaises(ValueError):
                audit.snapshot(source, '표본', self.root, expected, size)
        result = audit.snapshot(source, '표본', self.root, digest, (20, 20))
        source.write_bytes(b'changed')
        self.assertEqual((self.root / result['src']).read_bytes(), data)

    def test_dynamic_catalog_and_missing_entries(self):
        folder = self.root / audit.BATTLE
        folder.mkdir(parents=True)
        catalog = self.root / audit.CATALOG
        catalog.parent.mkdir(parents=True)
        entries = []
        for name in ('one-v1.png', 'two-v1.png', 'scene-main.png'):
            path = folder / name
            entries.append({'path': str(path.relative_to(self.root))})
            catalog.write_text(yaml.safe_dump({'registrations': entries}))
            with self.assertRaisesRegex(ValueError, '파일 누락'):
                audit.registered_images(self.root)
            self.image.save(path)
            self.assertEqual(len(audit.registered_images(self.root)), len(entries))
        self.image.save(folder / 'extra-v1.png')
        with self.assertRaisesRegex(ValueError, '미등록'):
            audit.registered_images(self.root)
        entries.append(entries[0])
        catalog.write_text(yaml.safe_dump({'registrations': entries}))
        with self.assertRaisesRegex(ValueError, '중복'):
            audit.registered_images(self.root)

    def test_template_escapes_catalog_names(self):
        page = audit.render({'name': '</script><strong>이름'})
        self.assertNotIn('</script><strong>', page)
        self.assertNotIn(audit.DATA_SLOT, page)
        self.assertNotIn(audit.STYLE_SLOT, page)
