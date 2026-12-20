import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import yaml
from workflow.domains.map_assets.anchors import save_map_sprite_anchor

class MapAssetAnchorTests(unittest.TestCase):
    def test_anchor_save_preserves_placement_and_rejects_stale(self):
        with tempfile.TemporaryDirectory() as current_temp_name:
            current_temp_root=Path(current_temp_name)
            current_asset_root=current_temp_root/'slime-assets'
            current_map_path=current_asset_root/'assets/maps/city_layouts/test.yaml'
            current_map_path.parent.mkdir(parents=True)
            current_object_record={'id':'sample','textureKey':'bin','position':{'column':2,'row':3}}
            current_map_path.write_text(yaml.safe_dump({'data':{'objects':[current_object_record]}}))
            current_properties_path=current_asset_root/'assets/maps/sprite-display-properties.yaml'
            current_properties_path.write_text(yaml.safe_dump({'managementId':'map.sprite-display-properties','data':{'bin':{'anchorX':0.5,'anchorY':1,'groundFootprintColumns':1,'groundFootprintRows':1,'displayHeight':64}}}))
            current_properties_hash=hashlib.sha256(current_properties_path.read_bytes()).hexdigest()
            current_map_hash=hashlib.sha256(current_map_path.read_bytes()).hexdigest()
            (current_asset_root/'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version':1,'assets':[{'managementId':'map.sprite-display-properties','version':'v1','path':'assets/maps/sprite-display-properties.yaml','source':{},'sha256':current_properties_hash},{'managementId':'test','version':'v1','path':'assets/maps/city_layouts/test.yaml','source':{},'sha256':current_map_hash}]}))
            current_backend_root=current_temp_root/'slime-server-private';current_backend_root.mkdir()
            (current_backend_root/'map-data.lock.yaml').write_text(yaml.safe_dump({'schema_version':1,'repository':'slime-assets','files':[{'path':'assets/maps/sprite-display-properties.yaml','sha256':current_properties_hash},{'path':'assets/maps/other.yaml','sha256':current_properties_hash}]}))
            current_request_payload={'map':'test','kind':'town','texture':'bin','anchorX':0.6,'anchorY':0.9,'expected':{'anchorX':0.5,'anchorY':1,'groundFootprintColumns':1,'groundFootprintRows':1,'displayHeight':64}}
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_asset_root)}):
                self.assertEqual(save_map_sprite_anchor(current_request_payload)['count'],1)
                current_lock_entries=yaml.safe_load((current_backend_root/'map-data.lock.yaml').read_text())['files']
                self.assertNotEqual(current_lock_entries[0]['sha256'],current_properties_hash)
                self.assertEqual(current_lock_entries[1]['sha256'],current_properties_hash)
                current_saved_record=yaml.safe_load(current_map_path.read_text())['data']['objects'][0]
                self.assertNotIn('displayHeight',current_saved_record)
                self.assertEqual(current_saved_record['position'],current_object_record['position'])
                self.assertNotIn('anchorY',current_saved_record)
                from workflow.common.sprite_display_properties import apply_sprite_display_properties
                current_common_values=yaml.safe_load(current_properties_path.read_text())['data']
                current_other_map={'objects':[dict(current_object_record,id='other')],'buildings':[]}
                apply_sprite_display_properties(current_other_map,current_common_values)
                self.assertEqual(current_other_map['objects'][0]['anchorY'],0.9)
                with self.assertRaises(ValueError):save_map_sprite_anchor(current_request_payload)
                with self.assertRaises(ValueError):save_map_sprite_anchor({**current_request_payload,'anchorX':2})

                current_layout_request={**current_request_payload,'expected':current_common_values['bin'],'layout':{'groundFootprintColumns':2,'groundFootprintRows':1,'displayHeight':140}}
                self.assertEqual(save_map_sprite_anchor(current_layout_request)['count'],1)
                current_layout_data=yaml.safe_load(current_map_path.read_text())['data']
                apply_sprite_display_properties(current_layout_data,yaml.safe_load(current_properties_path.read_text())['data'])
                current_layout_saved=current_layout_data['objects'][0]
                self.assertEqual(current_layout_saved['groundFootprintColumns'],2)
                self.assertEqual(current_layout_saved['displayHeight'],140)
                self.assertEqual(current_layout_saved['position'],current_object_record['position'])

    def test_shared_properties_validate_and_preserve_coordinates(self):
        from workflow.common.sprite_display_properties import apply_sprite_display_properties, validate_sprite_display_properties
        self.assertEqual(validate_sprite_display_properties({'town-iseulon-inn-guide-v1':{'anchorX':0.38,'anchorY':1.02}})['town-iseulon-inn-guide-v1']['anchorY'],1.02)
        with self.assertRaises(ValueError):validate_sprite_display_properties({'town-iseulon-inn-guide-v1':{'anchorX':0.38,'anchorY':16.01}})
        for current_invalid_values in ({'anchorX':float('nan'),'anchorY':1}, {'anchorX':0.5,'anchorY':1,'unexpected':3}, {'anchorX':0.5,'anchorY':1,'groundFootprintColumns':False,'groundFootprintRows':1,'displayHeight':50}):
            with self.assertRaises(ValueError):validate_sprite_display_properties({'sample':current_invalid_values})
        current_property_catalog=validate_sprite_display_properties({'sample':{'anchorX':0.4,'anchorY':0.9,'groundFootprintColumns':2,'groundFootprintRows':1,'displayHeight':80}})
        current_new_map={'objects':[{'textureKey':'sample','position':{'column':7,'row':9}}], 'buildings':[{'sprite':{'textureKey':'sample','width':3}}]}
        apply_sprite_display_properties(current_new_map,current_property_catalog)
        self.assertEqual(current_new_map['objects'][0]['displayHeight'],80)
        self.assertEqual(current_new_map['objects'][0]['position'],{'column':7,'row':9})
        self.assertEqual(current_new_map['buildings'][0]['sprite'],{'textureKey':'sample','width':3,'anchorX':0.4,'anchorY':0.9})

    def test_map_overrides_and_missing_shared_properties_are_rejected(self):
        from workflow.common.sprite_display_properties import apply_sprite_display_properties
        current_shared_catalog={'sample':{'anchorX':0.5,'anchorY':1,'groundFootprintColumns':1,'groundFootprintRows':1,'displayHeight':80}}
        with self.assertRaisesRegex(ValueError,'재정의 금지'):
            apply_sprite_display_properties({'objects':[{'textureKey':'sample','displayHeight':20}]},current_shared_catalog)
        with self.assertRaisesRegex(ValueError,'공용 속성 누락'):
            apply_sprite_display_properties({'objects':[{'textureKey':'missing'}]},current_shared_catalog)
        with self.assertRaisesRegex(ValueError,'타일 배치'):
            apply_sprite_display_properties({'groundOverrides':[{'position':{},'textureKey':'ground','displayHeight':20}]},current_shared_catalog)

    def test_building_anchors_require_shared_source(self):
        from workflow.common.sprite_display_properties import apply_sprite_display_properties
        current_shared_catalog={'building':{'anchorX':0.4,'anchorY':0.95}}
        for current_anchor_field in ('anchorX','anchorY'):
            with self.assertRaisesRegex(ValueError,'건물 앵커 재정의 금지'):
                apply_sprite_display_properties({'buildings':[{'sprite':{'textureKey':'building',current_anchor_field:0.5}}]},current_shared_catalog)
        with self.assertRaisesRegex(ValueError,'건물 공용 속성 누락'):
            apply_sprite_display_properties({'buildings':[{'sprite':{'textureKey':'missing'}}]},current_shared_catalog)
        current_map_record={'buildings':[{'origin':{'column':2,'row':3},'sprite':{'textureKey':'building','contentWidth':0.8}}]}
        apply_sprite_display_properties(current_map_record,current_shared_catalog)
        self.assertEqual(current_map_record['buildings'][0]['sprite'],{'textureKey':'building','contentWidth':0.8,'anchorX':0.4,'anchorY':0.95})
        self.assertEqual(current_map_record['buildings'][0]['origin'],{'column':2,'row':3})

    def test_billboard_placement_blocking_contract(self):
        from workflow.common.sprite_display_properties import validate_sprite_display_properties, apply_sprite_display_properties
        current_base_properties = {'anchorX':0.5,'anchorY':0.9,'groundFootprintColumns':1,'groundFootprintRows':1,'displayHeight':80,'billboardPlacementAnchor':'bottom','billboardBlocksMovement':False}
        from workflow.common.sprite_display_properties import calculate_billboard_blocking_state
        for current_height_value in (79,80,81,160):
            for current_blocking_value in (False,True):
                current_property_values = {**current_base_properties,'displayHeight':current_height_value,'billboardBlocksMovement':current_blocking_value}
                validate_sprite_display_properties({'sample':current_property_values})
                self.assertIs(calculate_billboard_blocking_state(current_property_values),current_blocking_value)
        for current_column_count,current_row_count in ((1,2),(2,1),(2,2)):
            for current_placement_value in ('top','bottom'):
                current_property_values = {**current_base_properties,'groundFootprintColumns':current_column_count,'groundFootprintRows':current_row_count,'billboardPlacementAnchor':current_placement_value}
                validate_sprite_display_properties({'sample':current_property_values})
                self.assertIs(calculate_billboard_blocking_state(current_property_values),False)
        for current_invalid_values in ({'billboardPlacementAnchor':'center'},{'billboardBlocksMovement':0}):
            with self.assertRaises(ValueError):
                validate_sprite_display_properties({'sample':{**current_base_properties,**current_invalid_values}})
        current_map_record = {'objects':[{'textureKey':'sample'}]}
        apply_sprite_display_properties(current_map_record,{'sample':current_base_properties})
        self.assertEqual(current_map_record['objects'][0]['billboardPlacementAnchor'],'bottom')
        self.assertIs(current_map_record['objects'][0]['billboardBlocksMovement'],False)

from workflow.tests.registration_fixture import setUpModule
