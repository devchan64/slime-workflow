import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from workflow import serve, build_frontend_review as builder
from workflow.common.management_transport import gateway_request_timeout
from workflow.domains.character_animation import sprite_sheet_editor as editor
from workflow.domains.character_animation.sheet_update_receipts import execute_update


class RecoveryTests(unittest.TestCase):
    def test_receipt_only_after_success(self):
        request = dict(path='sheet.png', requestId='a'*32)
        query = dict(request, statusOnly=True)
        with tempfile.TemporaryDirectory() as root, patch.object(editor, 'SPRITE_SHEET_JOB_ROOT', Path(root)), \
                patch.object(editor, 'update_registered_sprite_sheet') as save:
            self.assertEqual(execute_update(query)['status'], 'unknown')
            def commit(payload):
                self.assertEqual(execute_update(query)['status'], 'pending')
                return dict(path=payload['path'], id='done')
            save.side_effect = commit
            result = execute_update(dict(request, confirm=True))
            self.assertEqual(execute_update(query), result)
            for invalid in (request, dict(query, path='other'), dict(query, requestId='../x'),
                            dict(query, confirm=True)):
                with self.assertRaises(ValueError):
                    execute_update(invalid)
            save.assert_called_once_with(dict(path='sheet.png', confirm=True))
            save.side_effect = ValueError('stale')
            with self.assertRaisesRegex(ValueError, 'stale'):
                execute_update(dict(request, requestId='b'*32))
            self.assertEqual(execute_update(dict(query, requestId='b'*32))['status'], 'unconfirmed')

    def test_large_image_proxy(self):
        for name, timeout in [('sheet-update',95),('sheet-image',30)]:
            body = json.dumps(dict(service='character-animation',command=name,payload={'image':'x'*1100000})).encode()
            self.assertEqual(gateway_request_timeout('/management/command', body),timeout)

    def test_live_build(self):
        with tempfile.TemporaryDirectory() as root:
            prepared = Path(root)/'prepared.json'
            prepared.touch()
            args = SimpleNamespace(frontend_repo=root, ui_bundle=None, gateway_url=serve.DEFAULT_GATEWAY_ADDRESS)
            with patch.object(serve.subprocess,'run') as build:
                self.assertTrue(serve.refresh_live_review(args,[str(Path(root)/'src/a.yaml')],prepared))
                self.assertFalse(serve.refresh_live_review(args,[serve.__file__],prepared))
                build.assert_called_once()
                self.assertEqual(build.call_args.kwargs['env']['SLIME_REVIEW_BUILD_ONLY'],'1')
                serve.parse_review_arguments(build.call_args.args[0][2:])

    def test_rollback_during_publish(self):
        with tempfile.TemporaryDirectory() as root:
            staged, live = Path(root)/'new', Path(root)/'live'
            for folder in (live,staged):
                folder.mkdir()
                (folder/'animation-1').mkdir()
                for name in ('preview.html','manager-source.json','animation-1/file'):
                    (folder/name).write_text(folder.name)
            (live/'history').write_text('keep')
            replace = Path.replace
            def fail_once(path,target):
                if path == staged/'manager-source.json':
                    raise OSError('publish')
                return replace(path,target)
            with patch.object(Path,'replace',fail_once), self.assertRaises(OSError):
                builder.publish_review(staged,live)
            for name in ('preview.html','manager-source.json','animation-1/file'):
                self.assertEqual((live/name).read_text(),'live')
            self.assertEqual((live/'history').read_text(),'keep')
