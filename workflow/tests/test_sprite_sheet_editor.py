"""격리된 이미지로 크롭·공통 앵커 출력과 명령 계약을 검증한다."""
import base64
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PIL import Image
from workflow.common.management_gateway import execute_management_command, resolve_management_command
from workflow.domains.character_animation import sprite_sheet_editor


class SpriteSheetEditorTests(unittest.TestCase):
    def test_large_baseline_coordinates_preserve_png_and_require_same_layout(self):
        rects = [dict(x=i%8*1024,y=i//8*1024,width=1024,height=1024) for i in range(73)]
        loaded = dict(layout=dict(columns=8),animation=dict(sha256='original',frames=[
            dict(rect=r,anchor=dict(x=296,y=973)) for r in rects]))
        payload = dict(image='original',columns=8,fps=24,sourceFrames=[list(r.values()) for r in rects],
                       frames=[dict(**r,anchorX=357,anchorY=956) for r in rects])
        update = sprite_sheet_editor.baseline_coordinate_update
        result = update(payload,loaded)
        self.assertEqual(result['sha256'],'original')
        self.assertEqual(result['frames'][64]['anchor'],dict(x=357,y=956))
        self.assertEqual(loaded['animation']['frames'][64]['anchor']['x'],296)
        self.assertIsNone(update(dict(payload,columns=4),loaded))
        payload['frames'][64]['x'] += 1
        self.assertIsNone(update(payload,loaded))

    def test_optimization_uses_common_crop_and_preserves_relative_motion(self):
        image=Image.new('RGBA',(40,20))
        for x in range(3,9):
            for y in range(4,16): image.putpixel((x,y),(255,0,0,255))
        for x in range(25,33):
            for y in range(2,18): image.putpixel((x,y),(0,0,255,255))
        out=BytesIO(); image.save(out,format='PNG')
        frames=[{'x':x,'y':0,'width':20,'height':20,'anchorX':10,'anchorY':18} for x in (0,20)]
        payload={'image':base64.b64encode(out.getvalue()).decode(),'frames':frames,'columns':2,'optimize':{'basis':'height','size':256,'padding':2}}
        with TemporaryDirectory() as directory, patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',Path(directory)):
            result=sprite_sheet_editor.execute_sprite_sheet_export(payload)
        coords=result['coordinates']['frames']; self.assertEqual(coords[0]['rect']['height'],20)
        self.assertEqual(coords[0]['anchor'],coords[1]['anchor'])
        with Image.open(BytesIO(base64.b64decode(result['image']))) as sheet:
            self.assertEqual(sheet.getpixel((0,0))[3],0)
            self.assertEqual(sheet.getpixel((2,4))[3],255)
            self.assertEqual(sheet.getpixel((coords[1]['rect']['x']+4,2))[3],255)
        large=Image.new('RGBA',(400,733)); large.paste((1,2,3,255),(30,0,350,733))
        for basis in ('height','width','longest'):
            candidate=[{'rect':{'x':0,'y':0,'width':400,'height':733},'anchor':{'x':200,'y':700}}]
            _, resized, _=sprite_sheet_editor.optimize_sprite_sheet(large,candidate,1,{'basis':basis,'size':256,'padding':2})
            rect=resized[0]['rect']
            self.assertLessEqual(rect['height'] if basis=='height' else rect['width'] if basis=='width' else max(rect['width'],rect['height']),256)
        payload['optimize']['size']=300
        with self.assertRaises(ValueError): sprite_sheet_editor.execute_sprite_sheet_export(payload)

    def test_monster_height_limits_include_padding(self):
        image = Image.new('RGBA', (300, 600))
        image.paste('red', (10, 10, 290, 590))
        for size in (128, 256, 384, 512):
            with self.subTest(size=size):
                frames = [dict(rect=dict(x=0, y=0, width=300, height=600), anchor=dict(x=150, y=590))]
                result, frames, _ = sprite_sheet_editor.optimize_sprite_sheet(
                    image, frames, 1, dict(basis='height', size=size, padding=2))
                self.assertEqual(result.height, size)
                self.assertEqual(result.getbbox()[1::2], (2, size-2))
                self.assertEqual(frames[0]['anchor']['y'], size-2)

    def test_outside_anchor_exports_and_aligns_without_clipping(self):
        current_stream=BytesIO();Image.new('RGBA',(2,2),'red').save(current_stream,format='PNG')
        current_payload={'image':base64.b64encode(current_stream.getvalue()).decode(),'frames':[{'x':0,'y':0,'width':2,'height':2,'anchorX':-3,'anchorY':5}],'columns':1}
        with TemporaryDirectory() as current_directory, patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',Path(current_directory)):
            current_plain=execute_management_command('character-animation','sheet-export',current_payload)
            self.assertEqual(current_plain['coordinates']['frames'][0]['anchor'],{'x':-3,'y':5})
            current_aligned=execute_management_command('character-animation','sheet-export',{**current_payload,'alignAnchors':True})
            self.assertEqual(current_aligned['coordinates']['frames'][0]['anchor'],{'x':0,'y':5})
            with Image.open(BytesIO(base64.b64decode(current_aligned['image']))) as current_image:
                self.assertEqual(current_image.size,(5,5))
                self.assertEqual(current_image.getpixel((3,0)),(255,0,0,255))
            current_gif=execute_management_command('character-animation','sheet-gif',{**current_payload,'fps':6})
            with Image.open(BytesIO(base64.b64decode(current_gif['gif']))) as current_image:
                self.assertEqual(current_image.size,(5,5))

    def test_anchor_aligned_sheet_preserves_pixels_and_common_anchor(self):
        current_source_image=Image.new('RGBA',(8,4))
        current_source_image.putpixel((1,1),(255,0,0,255))
        current_source_image.putpixel((6,2),(0,255,0,255))
        current_stream=BytesIO();current_source_image.save(current_stream,format='PNG')
        current_payload={'image':base64.b64encode(current_stream.getvalue()).decode(),'frames':[{'x':0,'y':0,'width':4,'height':4,'anchorX':1,'anchorY':1},{'x':4,'y':0,'width':4,'height':4,'anchorX':2,'anchorY':2}],'columns':2,'alignAnchors':True}
        with TemporaryDirectory() as current_directory_name, patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',Path(current_directory_name)):
            current_result=execute_management_command('character-animation','sheet-export',{**current_payload,'fps':12})
            self.assertEqual(current_result['coordinates']['fps'],12)
            current_image=Image.open(BytesIO(base64.b64decode(current_result['image'])))
            self.assertEqual(current_image.size,(10,5))
            self.assertEqual(current_image.getpixel((2,2)),(255,0,0,255))
            self.assertEqual(current_image.getpixel((7,2)),(0,255,0,255))
            self.assertEqual([current_frame['anchor'] for current_frame in current_result['coordinates']['frames']],[{'x':2,'y':2}]*2)
            current_payload['frames'][0]['anchorX']=1.5
            with self.assertRaisesRegex(ValueError,'정수 픽셀'):
                execute_management_command('character-animation','sheet-export',current_payload)

    def test_gif_gateway_aligns_anchors_and_rejects_invalid_fps(self):
        current_source_image=Image.new('RGB',(8,4),'white')
        current_source_image.putpixel((1,1),(255,0,0))
        current_source_image.putpixel((6,2),(0,0,255))
        current_image_stream=BytesIO();current_source_image.save(current_image_stream,format='PNG')
        current_request_record={'image':base64.b64encode(current_image_stream.getvalue()).decode(),'frames':[{'x':0,'y':0,'width':4,'height':4,'anchorX':1,'anchorY':1},{'x':4,'y':0,'width':4,'height':4,'anchorX':2,'anchorY':2}],'columns':2,'fps':4}
        self.assertEqual(resolve_management_command('character-animation','sheet-gif',current_request_record),('POST','/character-animation/sheet/gif'))
        with TemporaryDirectory() as current_directory_name, patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',Path(current_directory_name)):
            current_result_record=execute_management_command('character-animation','sheet-gif',current_request_record)
            with Image.open(BytesIO(base64.b64decode(current_result_record['gif']))) as current_gif_image:
                self.assertEqual(current_gif_image.n_frames,2)
                self.assertEqual(current_gif_image.info['duration'],250)
                current_gif_image.seek(0);self.assertEqual(current_gif_image.convert('RGB').getpixel((2,2)),(255,0,0))
                current_gif_image.seek(1);self.assertEqual(current_gif_image.convert('RGB').getpixel((2,2)),(0,0,255))
            current_request_record['fps']=0
            with self.assertRaises(ValueError):execute_management_command('character-animation','sheet-gif',current_request_record)

    def test_local_sheet_grid_and_replacement_confirmation(self):
        import os,subprocess
        gui=Path(__file__).resolve().parents[2]/'gui'
        with TemporaryDirectory() as directory:
            bundle=Path(directory)/'sprite.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'SpriteSheetEditor.jsx','--bundle','--platform=node','--format=cjs','--loader:.yaml=text','--external:react','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server');const {FrameTargets,gridEdges,LocalSheetReplaceConfirmation,GridReplaceConfirmation,SheetSourceChangeConfirmation}=require(process.argv[1]);
              for(const [size,count] of [[17,4],[13,3]]){const edges=gridEdges(size,count), widths=edges.slice(1).map((x,i)=>x-edges[i]);if(edges[0]!==0 || edges.at(-1)!==size || Math.max(...widths)-Math.min(...widths)>1)throw Error(JSON.stringify(edges));}
              for(const count of [8,16,17]){
                const selection=count>16?[1,17]:[1,3];
                const targets=server.renderToStaticMarkup(React.createElement(FrameTargets,{count,selection,helpId:'target-help'}));
                if((targets.match(/type="checkbox"/g)||[]).length!==Math.min(count,16)
                  || !targets.includes('2 / '+count+'개 선택') || !targets.includes('ui-option-grid')
                  || targets.includes('다음 대상 페이지')!==(count>16))throw Error(targets);
              }
              const markup=server.renderToStaticMarkup(React.createElement(LocalSheetReplaceConfirmation,{name:'new.png'}));
              if(!markup.includes('new.png') || !markup.includes('편집 내용이 사라집니다') || !markup.includes('>편집 버리고 파일 열기<') || !markup.includes('>편집 유지<'))throw Error(markup);
              const grid=server.renderToStaticMarkup(React.createElement(GridReplaceConfirmation,{dimensions:'4x3'}));
              if(!grid.includes('4x3') || !grid.includes('편집 내용이 사라집니다') || !grid.includes('>편집 버리고 다시 나누기<') || !grid.includes('>편집 유지<'))throw Error(grid);
              const change=server.renderToStaticMarkup(React.createElement(SheetSourceChangeConfirmation,{change:{kind:'select',path:'new/sheet.png'}}));
              if(!change.includes('new/sheet.png') || !change.includes('>편집 버리고 시트 열기<') || !change.includes('>편집 유지<'))throw Error(change);"""
            subprocess.run(['node','-e',script,str(bundle)],cwd=gui,check=True,capture_output=True,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})

    def test_export_aligns_crops_and_preserves_source(self):
        current_source_image=Image.new('RGBA',(8,4))
        current_source_image.putpixel((1,1),(255,0,0,255))
        current_source_image.putpixel((6,2),(0,255,0,255))
        current_source_stream=BytesIO();current_source_image.save(current_source_stream,format='PNG')
        current_image_bytes=current_source_stream.getvalue()
        current_payload={'image':base64.b64encode(current_image_bytes).decode(),'frames':[{'x':0,'y':0,'width':4,'height':4,'anchorX':1,'anchorY':1},{'x':4,'y':0,'width':3,'height':3,'anchorX':2.25,'anchorY':2.75}],'columns':2}
        self.assertEqual(resolve_management_command('character-animation','sheet-export',current_payload),('POST','/character-animation/sheet/export'))
        with TemporaryDirectory() as current_directory_name, patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',Path(current_directory_name)):
            current_result=execute_management_command('character-animation','sheet-export',current_payload)
            current_job_path=Path(current_directory_name)/current_result['id'][:19]/current_result['id']
            self.assertEqual((current_job_path/'source.png').read_bytes(),current_image_bytes)
            current_output_image=Image.open(BytesIO(base64.b64decode(current_result['image'])))
            self.assertEqual(current_output_image.size,(7,4))
            self.assertEqual(current_output_image.getpixel((1,1)),(255,0,0,255))
            self.assertEqual(current_output_image.getpixel((6,2)),(0,255,0,255))
            self.assertEqual(current_result['coordinates']['frames'][1]['anchor'],{'x':2.25,'y':2.75})
            self.assertEqual(current_result['coordinates']['frames'][1]['rect'],{'x':4,'y':0,'width':3,'height':3})
            self.assertTrue((current_job_path/'coordinates.json').is_file())
            current_payload['frames'][0]['anchorX']=-5
            current_outside=execute_management_command('character-animation','sheet-export',current_payload)
            self.assertEqual(current_outside['coordinates']['frames'][0]['anchor']['x'],-5)
            current_payload['frames'][0]['anchorX']=float('inf')
            with self.assertRaises(ValueError):execute_management_command('character-animation','sheet-export',current_payload)

    def test_expanded_frames_pad_transparently_without_neighbor_pixels(self):
        current_source_image=Image.new('RGBA',(8,4),(0,255,0,255))
        current_source_image.paste((255,0,0,255),(0,0,4,4))
        current_image_stream=BytesIO()
        current_source_image.save(current_image_stream,format='PNG')
        current_request_record={'image':base64.b64encode(current_image_stream.getvalue()).decode(),'frames':[{'x':-2,'y':-1,'width':8,'height':6,'anchorX':4,'anchorY':4}],'columns':1,'sourceFrames':[[0,0,4,4]]}
        with TemporaryDirectory() as current_directory_name, patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',Path(current_directory_name)):
            current_result_record=execute_management_command('character-animation','sheet-export',current_request_record)
            with Image.open(BytesIO(base64.b64decode(current_result_record['image']))) as current_output_image:
                self.assertEqual(current_output_image.size,(8,6))
                self.assertEqual(current_output_image.getpixel((0,0)),(0,0,0,0))
                self.assertEqual(current_output_image.getpixel((2,1)),(255,0,0,255))
                self.assertEqual(current_output_image.getpixel((6,1)),(0,0,0,0))
            current_request_record['sourceFrames']=[[0,0,9,4]]
            with self.assertRaises(ValueError):
                execute_management_command('character-animation','sheet-export',current_request_record)

    def test_registered_update_preserves_clips_and_rejects_stale_input(self):
        import json
        import hashlib
        import yaml
        import os
        from workflow.common.map_tile_assets import load_registered_tiles
        with TemporaryDirectory() as current_directory_name:
            current_root_path=Path(current_directory_name)
            current_asset_root=current_root_path/'slime-assets';current_frontend_root=current_root_path/'slime-frontend'
            current_sprite_directory=current_asset_root/'assets/characters/garam/animations/test'
            current_sprite_directory.mkdir(parents=True);current_frontend_root.mkdir()
            current_image_path=current_sprite_directory/'sheet.png'
            Image.new('RGBA',(4,4),(10,20,30,255)).save(current_image_path)
            current_metadata_path=current_sprite_directory/'sheet.animation.json'
            current_metadata_record={'version':'v1','sheet':{'width':4,'height':4},'frames':[{'frameId':'idle.0','rect':{'x':0,'y':0,'width':4,'height':4},'anchor':{'x':1,'y':1}}],'clips':[{'clipId':'idle','frames':['idle.0']}]}
            current_metadata_path.write_text(json.dumps(current_metadata_record))
            current_records=[{'managementId':current_file_path.name,'version':'v1','path':current_file_path.relative_to(current_asset_root).as_posix(),'sha256':hashlib.sha256(current_file_path.read_bytes()).hexdigest(),'source':{}} for current_file_path in (current_image_path,current_metadata_path)]
            (current_asset_root/'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version':1,'assets':current_records}))
            (current_frontend_root/'sprite-assets.lock.yaml').write_text(yaml.safe_dump({'files':[{'path':current_record['path'],'source_path':current_record['path'],'sha256':current_record['sha256']} for current_record in current_records]}))
            current_payload={'image':base64.b64encode(current_image_path.read_bytes()).decode(),'frames':[{'x':1,'y':1,'width':2,'height':2,'anchorX':0,'anchorY':0}],'columns':1}
            current_request={'path':current_records[0]['path'],'metadataSha256':current_records[1]['sha256'],'payload':current_payload,'confirm':True,'markers':[{'clipId':'idle','frameIndex':0,'type':'hit'}]}
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_asset_root)}),patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',current_root_path/'jobs'):
                saved=execute_management_command('character-animation','sheet-update',dict(current_request,requestId='c'*32))
                receipt=execute_management_command('character-animation','sheet-update',
                    {'requestId':'c'*32,'path':current_request['path'],'statusOnly':True})
                self.assertEqual(receipt,saved)
                self.assertEqual(saved['metadataSha256'],hashlib.sha256(current_metadata_path.read_bytes()).hexdigest())
                current_updated_metadata=json.loads(current_metadata_path.read_text())
                self.assertEqual(current_updated_metadata['version'], 'v1')
                updated_registry_document = yaml.safe_load((current_asset_root/'registration-fixture.yaml').read_text())
                self.assertEqual({entry['version'] for entry in updated_registry_document['assets']}, {'v1'})
                self.assertEqual(current_updated_metadata['clips'],current_metadata_record['clips'])
                self.assertEqual(current_updated_metadata['markers'],current_request['markers'])
                reloaded=execute_management_command('character-animation','sheet-image',{'path':current_request['path']})
                self.assertEqual(reloaded['animation']['markers'],current_request['markers'])
                self.assertEqual(current_updated_metadata['frames'][0]['frameId'],'idle.0')
                self.assertEqual(current_updated_metadata['sheet'],{'width':2,'height':2})
                with Image.open(current_image_path) as updated_image:
                    self.assertEqual(updated_image.size, (2, 2))
                _,current_updated_registry=load_registered_tiles()
                current_lock_records=yaml.safe_load((current_frontend_root/'sprite-assets.lock.yaml').read_text())['files']
                for current_lock_record in current_lock_records:
                    self.assertEqual(current_lock_record['sha256'],current_updated_registry[current_lock_record['source_path']]['sha256'])
                with self.assertRaises(ValueError):execute_management_command('character-animation','sheet-update',current_request)

    def test_packed_update_preserves_other_texture_frames(self):
        import json
        import hashlib
        import yaml
        import os
        from workflow.common.map_tile_assets import load_registered_tiles
        with TemporaryDirectory() as current_directory_name:
            current_root_path=Path(current_directory_name)
            current_asset_root=current_root_path/'slime-assets';current_frontend_root=current_root_path/'slime-frontend'
            current_sprite_directory=current_asset_root/'assets/characters/garam/animations/test'
            current_sprite_directory.mkdir(parents=True);current_frontend_root.mkdir()
            current_image_path=current_sprite_directory/'sheet.png'
            Image.new('RGBA',(4,4),(10,20,30,255)).save(current_image_path)
            current_metadata_path=current_sprite_directory/'sheet.animation.json'
            current_metadata_record={'version':'v1','sheet':{'width':4,'height':4},'frames':[{'frameId':'idle.0','rect':{'x':0,'y':0,'width':4,'height':4},'anchor':{'x':1,'y':1}}],'clips':[{'clipId':'idle','frames':['idle.0']}]}
            current_other_image=current_sprite_directory/'other.png'
            Image.new('RGBA',(4,4),(40,50,60,255)).save(current_other_image)
            current_other_bytes=current_other_image.read_bytes()
            current_metadata_record.pop('sheet')
            current_metadata_record['sheets']=[{'image':'sheet.png','width':4,'height':4,'sha256':hashlib.sha256(current_image_path.read_bytes()).hexdigest()},{'image':'other.png','width':4,'height':4,'sha256':hashlib.sha256(current_other_bytes).hexdigest()}]
            current_metadata_record['frames'][0]['texture']='sheet.png'
            current_other_frame={'frameId':'other.0','texture':'other.png','rect':{'x':0,'y':0,'width':4,'height':4},'anchor':{'x':2,'y':3}}
            current_metadata_record['frames'].append(current_other_frame)
            current_metadata_record['clips']=[{'clipId':'idle','frames':[{'frameId':'idle.0'}]},{'clipId':'other','frames':[{'frameId':'other.0'}]}]
            current_metadata_path.write_text(json.dumps(current_metadata_record))
            current_records=[{'managementId':current_file_path.name,'version':'v1','path':current_file_path.relative_to(current_asset_root).as_posix(),'sha256':hashlib.sha256(current_file_path.read_bytes()).hexdigest(),'source':{}} for current_file_path in (current_image_path,current_metadata_path,current_other_image)]
            (current_asset_root/'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version':1,'assets':current_records}))
            (current_frontend_root/'sprite-assets.lock.yaml').write_text(yaml.safe_dump({'files':[{'path':current_record['path'],'source_path':current_record['path'],'sha256':current_record['sha256']} for current_record in current_records]}))
            current_payload={'image':base64.b64encode(current_image_path.read_bytes()).decode(),'frames':[{'x':1,'y':1,'width':2,'height':2,'anchorX':0,'anchorY':0}],'columns':1}
            current_request={'path':current_records[0]['path'],'metadataSha256':current_records[1]['sha256'],'payload':current_payload,'confirm':True}
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_asset_root)}),patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',current_root_path/'jobs'):
                execute_management_command('character-animation','sheet-update',current_request)
                current_updated_metadata=json.loads(current_metadata_path.read_text())
                self.assertEqual(current_updated_metadata['clips'],current_metadata_record['clips'])
                self.assertEqual(current_updated_metadata['frames'][0]['frameId'],'idle.0')
                self.assertNotIn('sheet',current_updated_metadata)
                self.assertEqual(current_updated_metadata['sheets'][0]['width'],2)
                self.assertEqual(current_updated_metadata['frames'][1],current_other_frame)
                self.assertEqual(current_other_image.read_bytes(),current_other_bytes)
                self.assertEqual(current_updated_metadata['sheets'][1],current_metadata_record['sheets'][1])
                with Image.open(current_image_path) as updated_image:
                    self.assertEqual(updated_image.size, (2, 2))
                _,current_updated_registry=load_registered_tiles()
                current_lock_records=yaml.safe_load((current_frontend_root/'sprite-assets.lock.yaml').read_text())['files']
                for current_lock_record in current_lock_records:
                    self.assertEqual(current_lock_record['sha256'],current_updated_registry[current_lock_record['source_path']]['sha256'])
                with self.assertRaises(ValueError):execute_management_command('character-animation','sheet-update',current_request)

    def test_baseline_optimization_replace_is_rejected(self):
        request={'path':'test.png','source':'baseline','metadataSha256':'x','payload':{'optimize':{'basis':'height','size':256,'padding':2}},'confirm':True}
        with self.assertRaisesRegex(ValueError,'베이스라인'):
            sprite_sheet_editor.update_registered_sprite_sheet(request)

    def test_optimized_replace_updates_reference_and_verifies_preview(self):
        import hashlib, json, os, yaml
        with TemporaryDirectory() as directory:
            root=Path(directory); assets=root/'slime-assets'; frontend=root/'slime-frontend'; frontend.mkdir()
            folder=assets/'assets/characters/garam/animations/test'; folder.mkdir(parents=True)
            image=Image.new('RGBA',(20,400)); image.paste((30,80,150,255),(3,10,17,390))
            png=folder/'sheet.png'; image.save(png)
            metadata=folder/'sheet.animation.json'; metadata.write_text(json.dumps({'version':'v1','sheet':{'width':20,'height':400},'frames':[{'frameId':'idle.0','rect':{'x':0,'y':0,'width':20,'height':400},'anchor':{'x':10,'y':390}}],'clips':[{'clipId':'idle','frames':['idle.0']}]}))
            source=folder/'source.yaml'; source.write_text(yaml.safe_dump({'image':'sheet.png','width':20,'height':400,'sha256':hashlib.sha256(png.read_bytes()).hexdigest(),'referenceBodyHeight':380,'gameBodyHeight':80,'bodyReference':{'frameId':'idle.0','headY':10}}))
            records=[{'managementId':p.name,'version':'v1','path':p.relative_to(assets).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source':{}} for p in (png,metadata,source)]
            (assets/'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version':1,'assets':records}))
            (frontend/'sprite-assets.lock.yaml').write_text(yaml.safe_dump({'files':[{'path':v['path'],'source_path':v['path'],'sha256':v['sha256']} for v in records]}))
            payload={'image':base64.b64encode(png.read_bytes()).decode(),'frames':[{'x':0,'y':0,'width':20,'height':400,'anchorX':10,'anchorY':390}],'columns':1,'optimize':{'basis':'height','size':256,'padding':2}}
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(assets)}),patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',root/'jobs'):
                candidate=sprite_sheet_editor.execute_sprite_sheet_export(payload)
                request={'path':records[0]['path'],'metadataSha256':records[1]['sha256'],'sourceSha256':records[2]['sha256'],'payload':payload,'confirm':True,'expectedOptimizedSha256':'0'*64}
                with self.assertRaisesRegex(ValueError,'검토한'):
                    sprite_sheet_editor.update_registered_sprite_sheet(request)
                request['expectedOptimizedSha256']=candidate['coordinates']['sha256']
                sprite_sheet_editor.update_registered_sprite_sheet(request)
                updated=yaml.safe_load(source.read_text()); animation=json.loads(metadata.read_text())
                with Image.open(png) as updated_image: self.assertEqual(updated_image.height,256)
                self.assertAlmostEqual(updated['referenceBodyHeight'],252)
                self.assertAlmostEqual(updated['bodyReference']['headY'],2)
                self.assertEqual(updated['gameBodyHeight'],80)
                self.assertEqual(animation['clips'][0]['clipId'],'idle')
                self.assertAlmostEqual(animation['frames'][0]['anchor']['y'],254)

    def test_yaml_source_update_preserves_runtime_dimensions(self):
        self.check_source_update('assets/characters/garam/animations/test')

    def test_monster_shadow_update(self):
        self.check_source_update('assets/sprites/monsters/registered/slime/idle-v1',
                                 dict(kind='ground', width=1, height=.5))

    def check_source_update(self, directory, shadow=None):
        import json
        import hashlib
        import yaml
        import os
        from workflow.common.map_tile_assets import load_registered_tiles
        with TemporaryDirectory() as current_directory_name:
            current_root_path=Path(current_directory_name)
            current_asset_root=current_root_path/'slime-assets';current_frontend_root=current_root_path/'slime-frontend'
            current_sprite_directory=current_asset_root/directory
            current_sprite_directory.mkdir(parents=True);current_frontend_root.mkdir()
            current_image_path=current_sprite_directory/'sheet.png'
            Image.new('RGBA',(4,4),(10,20,30,255)).save(current_image_path)
            current_metadata_path=current_sprite_directory/'sheet.animation.json'
            current_metadata_record={'version':'v1','sheet':{'width':4,'height':4},'frames':[{'frameId':'idle.0','rect':{'x':0,'y':0,'width':4,'height':4},'anchor':{'x':1,'y':1}}],'clips':[{'clipId':'idle','frames':['idle.0']}]}
            current_metadata_path.write_text(json.dumps(current_metadata_record))
            current_source_path=current_sprite_directory/'source.yaml'
            current_source_path.write_text(yaml.safe_dump({'image':'sheet.png','width':4,'height':4,'sha256':hashlib.sha256(current_image_path.read_bytes()).hexdigest(),'referenceBodyHeight':3.5,'gameBodyHeight':80}))
            if shadow:
                source=yaml.safe_load(current_source_path.read_text())
                current_source_path.write_text(yaml.safe_dump(dict(source,fieldShadow=shadow)))
            current_records=[{'managementId':current_file_path.name,'version':'v1','path':current_file_path.relative_to(current_asset_root).as_posix(),'sha256':hashlib.sha256(current_file_path.read_bytes()).hexdigest(),'source':{}} for current_file_path in (current_image_path,current_metadata_path,current_source_path)]
            (current_asset_root/'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version':1,'assets':current_records}))
            (current_frontend_root/'sprite-assets.lock.yaml').write_text(yaml.safe_dump({'files':[{'path':current_record['path'],'source_path':current_record['path'],'sha256':current_record['sha256']} for current_record in current_records]}))
            current_payload={'image':base64.b64encode(current_image_path.read_bytes()).decode(),'frames':[{'x':1,'y':1,'width':2,'height':2,'anchorX':0,'anchorY':1}],'columns':1}
            current_request={'path':current_records[0]['path'],'metadataSha256':current_records[1]['sha256'],'payload':current_payload,'confirm':True,'gameBodyHeight':120,'bodyReference':{'frame':1,'headY':0}}
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_asset_root)}),patch.object(sprite_sheet_editor,'SPRITE_SHEET_JOB_ROOT',current_root_path/'jobs'):
                if shadow:
                    current_request.update(fieldShadow=dict(shadow,width=1.1,height=.55),sourceSha256=current_records[2]['sha256'])
                    current_request['battleShadow']={'width':0.7,'height':0.2,'opacity':0.8}
                    for change in [dict(sourceSha256='0'*64),dict(fieldShadow=dict(shadow,height=0)),dict(fieldShadow=dict(shadow,height=.25)),dict(fieldShadow=dict(shadow,offsetX=.05))]:
                        with self.assertRaisesRegex(ValueError,'몬스터'):
                            execute_management_command('character-animation','sheet-update',dict(current_request,**change))
                    with self.assertRaises(ValueError):
                        execute_management_command('character-animation','sheet-update',dict(current_request,battleShadow={'width':0.7,'height':0.2,'opacity':2}))
                current_request.update(frontDistance=1.25,sourceSha256=current_records[2]['sha256'])
                current_invalid_request={**current_request,'bodyReference':{'frame':1,'headY':1}}
                with self.assertRaisesRegex(ValueError,'머리 기준'):
                    execute_management_command('character-animation','sheet-update',current_invalid_request)
                self.assertNotIn('bodyReference',yaml.safe_load(current_source_path.read_text()))
                execute_management_command('character-animation','sheet-update',current_request)
                current_updated_metadata=json.loads(current_metadata_path.read_text())
                self.assertEqual(current_updated_metadata['clips'],current_metadata_record['clips'])
                current_source_document=yaml.safe_load(current_source_path.read_text())
                self.assertEqual((current_source_document['width'],current_source_document['height']),(2,2))
                self.assertEqual(current_source_document['sha256'],hashlib.sha256(current_image_path.read_bytes()).hexdigest())
                current_loaded_image=execute_management_command('character-animation','sheet-image',{'path':current_records[0]['path']})
                self.assertEqual(current_loaded_image['runtimeDimensions'].pop('frontDistance'),1.25)
                if shadow:
                    dimensions=current_loaded_image['runtimeDimensions']
                    self.assertEqual(dimensions.pop('fieldShadow'),current_request['fieldShadow'])
                    self.assertEqual(dimensions.pop('battleShadow'),current_request['battleShadow'])
                    self.assertEqual(current_source_document['battleShadow'],current_request['battleShadow'])
                    self.assertEqual(dimensions.pop('sourceSha256'),hashlib.sha256(current_source_path.read_bytes()).hexdigest())
                if not shadow:
                    self.assertEqual(current_loaded_image['runtimeDimensions'].pop('sourceSha256'),hashlib.sha256(current_source_path.read_bytes()).hexdigest())
                self.assertEqual(current_loaded_image['runtimeDimensions'],{'referenceBodyHeight':3.5 if shadow else 1,'gameBodyHeight':120,'bodyReference':{'frameId':'idle.0','headY':0}})

                self.assertEqual(current_updated_metadata['frames'][0]['frameId'],'idle.0')
                self.assertEqual(current_updated_metadata['sheet'],{'width':2,'height':2})
                with Image.open(current_image_path) as updated_image:
                    self.assertEqual(updated_image.size, (2, 2))
                _,current_updated_registry=load_registered_tiles()
                current_lock_records=yaml.safe_load((current_frontend_root/'sprite-assets.lock.yaml').read_text())['files']
                for current_lock_record in current_lock_records:
                    self.assertEqual(current_lock_record['sha256'],current_updated_registry[current_lock_record['source_path']]['sha256'])
                with self.assertRaises(ValueError):execute_management_command('character-animation','sheet-update',current_request)

from workflow.tests.registration_fixture import setUpModule


class ReadyLoopCompressionTests(unittest.TestCase):
    def test_keep_ids_and_round_total_time(self):
        frames = [{'frameId': f'frame.{i}'} for i in range(18)]
        clip = dict(action='ready', loop=True, frames=[dict(f, durationMs=167) for f in frames])
        animation = dict(fps=6, frames=frames, clips=[clip])
        remove = {'frame.3', 'frame.12'}
        for extra in ({'markers': [{'type': 'hit'}]}, {'clips': [dict(clip, action='attack')]}, {'fps': 3}):
            with self.assertRaises(ValueError):
                sprite_sheet_editor.compact_ready_loop(animation | extra, remove)
        sprite_sheet_editor.compact_ready_loop(animation, remove)
        expected = [f['frameId'] for f in frames if f['frameId'] not in remove]
        self.assertEqual([f['frameId'] for f in animation['frames']], expected)
        self.assertEqual([f['frameId'] for f in clip['frames']], expected)
        self.assertEqual(sum(f['durationMs'] for f in clip['frames']), 2667)
