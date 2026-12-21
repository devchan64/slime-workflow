"""게임용 패킹의 셀 보존·누락 거부 계약을 확인한다."""
from pathlib import Path
import tempfile
import json
import hashlib
import unittest
from unittest.mock import patch
from argparse import Namespace
from generators.animation.candidate_revision import reserve_candidate_directory
from workflow.common.animation_revisions import verify_anchor_revision
from generators.animation.review_standing_anchors import build_anchor_review, load_contact_overrides
from workflow.common.animation_review_payload import read_animation_review_payload
from PIL import Image
from generators.animation.pack_walk_sheets import pack_walk_frames


class IsolatedRevisionTests(unittest.TestCase):
    def setUp(self):
        temporary_history_root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict('os.environ', SLIME_ASSETS_ROOT=str(temporary_history_root/'assets')))
        self.enterContext(patch('workflow.common.animation_revisions.ANIMATION_REVIEW_ROOT', temporary_history_root/'review'))


class WalkSheetPackingTests(IsolatedRevisionTests):
    def test_all_cells_preserve_rgba(self):
        with tempfile.TemporaryDirectory() as temporary_root_name:
            temporary_root_path=Path(temporary_root_name)
            source_cell_root=temporary_root_path/'cells'
            source_cell_root.mkdir()
            source_frame_records=[]
            for direction_index_value,direction_key_name in enumerate(('down_left','down_right','up_left','up_right')):
                for frame_index_value in range(8):
                    frame_identifier_value=f'{direction_key_name}.{frame_index_value}'
                    source_cell_image=Image.new('RGBA',(384,384))
                    source_cell_image.putpixel((frame_index_value+1,direction_index_value+1),(direction_index_value*40,frame_index_value*20,180,255))
                    source_cell_path=source_cell_root/(frame_identifier_value+'.png')
                    source_cell_image.save(source_cell_path)
                    source_frame_records.append({'frameId':frame_identifier_value,'anchor':{'x':192,'y':336},'sha256':hashlib.sha256(source_cell_path.read_bytes()).hexdigest()})
            (source_cell_root/'frames.json').write_text(json.dumps({'frames':source_frame_records,'clips':[],'normalization':{'fixture':True}}))
            packed_output_root=temporary_root_path/'packed'
            packed_output_root=pack_walk_frames(source_cell_root,packed_output_root)
            self.assertEqual(packed_output_root.name, 'v1-r1')
            for candidate_metadata_name in ('walk.animation.json', 'source.json'):
                self.assertEqual(json.loads((packed_output_root/candidate_metadata_name).read_text())['version'], 'v1-r1')
            output_frame_records=json.loads((packed_output_root/'walk.animation.json').read_text())['frames']
            self.assertEqual(len(output_frame_records),32)
            for output_frame_record in output_frame_records:
                frame_rectangle_values=output_frame_record['rect']
                packed_sheet_image=Image.open(packed_output_root/output_frame_record['texture'])
                self.assertEqual(packed_sheet_image.size,(1536,1536))
                recovered_cell_image=packed_sheet_image.crop((frame_rectangle_values['x'],frame_rectangle_values['y'],frame_rectangle_values['x']+384,frame_rectangle_values['y']+384))
                source_cell_image=Image.open(source_cell_root/(output_frame_record['frameId']+'.png'))
                self.assertEqual(recovered_cell_image.tobytes(),source_cell_image.tobytes())

    def test_missing_frames_fail(self):
        with tempfile.TemporaryDirectory() as temporary_root_name:
            temporary_root_path=Path(temporary_root_name)
            (temporary_root_path/'frames.json').write_text(json.dumps({'frames':[],'clips':[],'normalization':{}}))
            with self.assertRaisesRegex(ValueError,'중복·누락'):
                pack_walk_frames(temporary_root_path,temporary_root_path/'out')
            self.assertEqual(len(list(temporary_root_path.glob('out/*/*/failed-*/execution.log'))), 1)
            with reserve_candidate_directory(temporary_root_path/'out', 'character.default.white-shirt.walk') as next_output_directory:
                self.assertEqual(next_output_directory.name, 'v1-r1')


class AnimationCandidateTests(IsolatedRevisionTests):
    def test_numeric_revision_survives_confirmation_and_gaps(self):
        with tempfile.TemporaryDirectory() as temporary_root_name:
            review_output_root = Path(temporary_root_name)
            for previous_version_label in ('v1', 'v1-r2', 'v1-r10', 'v1-r100-old'):
                (review_output_root / 'idle' / '2026-01-01_00-00-00' / previous_version_label).mkdir(parents=True)
            with reserve_candidate_directory(review_output_root, 'idle') as current_output_directory:
                self.assertEqual(current_output_directory.name, 'v1-r11')
            with reserve_candidate_directory(review_output_root, 'walk') as current_output_directory:
                self.assertEqual(current_output_directory.name, 'v1-r1')

    def test_anchor_review_round_trip_and_legacy_contacts(self):
        temporary_review_root = Path(__file__).resolve().parents[3] / '.tmp/test'
        temporary_review_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_review_root) as temporary_root_name:
            review_output_root = Path(temporary_root_name)
            initial_contact_points = {}
            for current_direction_name in ('down_left', 'down_right', 'up_left', 'up_right'):
                source_sheet_name = 'standing-' + current_direction_name.replace('_','-') + '.png'
                Image.new('RGBA', (128, 32), 'white').save(review_output_root / source_sheet_name)
                for current_frame_index in range(4):
                    initial_contact_points[f'{current_direction_name}.{current_frame_index}'] = [
                        {'x': 10, 'y': 26}, {'x': 22, 'y': 26}]
            initial_contact_file = review_output_root / 'contacts.json'
            initial_contact_file.write_text(json.dumps(initial_contact_points))
            review_input_options = Namespace(output_dir=review_output_root, sheets_dir=review_output_root,
                contacts_file=initial_contact_file, contacts_format='legacy', coordinate_mode='foot-centers')
            for candidate_version_label in ('v1-r1', 'v1-r2'):
                current_review_path = build_anchor_review(review_input_options)
                self.assertEqual(current_review_path.name, candidate_version_label)
                current_animation_data = json.loads((current_review_path/f'idle-{candidate_version_label}.animation.json').read_text())
                self.assertEqual(current_animation_data['version'], candidate_version_label)
                current_review_payload = read_animation_review_payload((current_review_path/'preview.html').read_text())
                self.assertEqual(current_review_payload['sourceMetadata']['animationVersion'], candidate_version_label)
                review_input_options.contacts_format = 'review'
                review_input_options.contacts_file = current_review_path/f'character-default-standing-{candidate_version_label}-anchor-review.json'
                current_coordinate_data = json.loads(review_input_options.contacts_file.read_text())
                self.assertEqual(current_coordinate_data['source']['animationVersion'], candidate_version_label)
                verify_anchor_revision(current_coordinate_data['source'], current_coordinate_data['frames'])
            current_coordinate_data['source']['animationVersion'] = '4'
            initial_contact_file.write_text(json.dumps(current_coordinate_data))
            self.assertEqual(load_contact_overrides(initial_contact_file, 'foot-centers', 'review', review_output_root), initial_contact_points)
            current_coordinate_data['source']['animationVersion'] = 'v1-r0'
            initial_contact_file.write_text(json.dumps(current_coordinate_data))
            with self.assertRaises(ValueError):
                load_contact_overrides(initial_contact_file, 'foot-centers', 'review', review_output_root)
