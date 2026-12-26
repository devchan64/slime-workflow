"""에셋 편집 명령이 파일 대신 검증한 DB revision으로 저장되는지 확인한다."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from workflow.domains.map_assets import database_editor


class DatabaseAssetEditorTests(unittest.TestCase):
    def test_anchor_save_retries_request_without_reloading_changed_revision(self):
        current_property_values=dict(anchorX=0,anchorY=0,groundFootprintColumns=1,groundFootprintRows=1,
            displayHeight=128,billboardBlocksMovement=False,billboardAnchorMode='tile-intersection',
            shadowOffsetColumn=0,shadowOffsetRow=0,shadowScaleX=1,shadowScaleY=1,shadowCoordinateVersion=2,shadowSizeVersion=2)
        current_asset_record={'revision':3,'retired':False,'properties':current_property_values,
            'metadata':{'mapReferences':[{'path':'assets/maps/field_tiles/meadow.yaml'}]}}
        current_request_payload={'map':'meadow','kind':'field','texture':'grass-v1','anchorX':0,'anchorY':-0.2,
            'expected':current_property_values,'requestId':'anchor-test','expectedRevision':3}
        current_saved_requests=[]
        def execute_test_api_request(current_method,current_route,current_payload=None):
            if current_method=='GET':return current_asset_record
            current_saved_requests.append(current_payload)
            if len(current_saved_requests)==1:raise RuntimeError('응답 유실')
            return {'saved':True,'snapshot':'pending'}
        with TemporaryDirectory() as current_directory_name,patch.object(database_editor,'EDITOR_STORAGE_DIRECTORY',Path(current_directory_name)),patch.object(database_editor,'execute_content_api_request',side_effect=execute_test_api_request):
            with self.assertRaisesRegex(RuntimeError,'응답 유실'):
                database_editor.save_database_sprite_anchor(current_request_payload)
            current_asset_record['revision']=4
            self.assertTrue(database_editor.save_database_sprite_anchor(current_request_payload)['saved'])
            self.assertEqual(current_saved_requests[0],current_saved_requests[1])
            with self.assertRaisesRegex(ValueError,'새로고침'):
                database_editor.save_database_sprite_anchor({**current_request_payload,'requestId':'new-attempt'})

    def test_preview_then_save_reuses_exact_database_request(self):
        current_property_values=dict(anchorX=0,anchorY=0,groundFootprintColumns=1,groundFootprintRows=1,
            displayHeight=128,billboardBlocksMovement=False,billboardAnchorMode='tile-intersection',
            shadowOffsetColumn=0,shadowOffsetRow=0,shadowScaleX=1,shadowScaleY=1,shadowCoordinateVersion=2,shadowSizeVersion=2)
        current_request_payload={'revision':json.dumps({'grass-v1':3}),'changes':[{'texture':'grass-v1','values':{'anchorY':-0.2}}]}
        with TemporaryDirectory() as current_directory_name, patch.object(database_editor,'EDITOR_STORAGE_DIRECTORY',Path(current_directory_name)), patch.object(database_editor,'execute_content_api_request') as current_api_mock:
            current_api_mock.return_value={'revision':3,'properties':current_property_values,'metadata':{'mapReferences':[]}}
            current_preview_result=database_editor.preview_database_editor_changes(current_request_payload)
            self.assertIn('전체 게임 통행 검증은 보장하지 않습니다',current_preview_result['note'])
            current_api_mock.return_value={'saved':True,'snapshot':'pending'}
            current_save_payload={**current_request_payload,'token':current_preview_result['token']}
            database_editor.save_database_editor_changes(current_save_payload)
            current_first_request=current_api_mock.call_args
            database_editor.save_database_editor_changes(current_save_payload)
            self.assertEqual(current_first_request,current_api_mock.call_args)
            self.assertEqual(current_first_request.args[2]['changes'][0]['expectedRevision'],3)
            self.assertEqual(current_first_request.args[2]['changes'][0]['properties']['anchorY'],-0.2)

    def test_preview_rejects_changed_revision(self):
        with patch.object(database_editor,'execute_content_api_request',return_value={'revision':4}):
            with self.assertRaisesRegex(ValueError,'변경되었습니다'):
                database_editor.preview_database_editor_changes({'revision':json.dumps({'grass-v1':3}),
                    'changes':[{'texture':'grass-v1','values':{'anchorY':-0.2}}]})

    def test_preview_rejects_empty_noop_and_automatic_placement_changes(self):
        current_property_values=dict(anchorX=0,anchorY=0,groundFootprintColumns=1,groundFootprintRows=1,
            displayHeight=128,billboardBlocksMovement=False,billboardAnchorMode='tile-intersection',
            shadowOffsetColumn=0,shadowOffsetRow=0,shadowScaleX=1,shadowScaleY=1,shadowCoordinateVersion=2,shadowSizeVersion=2)
        with TemporaryDirectory() as current_directory_name, patch.object(database_editor,'EDITOR_STORAGE_DIRECTORY',Path(current_directory_name)), patch.object(database_editor,'execute_content_api_request',return_value={'revision':3,'properties':current_property_values}):
            for current_invalid_values in ({}, {'anchorY':0}, {'billboardPlacementAnchor':'top'}):
                with self.subTest(values=current_invalid_values), self.assertRaises(ValueError):
                    database_editor.preview_database_editor_changes({'revision':json.dumps({'grass-v1':3}),
                        'changes':[{'texture':'grass-v1','values':current_invalid_values}]})
            self.assertEqual(list(Path(current_directory_name).iterdir()),[])

    def test_preview_rejects_non_mapping_change_and_missing_properties(self):
        with patch.object(database_editor,'execute_content_api_request',return_value={'revision':3,'properties':None}):
            for current_invalid_change in ('bad', {'texture':'grass-v1','values':{'anchorY':0}}):
                with self.subTest(change=current_invalid_change), self.assertRaises(ValueError):
                    database_editor.preview_database_editor_changes({'revision':json.dumps({'grass-v1':3}),'changes':[current_invalid_change]})

    def test_preview_reports_database_map_placement_warning(self):
        current_property_values=dict(anchorX=0,anchorY=0,groundFootprintColumns=1,groundFootprintRows=1,
            displayHeight=128,billboardBlocksMovement=False,billboardAnchorMode='tile-intersection',
            shadowOffsetColumn=0,shadowOffsetRow=0,shadowScaleX=1,shadowScaleY=1,shadowCoordinateVersion=2,shadowSizeVersion=2)
        current_asset_record={'revision':3,'properties':current_property_values,'metadata':{'mapReferences':[{'path':'assets/maps/field_tiles/meadow.yaml'}]}}
        current_map_objects=[{'id':'one','kind':'decoration','textureKey':'grass-v1','position':{'column':1,'row':1}},{'id':'two','kind':'decoration','textureKey':'grass-v1','position':{'column':2,'row':1}}]
        current_bundle_record={'documents':{'sprite-display-properties.yaml':{'data':{'grass-v1':current_property_values}},
            'field_tiles/meadow.yaml':{'data':{'objects':current_map_objects}},'terrain/maps/meadow.yaml':{'data':{'elevations':[[0]*5 for current_row_index in range(5)]}}}}
        def execute_test_api_request(current_method_name,current_route_path):
            if 'map-document?' in current_route_path:return {'data':{'includes':{'maps':{'meadow':'meadow.yaml'}}}}
            return current_bundle_record if 'review-bundle' in current_route_path else current_asset_record
        with TemporaryDirectory() as current_directory_name, patch.object(database_editor,'EDITOR_STORAGE_DIRECTORY',Path(current_directory_name)), patch.object(database_editor,'execute_content_api_request',side_effect=execute_test_api_request):
            current_result_record=database_editor.preview_database_editor_changes({'revision':json.dumps({'grass-v1':3}),
                'changes':[{'texture':'grass-v1','values':{'groundFootprintColumns':2}}]})
            self.assertEqual(current_result_record['maps'],['assets/maps/field_tiles/meadow.yaml'])
            self.assertIn('점유 영역 충돌',current_result_record['map_warnings'][0]['message'])
            current_bundle_record['documents']['sprite-display-properties.yaml']['data']['grass-v1']={**current_property_values,'anchorY':1}
            with self.assertRaisesRegex(ValueError,'검수 중 변경'):
                database_editor.preview_database_editor_changes({'revision':json.dumps({'grass-v1':3}),
                    'changes':[{'texture':'grass-v1','values':{'groundFootprintColumns':2}}]})

    def test_preview_rejects_missing_or_invalid_map_references(self):
        for current_metadata_record in ({}, {'mapReferences':[{'path':'../../other.yaml'}]}):
            with self.subTest(metadata=current_metadata_record), self.assertRaises(ValueError):
                database_editor.inspect_database_billboard_maps([{'metadata':current_metadata_record}],[])

    def test_battlefield_review_reports_invalid_obstacle_links_before_save(self):
        rock = dict(id='rock', kind='decoration', textureKey='rock', role='obstacle',
                    position=dict(column=0, row=0))
        catalog = dict(rock=dict(groundFootprintColumns=2, groundFootprintRows=1))

        def warnings(*objects):
            return database_editor.battlefield_placement_warnings(objects, catalog, [[0, 0, 0]])

        for cells in ([], [[1, 0]], [[0, 0], [0, 0]], [[False, 0]], None):
            with self.subTest(cells=cells):
                self.assertIn('차단 좌표', ' '.join(warnings(dict(rock, blockedCells=cells))))
        self.assertEqual(warnings(dict(rock, blockedCells=[[0, 0]])), [])
        first = dict(rock, blockedCells=[[0, 0], [1, 0]])
        second = dict(rock, id='other', position=dict(column=1, row=0), blockedCells=[[1, 0]])
        self.assertIn('다른 장애물', ' '.join(warnings(first, second)))
        self.assertIn('통행 장식', ' '.join(warnings(dict(first, role='scenery'))))

    def test_overlapping_obstacles_still_cover_their_distinct_cells(self):
        rock = dict(kind='decoration', textureKey='rock', role='obstacle')
        first = dict(rock, id='first', position=dict(column=0, row=0), blockedCells=[[0, 0], [1, 0]])
        second = dict(rock, id='second', position=dict(column=1, row=0), blockedCells=[[1, 0], [2, 0]])
        catalog = dict(rock=dict(groundFootprintColumns=2, groundFootprintRows=1))
        warnings = database_editor.battlefield_placement_warnings(
            [first, second], catalog, [[0, 0, 0, 0]], terrain_blocked={(0, 0), (1, 0), (2, 0), (3, 0)},
        )
        self.assertIn('second · 다른 장애물과 차단 좌표가 중복됩니다.', warnings)
        self.assertIn('장애물 표시가 없는 전투필드 차단 칸이 1개 있습니다.', warnings)

    def test_preview_normalizes_legacy_rows_without_changing_source(self):
        from workflow.domains.map_assets.editor import preview_elevations

        source = dict(elevations=['01', [0, '1']])
        self.assertEqual(preview_elevations(source), [[0, 1], [0, 1]])
        self.assertEqual(source['elevations'], ['01', [0, '1']])
        city = dict(columns=2, rows=1, elevations=None)
        self.assertEqual(preview_elevations(city, legacy_flat=True), [[0, 0]])

    def test_explicit_battlefield_checks_real_terrain_before_and_after_edit(self):
        path = 'assets/maps/terrain/battlefields/test-field.yaml'
        assets = [dict(metadata=dict(mapReferences=[dict(path=path)]))]
        props = dict(groundFootprintColumns=1, groundFootprintRows=1)
        rock = dict(id='rock', kind='decoration', textureKey='rock', position=dict(column=0, row=0),
                    role='obstacle', blockedCells=[[0, 0]])
        field = dict(columns=4, rows=3, obstacleLayout='explicit', objects=[rock],
                     allySpawns=[[2, 0], [3, 0], [2, 1], [3, 1]],
                     enemySpawns=[[1, 2], [0, 2], [1, 1], [0, 1]])

        def preview(first_row, **changes):
            terrain = [first_row, 'gggg', 'gggg']
            responses = [
                dict(generation=5), dict(data=dict(includes=dict(battlefields={'test-field': 'battlefields/test-field.yaml'}))),
                dict(data=dict(rock=props)), dict(data=dict(field, terrain=terrain, **changes)), dict(generation=5),
            ]
            with patch.object(database_editor, 'execute_content_api_request', side_effect=responses):
                _, warnings = database_editor.inspect_database_billboard_maps(assets, [])
            return [entry['message'] for entry in warnings]

        tile = dict(position=dict(column=3, row=2), textureKey='grass')
        self.assertEqual(preview('bggg', groundOverrides=[tile]), [])
        for changes, message in (
            (dict(elevations=None), '높이 격자'),
            (dict(elevations=['0000']), '높이 격자'),
            (dict(elevations=['0000', '0000', '000x']), '정수'),
            (dict(groundOverrides=[tile, tile]), '지면 외형 좌표'),
            (dict(groundOverrides=[dict(tile, position=dict(column=4, row=0))]), '지면 외형 좌표'),
            (dict(groundOverrides=[{}], allySpawns=[]), '지면 외형'),
            (dict(allySpawns=[]), 'allySpawns'),
            (dict(enemySpawns=field['enemySpawns'] * 2), '후보 중복'),
            (dict(enemySpawns=field['allySpawns']), '회전 대칭'),
            (dict(bridges=[{}]), '교량'),
        ):
            with self.subTest(change=changes), self.assertRaisesRegex(ValueError, message):
                preview('bggg', **changes)
        with self.assertRaisesRegex(ValueError, '스폰 후보가 차단'):
            preview('bgbg')
        self.assertEqual(preview('bggg'), [])
        self.assertIn('지형과 일치하지 않습니다', preview('gggg')[0])
        self.assertIn('표시가 없는', preview('bbgg')[0])
        rock.update(role='scenery', blockedCells=[])
        self.assertIn('통행 장식', preview('bggg')[0])
        with self.assertRaisesRegex(ValueError, '크기 불일치'):
            preview('g')

    def test_battlefield_review_checks_changed_footprint_and_generation(self):
        current_map_path='assets/maps/terrain/battlefields/test-field.yaml'
        current_asset_records=[{'metadata':{'mapReferences':[{'path':current_map_path}]}}]
        current_original_values=dict(groundFootprintColumns=1,groundFootprintRows=1)
        current_field_document={'data':{'elevations':['000','000'],'objects':[
            dict(id=current_object_id,kind='decoration',textureKey='grass-v1',position=dict(column=current_column_index,row=0))
            for current_column_index,current_object_id in enumerate(('left','right'))]}}
        current_api_responses=[{'generation':5},{'data':{'includes':{'battlefields':{'test-field':'battlefields/test-field.yaml'}}}},
            {'data':{'grass-v1':current_original_values}},current_field_document,{'generation':5}]
        current_preview_changes=[dict(texture='grass-v1',before=current_original_values,after=dict(current_original_values,groundFootprintColumns=2))]
        with patch.object(database_editor,'execute_content_api_request',side_effect=current_api_responses) as current_api_mock:
            current_map_paths,current_map_warnings=database_editor.inspect_database_billboard_maps(current_asset_records,current_preview_changes)
            self.assertEqual(current_map_paths,[current_map_path])
            self.assertIn('점유 영역 충돌',current_map_warnings[0]['message'])
            self.assertIn('terrain%2Fbattlefields%2Ftest-field.yaml',current_api_mock.call_args_list[3].args[1])
        self.assertIn('변경 후 경고',current_map_warnings[0]['message'])
        current_field_document['data']['objects'][1].update(role='obstacle',blockedCells=[[1,0],[2,0]])
        with patch.object(database_editor,'execute_content_api_request',side_effect=current_api_responses):
            _,current_existing_warnings=database_editor.inspect_database_billboard_maps(current_asset_records,[])
        self.assertIn('변경 전과 동일한 경고',current_existing_warnings[0]['message'])
        self.assertIn('차단 칸이 점유 범위',current_existing_warnings[0]['message'])
        with patch.object(database_editor,'execute_content_api_request',side_effect=current_api_responses[:-1]+[{'generation':6}]):
            with self.assertRaisesRegex(ValueError,'전장 검토 중'):
                database_editor.inspect_database_billboard_maps(current_asset_records,current_preview_changes)

    def test_unlisted_map_reports_unchecked_placement(self):
        path='assets/maps/field_tiles/old-field.yaml'
        with patch.object(database_editor,'execute_content_api_request',return_value={'data':{'includes':{'maps':{'meadow':'meadow.yaml'}}}}) as api:
            paths,warnings=database_editor.inspect_database_billboard_maps([{'metadata':{'mapReferences':[{'path':path}]}}],[])
        self.assertEqual(paths,[path])
        self.assertEqual(warnings[0]['map'],path)
        self.assertIn('검사하지 않았습니다',warnings[0]['message'])
        api.assert_called_once()

    def test_city_review_uses_zero_elevation_when_not_declared(self):
        current_property_values=dict(anchorX=0,anchorY=0,groundFootprintColumns=1,groundFootprintRows=1,
            displayHeight=128,billboardBlocksMovement=False,billboardAnchorMode='tile-intersection',
            shadowOffsetColumn=0,shadowOffsetRow=0,shadowScaleX=1,shadowScaleY=1,shadowCoordinateVersion=2,shadowSizeVersion=2)
        current_asset_records=[{'metadata':{'mapReferences':[{'path':'assets/maps/city_layouts/iseulon.yaml'}]}}]
        current_bundle_record={'documents':{'sprite-display-properties.yaml':{'data':{'grass-v1':current_property_values}},
            'city_layouts/iseulon.yaml':{'data':{'columns':4,'rows':4,'objects':[{'id':'one','kind':'decoration','textureKey':'grass-v1','position':{'column':1,'row':1}}]}}}}
        with patch.object(database_editor,'execute_content_api_request',side_effect=[{'data':{'includes':{'layouts':{'iseulon':'iseulon.yaml'}}}},current_bundle_record]):
            current_map_paths,current_map_warnings=database_editor.inspect_database_billboard_maps(current_asset_records,
                [{'texture':'grass-v1','before':current_property_values,'after':{**current_property_values,'displayHeight':130}}])
        self.assertEqual(current_map_paths,['assets/maps/city_layouts/iseulon.yaml'])
        self.assertEqual(current_map_warnings,[])

    def test_preview_does_not_prepare_save_when_map_unavailable(self):
        current_property_values=dict(anchorX=0,anchorY=0,groundFootprintColumns=1,groundFootprintRows=1,
            displayHeight=128,billboardBlocksMovement=False,billboardAnchorMode='tile-intersection',
            shadowOffsetColumn=0,shadowOffsetRow=0,shadowScaleX=1,shadowScaleY=1,shadowCoordinateVersion=2,shadowSizeVersion=2)
        current_asset_record={'revision':3,'properties':current_property_values,'metadata':{'mapReferences':[{'path':'assets/maps/field_tiles/meadow.yaml'}]}}
        with TemporaryDirectory() as current_directory_name, patch.object(database_editor,'EDITOR_STORAGE_DIRECTORY',Path(current_directory_name)), patch.object(database_editor,'execute_content_api_request',side_effect=[current_asset_record,{'data':{'includes':{'maps':{'meadow':'meadow.yaml'}}}},RuntimeError('맵 조회 실패')]):
            with self.assertRaisesRegex(RuntimeError,'맵 조회 실패'):
                database_editor.preview_database_editor_changes({'revision':json.dumps({'grass-v1':3}),
                    'changes':[{'texture':'grass-v1','values':{'anchorY':-0.2}}]})
            self.assertEqual(list(Path(current_directory_name).iterdir()),[])
