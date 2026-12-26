"""버전 선택 시 맵 범위와 미리보기 유효성을 확인한다."""
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from workflow.domains.map_assets import palette_editor


class PaletteEditorTests(unittest.TestCase):
    def test_battle_routes_use_linked_cells_only_after_palette_validation(self):
        from operator import itemgetter
        from slime_engine.battle_routes import battle_routes
        from slime_engine.routes import best_approach
        from slime_engine.targeting import in_attack_range
        from slime_engine.battlefield import explicit_movement_grid

        rock = dict(id='rock', role='obstacle', textureKey='stone', position=dict(column=2, row=0),
                    blockedCells=[[2, 0]])
        field = dict(columns=4, rows=3, terrain=['ggbg', 'gggg', 'gggg'], obstacleLayout='explicit',
                     allySpawns=[[0, 0], [1, 0], [0, 1], [1, 1]],
                     enemySpawns=[[3, 2], [2, 2], [3, 1], [2, 1]], objects=[rock])
        catalog = dict(stone=dict(groundFootprintColumns=2, groundFootprintRows=1))
        with patch('workflow.maintenance.sync_billboard_catalog.load_unique_yaml_document', return_value=dict(data=catalog)), \
                patch('workflow.common.sprite_display_properties.validate_sprite_display_properties', return_value=catalog):
            palette_editor.validate_palette_placement(Path('.'), {}, 'terrain/battlefields/shore.yaml', dict(data=field))

        columns, rows, blocked, heights = explicit_movement_grid(field)
        board = dict(columns=columns, rows=rows, elevations=heights)
        actor = dict(position=dict(column=3, row=1), range=[2, 2])
        routes = list(battle_routes(board, actor, blocked))
        choices = [pos for _, pos, _ in routes]
        self.assertIn(dict(column=3, row=0), choices)
        self.assertNotIn(dict(column=2, row=0), choices)

        # 바위 외형의 오른쪽 칸은 차단 목록에 없으므로 사거리 확보에 사용할 수 있다.
        enemy = dict(id='enemy', position=dict(column=1, row=0))
        self.assertFalse(in_attack_range(actor, actor['position'], enemy))
        plan = best_approach(routes, [enemy], [actor['range']],
                             position=itemgetter('position'), priority=itemgetter('id'))
        self.assertIsNotNone(plan)
        _, _, step, target = plan
        self.assertEqual(step, dict(column=3, row=0))
        self.assertTrue(in_attack_range(actor, step, target))

    def test_explicit_palette_checks_spawn_links_and_replacement_footprint(self):
        path = 'terrain/battlefields/shore.yaml'
        rock = dict(id='rock', role='obstacle', textureKey='stone', position=dict(column=2, row=0),
                    blockedCells=[[2, 0], [3, 0]])
        field = dict(columns=4, rows=3, terrain=['ggbb', 'gggg', 'gggg'], obstacleLayout='explicit',
                     allySpawns=[[0,0],[1,0],[0,1],[1,1]], enemySpawns=[[3,2],[2,2],[3,1],[2,1]], objects=[rock])
        catalog = dict(stone=dict(groundFootprintColumns=2, groundFootprintRows=1))

        def preview(**changes):
            palette_editor.validate_palette_placement(Path('.'), {}, path, dict(data=dict(field, **changes)))

        with patch('workflow.maintenance.sync_billboard_catalog.load_unique_yaml_document', return_value=dict(data=catalog)), \
                patch('workflow.common.sprite_display_properties.validate_sprite_display_properties', return_value=catalog):
            preview()
            with self.assertRaisesRegex(ValueError, '장애물 표시가 없는'):
                preview(objects=[], elevations=['0'])
            with self.assertRaisesRegex(ValueError, '지면 높이'):
                preview(elevations=['0'])
            for changes in (dict(objects=[]), dict(allySpawns=[]),
                            dict(objects=[dict(rock, textureKey='missing')]),
                            dict(objects=[rock, dict(textureKey='stone', position=None)])):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    preview(**changes)
            catalog['stone']['groundFootprintColumns'] = 1
            with self.assertRaisesRegex(ValueError, '점유 범위'):
                preview()
            catalog['stone']['groundFootprintColumns'] = 3
            with self.assertRaisesRegex(ValueError, '필드 밖'):
                preview()

    def test_legacy_battlefield_palette_keeps_server_validation(self):
        palette_editor.validate_palette_placement(Path('.'), {}, 'terrain/battlefields/old.yaml', dict(data={}))

    @patch.object(palette_editor, 'validate_palette_placement', lambda *_: None)
    def test_selected_binding_and_revision(current_test_case):
        current_document_path = 'city_layouts/example.yaml'
        current_map_data = dict(objects=[dict(id='first', textureKey='reed', position=dict(column=1,row=2)),
                                         dict(id='second', textureKey='reed', position=dict(column=3,row=4))])
        current_edit_data = deepcopy(current_map_data)
        for current_object_record, current_alias_name in zip(current_edit_data['objects'], ('plants','other'), strict=True):
            current_object_record.pop('textureKey')
            current_object_record['entryRef'] = current_alias_name + '.reed'
        current_edit_record = dict(bindings=dict(plants=dict(id='lake', version=1), other=dict(id='forest',version=1)),
                                   document=dict(data=current_edit_data))
        current_catalog_record = dict(generation=3, usage={current_document_path:{"plants.reed":[{}]}},
            palettes=[dict(id='lake', kind='billboard', version=1, entries=dict(reed=dict(textureKey='reed'))),
                      dict(id='lake', kind='billboard', version=2, entries=dict(reed=dict(textureKey='tall-reed')))])
        current_edit_response = dict(generation=3, revision=8, paletteDocument=current_edit_record)
        current_ledger_record = ({current_document_path:dict(data=current_map_data)}, {current_document_path:8}, b'')
        current_request_record = dict(id='lake', version=1, generation=3, path=current_document_path, targetVersion=2)

        def read_test_response(current_method_name, current_route_path):
            return deepcopy(current_edit_response if 'map-palette-document?' in current_route_path else current_catalog_record)

        with patch.object(palette_editor,'configured_map_repository',return_value='assets'), \
             patch.object(palette_editor,'execute_content_api_request',side_effect=read_test_response), \
             patch.object(palette_editor,'read_map_ledger',return_value=current_ledger_record), \
             patch.object(palette_editor,'save_published_map_changes') as current_save_call:
            with current_test_case.assertRaisesRegex(ValueError, '레이어'):
                current_catalog_record['palettes'][1]['entries']['reed']['layer'] = 'ground'
                palette_editor.execute_palette_editor_command(dict(current_request_record,action='preview'))
            del current_catalog_record['palettes'][1]['entries']['reed']['layer']
            current_preview_record = palette_editor.execute_palette_editor_command(dict(current_request_record,action='preview'))
            current_test_case.assertEqual([item['id'] for item in current_preview_record['changes']], ['first'])
            current_apply_request = dict(current_request_record,action='apply',token=current_preview_record['token'])
            current_catalog_record['generation'] = 4
            with current_test_case.assertRaisesRegex(ValueError, '팔레트 목록'):
                palette_editor.execute_palette_editor_command(current_apply_request)
            current_catalog_record['generation'] = 3

            current_edit_response['generation'] = 4
            with current_test_case.assertRaisesRegex(ValueError, 'DB 세대'):
                palette_editor.execute_palette_editor_command(current_apply_request)
            current_edit_response['generation'] = 3

            current_edit_response['revision'] = 9
            with current_test_case.assertRaises(ValueError):
                palette_editor.execute_palette_editor_command(current_apply_request)
            # DB와 원장이 함께 갱신돼도 이전 미리보기로는 저장할 수 없다.
            current_ledger_record[1][current_document_path] = 9
            with current_test_case.assertRaisesRegex(ValueError, '변경 내용을 다시 확인'):
                palette_editor.execute_palette_editor_command(current_apply_request)
            current_save_call.assert_not_called()
            current_ledger_record[1][current_document_path] = 8
            current_edit_response['revision'] = 8
            palette_editor.execute_palette_editor_command(current_apply_request)
            current_saved_documents = current_save_call.call_args.args[2]['documents']
            current_test_case.assertEqual([item['path'] for item in current_saved_documents],[current_document_path])
            current_test_case.assertEqual([item['textureKey'] for item in current_saved_documents[0]['document']['data']['objects']],
                                          ['tall-reed','reed'])

    def test_single_placement_preserves_other_references(self):
        runtime = dict(data=dict(objects=[dict(id=str(i), textureKey='reed') for i in range(3)]))
        edit = dict(document=dict(data=dict(objects=[dict(id=str(i), entryRef='plants.reed') for i in range(3)])))
        palette = dict(entries=dict(reed=dict(textureKey='reed'), tall=dict(textureKey='tall-reed')))
        request = dict(reference='plants.reed', index=1, entry='tall')
        result, changes = palette_editor.project_palette_change(edit, runtime, 'plants', palette, request)
        self.assertEqual([item['id'] for item in changes], ['1'])
        self.assertEqual([item['entryRef'] for item in edit['document']['data']['objects']],
                         ['plants.reed', 'plants.tall', 'plants.reed'])
        self.assertEqual(result['data']['objects'][1]['textureKey'], 'tall-reed')
        self.assertEqual(runtime['data']['objects'][1]['textureKey'], 'reed')
        for invalid in (dict(index=3),dict(index=-1),dict(index=True),dict(entry='unknown'),dict(entry='reed')):
            with self.assertRaises(ValueError):
                palette_editor.project_palette_change(deepcopy(edit),runtime,'plants',palette,request | invalid)

    def test_rejects_different_layer(self):
        runtime = dict(data=dict(groundOverrides=[dict(textureKey='soil')]))
        edit = dict(document=dict(data=dict(groundOverrides=[dict(entryRef='land.soil')])))
        palette = dict(entries=dict(soil=dict(layer='ground',textureKey='soil'), edge=dict(layer='cliff',textureKey='edge')))
        with self.assertRaisesRegex(ValueError,'레이어'):
            palette_editor.project_palette_change(edit,runtime,'land',palette,dict(reference='land.soil',index=0,entry='edge'))

    def test_publication_timeout_is_scoped_to_writes(self):
        import json
        from workflow.common.management_transport import gateway_request_timeout
        for action in ('list', 'positions', 'preview', 'register', 'apply'):
            body = json.dumps(dict(service='map-assets', command='palette-editor', payload=dict(action=action))).encode()
            self.assertEqual(gateway_request_timeout('/management/command', body), 95 if action in ('register','apply') else 30)
            self.assertEqual(gateway_request_timeout('/management/health', body), 30)
        self.assertEqual(gateway_request_timeout('/management/command', b'{'), 30)


class PaletteRegistrationTests(unittest.TestCase):
    def setUp(self):
        from workflow.domains.map_assets import map_ledger_save

        self.current_registration_request = dict(
            action='register', generation=7, palette=dict(id='lake', version=2)
        )
        self.current_registration_result = dict(generation=8, created=True)
        self.enterContext(patch.object(palette_editor, 'configured_map_repository', return_value='/fixture'))
        self.submit_palette_request = self.enterContext(
            patch.object(
                palette_editor, 'execute_content_api_request', return_value=self.current_registration_result
            )
        )
        self.read_publication_status = self.enterContext(
            patch.object(map_ledger_save, 'execute_content_api_request')
        )
        self.publish_map_snapshot = self.enterContext(
            patch.object(
                palette_editor,
                'execute_content_snapshot_cycle',
                return_value=dict(generation=8, ledgerSynced=True),
            )
        )

    def publication_status_record(self, pending_transaction_count, generation=8):
        return dict(
            generation=generation,
            tableLedger=dict(
                pending_transactions=pending_transaction_count, published_hash='published', last_error=None
            ),
        )

    def test_register_waits_for_returned_generation_before_snapshot(self):
        self.read_publication_status.side_effect = [
            self.publication_status_record(1),
            self.publication_status_record(0),
        ]
        with patch('workflow.domains.map_assets.map_ledger_save.sleep') as wait_before_retry:
            current_registration_result = palette_editor.execute_palette_editor_command(
                self.current_registration_request
            )
        self.assertEqual(current_registration_result, self.current_registration_result)
        self.submit_palette_request.assert_called_once_with(
            'POST',
            '/internal/v1/content/map-palettes',
            dict(expectedGeneration=7, palette=self.current_registration_request['palette']),
        )
        wait_before_retry.assert_called_once_with(0.25)
        self.publish_map_snapshot.assert_called_once_with(
            None, expected_map_generation=8, expected_map_sources={}
        )

    def test_register_timeout_does_not_retry_writes(self):
        self.read_publication_status.return_value = self.publication_status_record(1)
        with patch('workflow.domains.map_assets.map_ledger_save.monotonic', side_effect=[10, 40]):
            with self.assertRaisesRegex(RuntimeError, '버전 등록 후 원장 발행 대기 시간 초과'):
                palette_editor.execute_palette_editor_command(self.current_registration_request)
        self.submit_palette_request.assert_called_once()
        self.publish_map_snapshot.assert_not_called()
        self.retry_registered_palette()

    def test_retry_after_snapshot_failure_resumes_synchronization(self):
        self.read_publication_status.return_value = self.publication_status_record(0)
        self.publish_map_snapshot.return_value = dict(generation=8, ledgerSynced=False)
        with self.assertRaisesRegex(RuntimeError, '등록된 팔레트의 원장 동기화'):
            palette_editor.execute_palette_editor_command(self.current_registration_request)
        self.submit_palette_request.assert_called_once()
        self.publish_map_snapshot.assert_called_once()
        self.retry_registered_palette()

    def retry_registered_palette(self):
        """동일 요청을 명시적으로 재전송하면 기존 버전의 반환 세대로 다시 동기화한다."""
        original_request = self.submit_palette_request.call_args
        self.submit_palette_request.return_value = dict(generation=8, created=False)
        self.read_publication_status.return_value = self.publication_status_record(0)
        self.publish_map_snapshot.reset_mock()
        self.publish_map_snapshot.return_value = dict(generation=8, ledgerSynced=True)

        result = palette_editor.execute_palette_editor_command(self.current_registration_request)

        self.assertEqual(result, dict(generation=8, created=False))
        self.assertEqual(self.submit_palette_request.call_args_list, [original_request, original_request])
        self.publish_map_snapshot.assert_called_once_with(
            None, expected_map_generation=8, expected_map_sources={}
        )

    def test_generation_conflict_does_not_publish_snapshot(self):
        self.read_publication_status.return_value = self.publication_status_record(0, generation=9)
        with self.assertRaisesRegex(ValueError, '맵 DB 세대'):
            palette_editor.execute_palette_editor_command(self.current_registration_request)
        self.publish_map_snapshot.assert_not_called()

    def test_snapshot_must_confirm_same_generation(self):
        self.read_publication_status.return_value = self.publication_status_record(0)
        for current_snapshot_result in (
            dict(generation=8, ledgerSynced=False),
            dict(generation=9, ledgerSynced=True),
        ):
            self.publish_map_snapshot.return_value = current_snapshot_result
            with self.assertRaisesRegex(RuntimeError, '등록된 팔레트의 원장 동기화'):
                palette_editor.execute_palette_editor_command(self.current_registration_request)

    def test_catalog_queries_do_not_wait_for_publication(self):
        current_map_path = 'city_layouts/example.yaml'
        current_slot_usage = {'plants.grass': [dict(id='first'), dict(id='second')]}
        current_palette_catalog = dict(generation=7, usage={current_map_path: current_slot_usage})
        self.submit_palette_request.return_value = current_palette_catalog
        current_read_request = dict(id='lake', version=1, generation=7, path=current_map_path)
        for current_action_name, expected_query_result in (
            ('list', current_palette_catalog),
            ('usage', {'usage': {current_map_path: {'plants.grass': 2}}}),
            ('positions', {'positions': current_slot_usage}),
        ):
            current_query_result = palette_editor.execute_palette_editor_command(
                dict(current_read_request, action=current_action_name)
            )
            self.assertEqual(current_query_result, expected_query_result)
        self.assertEqual(
            [current_api_call.args[0] for current_api_call in self.submit_palette_request.call_args_list],
            ['GET', 'GET', 'GET'],
        )
        self.read_publication_status.assert_not_called()
        self.publish_map_snapshot.assert_not_called()
