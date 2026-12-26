import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import yaml

from workflow.common.story_revision_preview import preview_with_revision


class StoryRevisionPreviewTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = patch.dict(os.environ, SLIME_DIALOGUE_REVISION_ROOT=directory.name)
        environment.start()
        self.addCleanup(environment.stop)
        self.scene = 'CS-GARAM-SC0123'
        owner = 'story.preview.scene-0123'
        self.pictures = {'screens': {'new': 'borrowed'}, 'palette': {'borrowed': {'ref': 'CS-GARAM-EP01/art-003'}}}
        data = {'sceneId': self.scene, 'bindings': {'illustrations': self.pictures}, 'title': '이전 제목'}
        document = {'managementId': owner, 'data': data}
        path = Path(directory.name) / owner / 'CS-GARAM-SC0123-r5.yaml'
        path.parent.mkdir()
        raw = json.dumps(document, ensure_ascii=False, separators=(',', ':')).encode()
        path.write_bytes(raw)
        self.ref = {'sceneId': self.scene, 'revision': 5, 'contentHash': hashlib.sha256(raw).hexdigest()}

    def test_replay_preserves_unsaved_source_and_never_saves_field(self):
        for source in ['sceneId: CS-GARAM-SC0123\ntitle: 수정 중', {'sceneId': self.scene, 'title': '수정 중'}]:
            payload = dict(source=source, previewRevision=self.ref, seekStep='new', inputs=[])

            def render(request):
                self.assertNotIn('previewRevision', request)
                self.assertEqual(request['seekStep'], 'new')
                data = yaml.safe_load(request['source'])
                self.assertEqual(data['title'], '수정 중')
                self.assertEqual(data['field']['bindings']['illustrations'], self.pictures)
                return dict(header={'sceneId': self.scene}, field=data['field'], source=request['source'])

            result = preview_with_revision(payload, render)
            self.assertIsNone(result['field'])
            self.assertNotIn('field', yaml.safe_load(result['source']))
            self.assertIs(payload['source'], source)
            if isinstance(source, str):
                self.assertEqual(result['source'], source)

    def test_invalid_reference_never_falls_back_to_old_pictures(self):
        render = Mock()
        for change in [dict(sceneId='../scene'), dict(revision=True), dict(contentHash='0'*64)]:
            with self.assertRaises(ValueError):
                preview_with_revision(dict(source='x', previewRevision=self.ref | change), render)
        render.assert_not_called()

    def test_plain_requests_and_explicit_fields_keep_their_own_data(self):
        for request in [dict(catalog=True), dict(source={'field': {'bindings': {}}}, previewRevision=self.ref)]:
            self.assertEqual(preview_with_revision(request, dict), {k:v for k,v in request.items() if k!='previewRevision'})
