"""버전 선택 시 맵 범위와 미리보기 유효성을 확인한다."""
import unittest
from copy import deepcopy
from unittest.mock import patch
from workflow.domains.map_assets import palette_editor


class PaletteEditorTests(unittest.TestCase):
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
            current_edit_response['revision'] = 9
            with current_test_case.assertRaises(ValueError):
                palette_editor.execute_palette_editor_command(current_apply_request)
            current_save_call.assert_not_called()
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
