import io
import json
import re
from urllib.parse import urlsplit
from PIL import Image
from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE
from workflow.common.management_transport import send_management_json_response
from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation
from workflow.common.reference_video_generation import ReferenceVideoGenerationManager
from workflow.domains.image.image_generation import ImageGenerationManager
from workflow.domains.image.three_reference_generation import decode_reference_image
from .lightx2v import runtime_issue
from .assets import FILES, JOBS, ROOT, SERVICE, missing_files, validate


def inspect_model():
    missing = missing_files()
    return {'ready': not missing, 'generation_ready': not missing and ROCM_PYTHON_EXECUTABLE.is_file(),
            'lightx2v_issue': runtime_issue(), 'missing': missing, 'message': f'파일 크기 확인 {len(FILES)-len(missing)}/{len(FILES)}',
            'preparation_status': inspect_registered_preparation(ROOT, SERVICE)}


def validate_request(payload):
    if not isinstance(payload, dict) or set(payload)-{'action','images','prompt','seed','layers','engine','steps','merge_edges','clean_background','history_tag'} or payload.get('action') != 'generate':
        raise ValueError('레이어 분리 요청 필드를 확인하세요.')
    merge_edges = payload.get('merge_edges', True)
    if type(merge_edges) is not bool:
        raise ValueError('전신 경계 병합은 true 또는 false로 지정하세요.')
    clean_background = payload.get('clean_background', True)
    if type(clean_background) is not bool:
        raise ValueError('연결 배경 정리는 true 또는 false로 지정하세요.')
    engine = payload.get('engine', 'diffusers')
    if engine != 'diffusers':
        raise ValueError('신규 작업은 Diffusers 엔진만 지원합니다.')
    steps = payload.get('steps', 10)
    if type(steps) is not int or steps != 10:
        raise ValueError('Diffusers 엔진은 10스텝만 지원합니다.')
    images = payload.get('images')
    if not isinstance(images, list) or len(images) != 1:
        raise ValueError('PNG 이미지 한 장이 필요합니다.')
    with Image.open(io.BytesIO(decode_reference_image(images[0]))) as image:
        width, height = image.size
    layers, seed, prompt = payload.get('layers', 5), payload.get('seed',42), payload.get('prompt','')
    if type(layers) != int or layers not in (5, 8) or type(seed) != int or not 0 <= seed <= 2147483647:
        raise ValueError('레이어 수는 5 또는 8이어야 하며 시드 범위를 확인하세요.')
    if not isinstance(prompt,str) or not prompt.strip():
        raise ValueError('이미지 설명을 입력하세요.')
    from workflow.common.history_summaries import validate_history_tag
    history_tag=validate_history_tag(payload.get('history_tag',''))
    return {**payload,'history_tag':history_tag,'merge_edges':merge_edges,'clean_background':clean_background,'engine':engine,'layers':layers,'seed':seed,'steps':steps,'width':width,'height':height,'frames':1}


class LayeredManager(ReferenceVideoGenerationManager):
    def __init__(self):
        super().__init__('/'+SERVICE, JOBS, 'workflow/generators/qwen_image_layered/worker.py',
                         validate_request, validate, inspect_model)

    def validate_generation_runtime(self, saved_request_record=None):
        super().validate_generation_runtime(saved_request_record)
        if (saved_request_record or {}).get('engine') == 'lightx2v':
            issue = runtime_issue()
            if issue:
                raise ValueError(issue)

    def validate_generation_resume(self, selected_job_directory, recover_interrupted_value=True):
        import base64
        saved = super().validate_generation_resume(selected_job_directory, recover_interrupted_value)
        if saved.get('references') != ['reference-1.png'] or saved.get('lightning'):
            raise ValueError('현재 지원하는 레이어 분리 입력이 아닙니다.')
        payload = {key:saved[key] for key in ('action','prompt','seed','layers','engine','steps','merge_edges','clean_background','history_tag') if key in saved}
        payload.setdefault('clean_background', False)
        payload['images'] = [base64.b64encode((selected_job_directory/'reference-1.png').read_bytes()).decode('ascii')]
        checked = validate_request(payload)
        if (checked['width'],checked['height']) != (saved.get('width'),saved.get('height')):
            raise ValueError('저장된 이미지 크기가 요청 기록과 다릅니다.')
        return saved

    def select_generation_python(self, saved_request_record=None):
        return ROCM_PYTHON_EXECUTABLE

    def select_generation_service(self, saved_request_record=None):
        return SERVICE

    def handle_image_request(self, handler):
        if (handler.command == 'POST' and urlsplit(handler.path).path == '/'+SERVICE+'/jobs'
                and getattr(handler,'management_command_payload',None) == {'action':'prepare'}):
            send_management_json_response(handler,200,start_registered_preparation(ROOT,SERVICE))
            return True
        return super().handle_image_request(handler)

    def read_generation_status_record(self, current_job_root, fallback_status_record=None, include_log_value=False):
        status = ImageGenerationManager.read_generation_status_record(self,current_job_root,fallback_status_record,include_log_value)
        attempt = status.get('attempt','')
        if status['status']=='completed' and re.fullmatch('[a-f0-9]{32}',attempt):
            record = json.loads((current_job_root/'attempts'/attempt/'result.json').read_text())
            from workflow.generators.qwen_image_layered.quality import layer_quality
            try:
                status['quality'] = layer_quality(current_job_root/'attempts'/attempt)
            except (ValueError, OSError, KeyError, TypeError):
                status['quality'] = None
            status['merge_edges'] = record.get('merge_edges', bool(record.get('merged_indices')) or (current_job_root/'attempts'/attempt/'ordered-composites.json').is_file())
            status['layers'] = [f'/management/assistant/layered-output/{current_job_root.name}/{attempt}/{i}'
                                for i in range(record['layers'])]
            status['edge_merges'] = [
                {'layer': index + 1, 'url': f'/management/assistant/layered-output/{current_job_root.name}/{attempt}/{record["layers"] + index}'}
                for index in record.get('merged_indices', [])
            ]
            combined = record.get('line_composite')
            if isinstance(combined, dict) and combined.get('index') == 2 * record['layers']:
                status['line_composite'] = {'index':combined['index'],'base':combined['base']+1,'line':combined['line']+1,'url':f'/management/assistant/layered-output/{current_job_root.name}/{attempt}/{combined["index"]}'}
            custom_path=current_job_root/'attempts'/attempt/'manual-composite.json'
            if not custom_path.is_symlink() and custom_path.is_file():
                custom=json.loads(custom_path.read_bytes()); index=custom.get('index')
                if index==2*record['layers']+1:
                    status['manual_composite']={'index':index,'base':custom['base']+1,'supplements':[i+1 for i in custom['supplements']],'url':f'/management/assistant/layered-output/{current_job_root.name}/{attempt}/{index}'}
            ordered_path=current_job_root/'attempts'/attempt/'ordered-composites.json'
            if not ordered_path.is_symlink() and ordered_path.is_file():
                ordered=json.loads(ordered_path.read_bytes()).get('candidates',[])
                if isinstance(ordered,list):
                    status['ordered_composites']=[{**item,**({'url':f'/management/assistant/layered-output/{current_job_root.name}/{attempt}/{item["index"]}'} if item.get('available') else {})} for item in ordered if isinstance(item,dict) and item.get('index') in (10,11,12)]
            selected_path=current_job_root/'attempts'/attempt/'selected-composite.json'
            if not selected_path.is_symlink() and selected_path.is_file():
                selected=json.loads(selected_path.read_bytes()).get('candidates',[])
                selected_index=2*record['layers']+2 if record['layers']>=7 else 15
                if isinstance(selected,list) and len(selected)==1 and isinstance(selected[0],dict) and selected[0].get('index')==selected_index:
                    status['selected_composite']={**selected[0],**({'url':f'/management/assistant/layered-output/{current_job_root.name}/{attempt}/{selected_index}'} if selected[0].get('available') else {})}
        return status
