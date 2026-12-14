import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from workflow.domains.character_animation import sprite_sheet_editor


class MonsterReadyReviewTests(unittest.TestCase):
    def test_candidate_checks_metadata_and_attack_reference(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);candidate=root/'candidates/slime/ready-aligned';candidate.mkdir(parents=True)
            attack=root/'assets/sprites/monsters/registered/slime/attack-v2';attack.mkdir(parents=True)
            Image.new('RGBA',(4,2),'red').save(candidate/'sheet.png');Image.new('RGBA',(4,2),'red').save(attack/'sheet.png')
            (attack/'sheet.animation.json').write_text('{}')
            animation={'sheet':{'width':4,'height':2},'frames':[{}]*8};(candidate/'sheet.animation.json').write_text(json.dumps(animation))
            digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
            review={'sha256':digest(candidate/'sheet.png'),'metadataSha256':digest(candidate/'sheet.animation.json'),'attackReference':str(attack/'sheet.png'),'attackSha256':digest(attack/'sheet.png'),'attackMetadataSha256':digest(attack/'sheet.animation.json')}
            (candidate/'review.json').write_text(json.dumps(review));registry={str(p.relative_to(root)):{'sha256':digest(p)} for p in [attack/'sheet.png',attack/'sheet.animation.json']}
            with patch.object(sprite_sheet_editor,'MONSTER_READY_REVIEW_ROOT',root/'candidates'),patch('workflow.common.map_tile_assets.load_registered_tiles',return_value=(root,registry)):
                self.assertEqual(len(sprite_sheet_editor.read_monster_ready_review_candidate('slime')['animation']['frames']),8)
                with self.assertRaises(ValueError):sprite_sheet_editor.read_monster_ready_review_candidate('../slime')
                (candidate/'sheet.animation.json').write_text('{}')
                with self.assertRaisesRegex(ValueError,'메타데이터'):sprite_sheet_editor.read_monster_ready_review_candidate('slime')
                (candidate/'sheet.animation.json').write_text(json.dumps(animation))
                (attack/'sheet.animation.json').write_text('{"changed":true}')
                with self.assertRaisesRegex(ValueError,'공격 기준'):sprite_sheet_editor.read_monster_ready_review_candidate('slime')
