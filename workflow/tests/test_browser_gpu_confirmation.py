"""GPU 접수는 모의 브라우저 함수로만 검증한다."""
import subprocess
import unittest


class BrowserGpuConfirmationTests(unittest.TestCase):
    def test_shared_confirmation_rejects_unknown_and_malformed_observation(self):
        from pathlib import Path
        current_script_path=Path(__file__).resolve().parents[2]/'gui/ui/shared/gpu-queue-confirmation.js'
        current_harness_code="""
const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');
vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));
(async()=>{
 for(const currentBadRecord of [{gpu_status:{status:'idle',processes:[]}},{jobs:[],gpu_status:{status:'unavailable',processes:[]}},{jobs:[],gpu_status:{status:'busy',processes:[]}},{jobs:[{}],gpu_status:{status:'idle',processes:[]}}]){
  global.fetch=async()=>({ok:true,json:async()=>currentBadRecord});await assert.rejects(confirmGpuQueueStart(),/확인하지 못했습니다/);
 }
 global.fetch=async()=>({ok:true,json:async()=>({jobs:[],gpu_status:{status:'idle',processes:[]}})});
 assert.equal(await confirmGpuQueueStart(),true);
})().catch(currentErrorValue=>{console.error(currentErrorValue);process.exitCode=1;});
"""
        current_result_value=subprocess.run(['node','-e',current_harness_code,str(current_script_path)],capture_output=True,text=True,timeout=10)
        self.assertEqual(current_result_value.returncode,0,current_result_value.stderr)
