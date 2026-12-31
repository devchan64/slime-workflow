"""배우 원본·등록부·잠금이 순차 발행되는 동안 사본을 소비하지 않는다."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import yaml

from review.actor_inputs import verify_actor_inputs
from workflow.common.review_publication import PublicationChanged


class ActorInputsTests(TestCase):
    def test_wait_for_each_input_and_accept_complete_generation(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, SLIME_ASSETS_ROOT=str(root)))
        ledger = root / 'ledger'
        actor = ledger / 'actors/player-one.yaml'
        actor.parent.mkdir(parents=True)
        actors = {'actors/player-one.yaml': sha256(b'new').hexdigest()}
        tables = {'sprite_profiles': {'count': 1, 'files': {}}, 'map_documents': {}}
        manifest = ledger / 'manifest.yaml'
        manifest.write_text(yaml.safe_dump(dict(actors=actors, tables=tables)))
        lock = root / 'actor-ledger.lock.yaml'
        lock.write_text(yaml.safe_dump(dict(actors=actors, sprite_profiles='old')))
        with self.assertRaisesRegex(PublicationChanged, 'actor-ledger'):
            verify_actor_inputs(root)
        digest = sha256(b'{"count":1,"files":{}}').hexdigest()
        lock.write_text(yaml.safe_dump(dict(actors=actors, sprite_profiles=digest)))
        with self.assertRaisesRegex(PublicationChanged, '파일'):
            verify_actor_inputs(root)
        actor.write_bytes(b'old')
        with self.assertRaisesRegex(PublicationChanged, '원본'):
            verify_actor_inputs(root)
        actor.write_bytes(b'new')
        verify_actor_inputs(root)
        lock.write_text('actors: {}\nactors: {}')
        with self.assertRaises(ValueError):
            verify_actor_inputs(root)
