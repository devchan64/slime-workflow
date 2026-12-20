"""건물 관리의 DB 세대·입력 계약을 검증한다."""
import unittest
from unittest.mock import patch
from workflow.domains.map_assets.building_editor import load_building_editor_catalog, save_building_editor_anchor
from workflow.common.management_gateway import resolve_management_command


class BuildingEditorTest(unittest.TestCase):
    def test_gradient_settings_accept_legacy_record_and_reject_out_of_range(self):
        from workflow.domains.map_assets.building_editor import validate_building_editor_anchor
        old = dict(anchorX=.5, anchorY=.8, shadowShape='rectangle', shadowScaleX=1, shadowScaleY=1,
                   shadowOffsetColumn=0, shadowOffsetRow=0)
        new = dict(old, shadowGradientStart=.88, shadowLength=0, shadowOpacity=.3)
        request = dict(texture='town-grainstead-communal-granary-v1', generation=1, expected=old, properties=new)
        validate_building_editor_anchor(request)
        for key, value in [('shadowGradientStart', 1.51), ('shadowLength', -1),
                           ('shadowLength', 257), ('shadowOpacity', 1.1), ('shadowOpacity', True)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_building_editor_anchor(dict(request, properties={**new, key:value}))


    def test_new_anchors_use_hundredths_and_unchanged_legacy_axes_are_allowed(self):
        from workflow.domains.map_assets.building_editor import validate_anchor_precision
        expected = {'anchorX': .49522, 'anchorY': .72408}
        validate_anchor_precision({'anchorX': .51, 'anchorY': .72408}, expected)
        validate_anchor_precision({'anchorX': 0, 'anchorY': 16})
        for key in expected:
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_anchor_precision({**expected, key: .375}, expected)
        with self.assertRaises(ValueError):
            validate_anchor_precision(expected)

    def test_disabled_editing_controls_explain_their_state(self):
        import os, subprocess, tempfile
        from pathlib import Path
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'building.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'BuildingEditor.jsx','--bundle','--platform=node','--format=cjs','--external:react','--external:react-dom','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server'),assert=require('node:assert/strict');
              const {BuildingProperties,BuildingRegistration,BuildingAssetList,buildingCatalogError}=require(process.argv[1]);
              assert.match(buildingCatalogError(new Error('SLIME_CONTENT_SERVICE_ORIGIN missing')),/콘텐츠 서비스 주소/);
              assert.equal(buildingCatalogError(new Error('다른 오류')),'다른 오류');
              const building={texture:'house',width:100,height:200,properties:{anchorX:.5,anchorY:1},maps:[]},reason='목록을 다시 확인하세요.';
              const props={busy:true,disabledReason:reason,setBusy:()=>{}};
              const entries=[React.createElement(BuildingProperties,{...props,building,generation:1,onSaved:()=>{},onDirtyChange:()=>{}}),React.createElement(BuildingRegistration,{...props,generation:1,onRegistered:()=>{}}),React.createElement(BuildingAssetList,{assets:[{texture:'house'}],selected:'',disabled:true,disabledReason:reason,onSelect:()=>{},generation:1})];
              for(const entry of entries){const html=server.renderToStaticMarkup(entry),descriptions=[...html.matchAll(/aria-describedby="([^"]+)"/g)];assert.ok(descriptions.some(([,id])=>html.includes('id="'+id+'">'+reason)));assert.match(html,/disabled=""/);}"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})

    def test_size_error_is_exposed_as_boolean_aria_invalid(self):
        import os, subprocess, tempfile
        from pathlib import Path
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'building.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'BuildingEditor.jsx','--bundle','--platform=node','--format=cjs','--external:react','--external:react-dom','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server'),assert=require('node:assert/strict');
              const {BuildingProperties}=require(process.argv[1]);
              const building={texture:'house',width:100,height:200,properties:{anchorX:.5,anchorY:1,displayWidthAdjustment:-125},maps:[{map:'narrow',name:'집',facing:'front',width:1,height:2,contentWidth:1}]};
              const html=server.renderToStaticMarkup(React.createElement(BuildingProperties,{building,generation:1,busy:false,setBusy:()=>{},onSaved:()=>{},onDirtyChange:()=>{}}));
              for(const label of ['가로 크기 보정 (px)','세로 크기 보정 (px)','그림자 길이 (px)']){
                for(const direction of ['감소','증가'])assert.ok(html.includes('aria-label="'+label+' 1px '+direction+'"'));
              }
              assert.match(html,/narrow에서 표시 너비가 0 이하입니다/);
              assert.equal((html.match(/aria-invalid=\"true\"/g)||[]).length,1);
              assert.doesNotMatch(html,/aria-invalid=\"narrow/);
              assert.match(html,/aria-describedby=\"[^\"]+\"/);
              const height=server.renderToStaticMarkup(React.createElement(BuildingProperties,{building:{...building,properties:{...building.properties,displayWidthAdjustment:0,displayHeightAdjustment:-250}},generation:1,busy:false,setBusy:()=>{},onSaved:()=>{},onDirtyChange:()=>{}}));
              assert.match(height,/narrow에서 표시 높이가 0 이하입니다/);
              assert.equal((height.match(/aria-invalid=\"true\"/g)||[]).length,1);
              const mixed=server.renderToStaticMarkup(React.createElement(BuildingProperties,{building:{...building,properties:{...building.properties,anchorX:17}},generation:1,busy:false,setBusy:()=>{},onSaved:()=>{},onDirtyChange:()=>{}}));
              assert.match(mixed,/narrow에서 표시 너비가 0 이하입니다/);assert.match(mixed,/0~16 사이로 입력하세요/);
              const label=mixed.match(/<label for="([^"]+)">앵커 X<[/]label>/);
              assert.ok(label);
              const anchor=mixed.match(new RegExp('<input[^>]*id="'+label[1]+'"[^>]*>'))[0];
              const descriptions=anchor.match(/aria-describedby="([^"]+)"/)[1].split(' ');
              assert.ok(descriptions.some(id=>mixed.includes('<small id="'+id+'">0~16 사이로 입력하세요.')));
              assert.equal((mixed.match(/aria-invalid=\"true\"/g)||[]).length,2);
              const otherAxis=server.renderToStaticMarkup(React.createElement(BuildingProperties,{building:{...building,properties:{...building.properties,displayWidthAdjustment:0.5,displayHeightAdjustment:-250}},generation:1,busy:false,setBusy:()=>{},onSaved:()=>{},onDirtyChange:()=>{}}));
              assert.match(otherAxis,/narrow에서 표시 높이가 0 이하입니다/);assert.equal((otherAxis.match(/aria-invalid=\"true\"/g)||[]).length,2);"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})

    def test_aborted_registration_preparation_never_sends_request(self):
        import subprocess
        import tempfile
        from pathlib import Path
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'building.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'BuildingEditor.jsx','--bundle','--platform=node','--format=cjs','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""(async()=>{const assert=require('node:assert/strict'),{buildingCommand}=require(process.argv[1]);
              let finish,calls=0;Object.defineProperty(globalThis,'crypto',{value:{subtle:{digest:()=>new Promise(resolve=>{finish=resolve;})}},configurable:true});
              globalThis.fetch=()=>{calls++;throw new Error('unexpected request');};
              const controller=new AbortController(),pending=buildingCommand('register',{texture:'test'},{signal:controller.signal});
              controller.abort();finish(new Uint8Array(32).buffer);await assert.rejects(pending,{name:'AbortError'});assert.equal(calls,0);
              globalThis.setTimeout=callback=>setImmediate(callback);globalThis.clearTimeout=handle=>clearImmediate(handle);
              let dispatched=false;const timeout=buildingCommand('register',{texture:'test'},{onDispatch:()=>{dispatched=true;}});
              await assert.rejects(timeout,/준비 시간이 초과/);assert.equal(dispatched,false);assert.equal(calls,0);
            })().catch(error=>{console.error(error);process.exitCode=1;});"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True)

    def test_catalog_ui_rejects_invalid_preview_data(self):
        import subprocess
        import tempfile
        from pathlib import Path
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'building.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'BuildingEditor.jsx','--bundle','--platform=node','--format=cjs','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const assert=require('node:assert/strict'),{validBuildingCatalog:valid,validBuildingChange:change,invalidBuildingSizeFields,buildingPropertiesChanged:changed}=require(process.argv[1]);
              const row={texture:'house',width:100,height:200,properties:{anchorX:.5,anchorY:1},maps:[{map:'town',name:'집',facing:'front',width:1,height:2,contentWidth:1}]};
              const {buildingImageUrl}=require(process.argv[1]);
              const firstBuildingImage={...row,imageSha256:'a'.repeat(64)};
              const nextBuildingImage={...row,imageSha256:'b'.repeat(64)};
              assert.notEqual(buildingImageUrl(firstBuildingImage,1),buildingImageUrl(nextBuildingImage,1));
              assert.equal(buildingImageUrl(firstBuildingImage,1),buildingImageUrl(firstBuildingImage,2));
              assert.notEqual(buildingImageUrl(row,1),buildingImageUrl(row,2));
              assert.equal(valid({generation:1,assets:[row]}),true);
              assert.equal(valid({generation:1,assets:[]}),true);
              assert.equal(valid({generation:1,assets:[row,row]}),false);
              assert.deepEqual(invalidBuildingSizeFields(row,{displayWidthAdjustment:0,displayHeightAdjustment:0}),{width:null,height:null});
              assert.deepEqual(invalidBuildingSizeFields(row,{displayWidthAdjustment:-200,displayHeightAdjustment:0}),{width:'town',height:null});
              assert.deepEqual(invalidBuildingSizeFields(row,{displayWidthAdjustment:0,displayHeightAdjustment:-300}),{width:null,height:'town'});
              const multi={...row,maps:[{...row.maps[0],map:'wide',contentWidth:.5},{...row.maps[0],map:'narrow',contentWidth:1}]};
              assert.deepEqual(invalidBuildingSizeFields(multi,{displayWidthAdjustment:-124,displayHeightAdjustment:0}),{width:null,height:null});
              assert.deepEqual(invalidBuildingSizeFields(multi,{displayWidthAdjustment:-125,displayHeightAdjustment:0}),{width:'narrow',height:null});
              assert.deepEqual(invalidBuildingSizeFields(multi,{displayWidthAdjustment:'-125',displayHeightAdjustment:'0'}),{width:'narrow',height:null});
              assert.deepEqual(invalidBuildingSizeFields(multi,{displayWidthAdjustment:0,displayHeightAdjustment:-249}),{width:null,height:null});
              assert.deepEqual(invalidBuildingSizeFields(multi,{displayWidthAdjustment:0,displayHeightAdjustment:-250}),{width:null,height:'narrow'});
              assert.deepEqual(invalidBuildingSizeFields(multi,{displayWidthAdjustment:0,displayHeightAdjustment:0}),{width:null,height:null});
              const original={anchorX:.5,displayWidthAdjustment:0,shadowShape:'circle'};
              assert.equal(changed(original,{...original,anchorX:'0.50',displayWidthAdjustment:'0.0'}),false);
              assert.equal(changed(original,{...original,displayWidthAdjustment:''}),true);
              assert.equal(changed(original,{...original,anchorX:'0.5',shadowShape:'rectangle'}),true);
              assert.equal(changed(original,{...original,anchorX:'0.5',displayWidthAdjustment:'1'}),true);
              const saved={saved:true,asset:'house',generation:2,properties:{anchorX:.5,anchorY:1}};
              assert.equal(change(saved,'house',1,null,{anchorX:.5,anchorY:1}),true);
              for(const result of [null,{...saved,asset:'other'},{...saved,generation:1},{...saved,properties:{anchorX:2}}])assert.equal(change(result,'house',1,null,{anchorX:.5}),false);
              assert.equal(change({...saved,action:'register'},'house',1,'register'),true);
              assert.equal(change({...saved,action:'retire'},'house',1,'register'),false);
              assert.equal(valid({generation:1,assets:[{...row,maps:[{...row.maps[0],contentWidth:0}]}]}),false);
              assert.equal(valid({generation:1,assets:[{...row,maps:[{...row.maps[0],contentWidth:1.01}]}]}),false);
              assert.equal(valid({generation:1,assets:[{...row,properties:{...row.properties,shadowScaleX:'bad'}}]}),false);"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True)


    def test_registered_ward_tower_is_editable_with_shared_properties(self):
        from pathlib import Path
        current_bundle={'generation':2,'documents':{'field_tiles/index.yaml':{'data':{'includes':{'maps':{}}}},'sprite-display-properties.yaml':{'data':{'ward-tower-v1':{'anchorX':.5,'anchorY':.8203125}}},'city_layouts/index.yaml':{'data':{'includes':{'layouts':{}}}}}}
        current_registry={'assets/buildings/ward-tower-v1.png':{'width':256,'height':256}}
        with patch('workflow.domains.map_assets.building_editor.execute_content_api_request',return_value=current_bundle),patch('workflow.domains.map_assets.building_editor.load_registered_tiles',return_value=(Path('/assets'),current_registry)),patch('workflow.domains.map_assets.building_editor.resolve_registered_asset',return_value=(Path('/assets/ward-tower-v1.png'),{'sha256':'a'*64})):
            current_result=load_building_editor_catalog({})
        self.assertEqual(current_result['assets'][0]['imageSha256'],'a'*64)
        self.assertEqual(current_result['assets'][0]['texture'],'ward-tower-v1')
        self.assertEqual(current_result['assets'][0]['properties']['anchorY'],.8203125)


    def test_same_building_id_only_caches_matching_image_digest(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from http.server import SimpleHTTPRequestHandler
        from fastapi.testclient import TestClient
        from workflow.common.management_asgi import build_management_application

        with tempfile.TemporaryDirectory() as temporary_asset_directory:
            current_asset_root = Path(temporary_asset_directory)
            building_image_path = 'assets/buildings/town-test-v1.png'
            current_image_file = current_asset_root / building_image_path
            current_image_file.parent.mkdir(parents=True)
            current_registry_records = {}
            current_test_app = build_management_application(SimpleHTTPRequestHandler, current_asset_root, current_asset_root/'source.json', 8770, [])
            building_image_url = '/management/assistant/building-image/town-test-v1'
            with patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=(current_asset_root, current_registry_records)), TestClient(current_test_app) as current_test_client:
                previous_image_hash = ''
                for current_image_bytes in (b'first', b'other'):
                    current_image_file.write_bytes(current_image_bytes)
                    current_image_hash = hashlib.sha256(current_image_bytes).hexdigest()
                    current_registry_records[building_image_path] = dict(sha256=current_image_hash, managementId='image.scenery.town-test-v1', version='v1')
                    for current_query_params in ({}, {'sha256': previous_image_hash}, {'sha256': current_image_hash, 'retry': 1}):
                        current_image_response = current_test_client.get(building_image_url, params=current_query_params)
                        self.assertEqual(current_image_response.content, current_image_bytes)
                        self.assertEqual(current_image_response.headers['cache-control'], 'private, max-age=86400' if current_query_params.get('sha256') == current_image_hash else 'no-store')
                    previous_image_hash = current_image_hash

    def test_gateway_routes_building_commands(self):
        self.assertEqual(resolve_management_command('map-assets','building-list',{}),('POST','/map-assets/editor-building-list'))
        self.assertEqual(resolve_management_command('map-assets','building-save',{}),('POST','/map-assets/editor-building-save'))

    def test_save_rejects_invalid_values_before_network(self):
        for values in ({'anchorX':16.1,'anchorY':0.5},{'anchorX':True,'anchorY':0.5},{'anchorX':0.5}):
            with self.subTest(values=values),patch('workflow.domains.map_assets.building_editor.execute_content_api_request') as current_remote:
                with self.assertRaises(ValueError):save_building_editor_anchor({'texture':'town-iseulon-guild-guide-v1','generation':1,'expected':{'anchorX':0.5,'anchorY':1.0},'properties':values})
                current_remote.assert_not_called()

    def test_save_preserves_generation_and_expected(self):
        current_request={'texture':'town-iseulon-guild-guide-v1','generation':12,'expected':{'anchorX':0.5,'anchorY':1.0},'properties':{'anchorX':1.1,'anchorY':1.2}}
        with patch('workflow.domains.map_assets.building_editor.execute_content_api_request',return_value={'saved':True}) as current_remote:
            self.assertTrue(save_building_editor_anchor(current_request)['saved'])
        current_method,current_path,current_payload=current_remote.call_args.args
        self.assertEqual((current_method,current_path),('POST','/internal/v1/content/buildings/town-iseulon-guild-guide-v1/anchor'))
        self.assertEqual(current_payload['expectedGeneration'],12)
        self.assertEqual(current_payload['expected'],current_request['expected'])
        self.assertEqual(current_payload['properties'],current_request['properties'])

    def test_size_adjustment_is_sent_with_anchor(self):
        current_request={'texture':'town-iseulon-guild-guide-v1','generation':12,'expected':{'anchorX':0.5,'anchorY':1.0,'displayWidthAdjustment':0,'displayHeightAdjustment':0},'properties':{'anchorX':0.5,'anchorY':1.0,'displayWidthAdjustment':15,'displayHeightAdjustment':-7}}
        with patch('workflow.domains.map_assets.building_editor.execute_content_api_request',return_value={'saved':True}) as current_remote:
            self.assertTrue(save_building_editor_anchor(current_request)['saved'])
        self.assertEqual(current_remote.call_args.args[2]['properties'],current_request['properties'])

    def test_rejects_partial_and_fractional_size(self):
        for current_size in ({'displayWidthAdjustment':1}, {'displayWidthAdjustment':0.5,'displayHeightAdjustment':0}):
            with self.subTest(current_size=current_size):
                with self.assertRaises(ValueError):
                    save_building_editor_anchor({'texture':'town-iseulon-guild-guide-v1','generation':1,'expected':{'anchorX':0.5,'anchorY':1.0},'properties':{'anchorX':0.5,'anchorY':1.0,**current_size}})

    def test_shared_size_flows_to_map(self):
        from workflow.common.sprite_display_properties import validate_sprite_display_properties, apply_sprite_display_properties
        current_properties={'town-iseulon-guild-guide-v1':{'anchorX':0.5,'anchorY':1.1,'displayWidthAdjustment':15,'displayHeightAdjustment':-7}}
        current_map={'buildings':[{'sprite':{'textureKey':'town-iseulon-guild-guide-v1'}}]}
        validate_sprite_display_properties(current_properties)
        apply_sprite_display_properties(current_map,current_properties)
        self.assertEqual(current_map['buildings'][0]['sprite']['displayWidthAdjustment'],15)
        self.assertEqual(current_map['buildings'][0]['sprite']['displayHeightAdjustment'],-7)

    def test_catalog_rejects_changed_generation(self):
        current_bundle={'generation':1,'documents':{'field_tiles/index.yaml':{'data':{'includes':{'maps':{}}}},'sprite-display-properties.yaml':{'data':{'ward-tower-v1':{'anchorX':.5,'anchorY':.8203125}}},'city_layouts/index.yaml':{'data':{'includes':{'layouts':{'iseulon':'iseulon.yaml'}}}}}}
        with patch('workflow.domains.map_assets.building_editor.execute_content_api_request',side_effect=[current_bundle,{'generation':2}]):
            with self.assertRaisesRegex(ValueError,'조회 중 콘텐츠가 변경'):load_building_editor_catalog({})



if __name__=='__main__':unittest.main()
