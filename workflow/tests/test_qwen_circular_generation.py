"""폐기된 순환 생성기의 기존 비교 결과 조회를 검증한다."""
import os
import unittest

class CircularGenerationTests(unittest.TestCase):
    def test_retired_manager_rejects_new_generation(self):
        from workflow.domains.image.qwen_circular_generation import QwenCircularGenerationManager
        with self.assertRaisesRegex(ValueError, '폐기'):
            QwenCircularGenerationManager().validate_generation_request({'action': 'generate', 'prompt': 'test'})





    def test_history_renderer_contract_and_partial_results(self):
        import json,subprocess,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from types import SimpleNamespace
        from fastapi.testclient import TestClient
        from http.server import SimpleHTTPRequestHandler
        from workflow.common.management_asgi import build_management_application
        identifier='2026-11-18_00-00-00-12345678'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);job=root/identifier;job.mkdir()
            for name in ('result.png','tiled-preview.png','baseline.png','baseline-preview.png'):(job/name).write_bytes(b'fixture')
            app=build_management_application(SimpleHTTPRequestHandler,root,root/'source.json',8770,[])
            with patch('workflow.domains.image.qwen_circular_generation.QwenCircularGenerationManager',return_value=SimpleNamespace(job_storage_root=root)),TestClient(app) as client:
                served=root/'image-generation-21-circular'/'jobs'/identifier/'baseline.png'
                served.parent.mkdir(parents=True);served.write_bytes(b'fixture')
                self.assertEqual(client.get(f'/image-generation-21-circular/jobs/{identifier}/baseline.png?retry=1').content,b'fixture')
                response=client.get('/management/assistant/qwen-circular-comparison/'+identifier)
                self.assertEqual(response.status_code,200);images=response.json()['images'];self.assertEqual(len(images),4)
                for name in ('result.png','tiled-preview.png','baseline-preview.png'):(job/name).unlink()
                partial=client.get('/management/assistant/qwen-circular-comparison/'+identifier).json()['images']
                self.assertEqual([item['label'] for item in partial],['일반 VAE 기준'])
                (job/'baseline.png').unlink();(job/'baseline.png').symlink_to(root/'outside.png')
                self.assertEqual(client.get('/management/assistant/qwen-circular-comparison/'+identifier).json()['images'],[])
                self.assertEqual(client.get('/management/assistant/qwen-circular-comparison/invalid').status_code,404)
            gui=Path(__file__).resolve().parents[2]/'gui';bundle=root/'media.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'MediaJobResult.jsx','--bundle','--platform=node','--format=cjs','--external:react','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server');const {CircularComparisonImages}=require(process.argv[1]);
              const images=JSON.parse(require('fs').readFileSync(0,'utf8'));process.stdout.write(server.renderToStaticMarkup(React.createElement(CircularComparisonImages,{images})));"""
            markup=subprocess.check_output(['node','-e',script,str(bundle)],cwd=gui,input=json.dumps(partial),text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')})
            self.assertIn('일반 VAE 기준',markup);self.assertIn('baseline.png?retry=0',markup);self.assertNotIn('tiled-preview.png',markup)
