"""CLI와 MCP의 PSD 조회, 미리보기, 검토한 조합 저장."""
import base64
import hashlib
import json
import re
import subprocess
from io import BytesIO
from pathlib import Path

from PIL import Image

from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
from .assets import JOBS, ROOT
from .layer_order import order_record, read_merge, validate_order, validate_restores
from .psd_preview import frame_png, read_preview


def current_folder(job):
    if not validate_service_job_identifier('see-through', job):
        raise ValueError('작업 ID 오류')
    status = JOBS/job/'status.json'
    if status.resolve() != status or not status.is_file():
        raise ValueError('작업을 찾을 수 없습니다.')
    state = json.loads(status.read_bytes())
    attempt = state.get('attempt')
    if state.get('status') != 'completed' or not isinstance(attempt, str) or not re.fullmatch('[a-f0-9]{32}', attempt):
        raise ValueError('완료된 작업만 편집할 수 있습니다.')
    folder = status.parent/'attempts'/attempt
    for name in ('reference-1.psd', 'reference-1_depth.psd'):
        path = folder/name
        if path.resolve() != path or not path.is_file():
            raise ValueError('PSD 원본 경로 오류')
    return folder


def revision(folder):
    digest = hashlib.sha256(str(folder).encode())
    for name in ('reference-1.psd', 'reference-1_depth.psd', 'layer-order.json', 'layer-merge.json'):
        path = folder/name
        if path.is_symlink():
            raise ValueError('편집 기록 경로 오류')
        if path.exists():
            digest.update(name.encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def selection(folder, count, edit):
    if not isinstance(edit, dict) or set(edit) - {'order', 'manual', 'visible', 'strokes', 'restores'}:
        raise ValueError('order, manual, visible, strokes, restores만 지원합니다.')
    saved = read_merge(folder)
    stack = saved['stack'] if saved else order_record(folder, count)
    stack = stack or dict(order=list(reversed(range(count))), manual=[])
    visible = saved['visible'] if saved and saved['scope'] == 'selected' else [True]*count
    old_count = count + len(stack.get('restores', []))
    if 'restores' in edit:
        stack['restores'] = edit['restores']
    count = validate_restores(stack.get('restores', []), count)
    if count != old_count:
        stack['order'] = list(reversed(range(old_count, count))) + [i for i in stack['order'] if i < count]
        stack['manual'] = [i for i in stack['manual'] if i < count]
        stack['strokes'] = [s for s in stack.get('strokes', []) if abs(s['value']) <= count]
        visible = visible[:count] + [True]*max(0, count-old_count)
    for key in ('order', 'manual', 'visible'):
        if key not in edit:
            continue
        ids = edit[key]
        if (not isinstance(ids, list) or len(ids) > count
                or any(type(i) is not int or not 1 <= i <= count for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError(f'{key}에는 중복 없는 PSD 번호를 지정하세요.')
        if key == 'visible':
            visible = [i+1 in ids for i in range(count)]
        else:
            stack[key] = [i-1 for i in ids]
    if not any(visible):
        raise ValueError('표시할 레이어가 없습니다.')
    if 'strokes' in edit:
        strokes = edit['strokes']
        if not isinstance(strokes, list) or any(not isinstance(s, dict) or set(s) != {'points','radius','value'} for s in strokes):
            raise ValueError('순서 브러시 형식 오류')
        stack['strokes'] = [dict(s, serial=i+1) for i,s in enumerate(strokes)]
    validate_order({k:v for k,v in stack.items() if k not in ('patterns','restores')}, count)
    return dict(scope='selected', visible=visible, stack=stack)


def execute_layers(command, payload):
    allowed = {'layers-inspect': {'id'}, 'layers-preview': {'id','edit'},
               'layers-save': {'id','edit','review'}}
    if command not in allowed or not isinstance(payload, dict) or set(payload) - allowed[command]:
        raise ValueError('편집 명령 입력 오류')
    job = payload.get('id')
    folder = current_folder(job)
    initial = revision(folder)
    try:
        layers = read_preview(folder/'reference-1.psd')['layers']
        data = selection(folder, len(layers), payload.get('edit', {}))
        stack = data['stack']
        result = dict(id=job, attempt=folder.name, order=[i+1 for i in stack['order']],
                      manual=[i+1 for i in stack['manual']],
                      visible=[i+1 for i,v in enumerate(data['visible']) if v],
                      patterns=len(stack.get('patterns', [])))
        if command == 'layers-inspect':
            result['layers'] = [dict(number=i+1, name=l['name'], bounds=[l[k] for k in ('x','y','width','height')])
                                for i,l in enumerate(layers)]
            result['restores'] = stack.get('restores', [])
            result['layers'].extend(dict(number=len(layers)+i+1, name=f'원본 복원 {i+1}')
                                    for i in range(len(result['restores'])))
            result['strokes'] = [{k:s[k] for k in ('points','radius','value')} for s in stack.get('strokes', [])]
            return result
        png = subprocess.run([str(ROOT/'.venv/bin/python'), '-I', str(Path(__file__).with_name('psd_preview.py')),
                              str(folder), '--edit-preview'], input=json.dumps(data).encode(),
                             capture_output=True, timeout=45, check=True).stdout
    except subprocess.SubprocessError as exc:
        raise ValueError('PSD 합성 실패. 표시 레이어와 PSD 파일을 확인하세요.') from exc
    with Image.open(BytesIO(png)) as image:
        result['rgba_sha256'] = hashlib.sha256(image.tobytes()).hexdigest()
    review = hashlib.sha256(json.dumps([initial, data, result['rgba_sha256']], sort_keys=True).encode()).hexdigest()
    data['png'] = base64.b64encode(png).decode('ascii')
    if command == 'layers-preview':
        return dict(result, review=review, png=data['png'])
    if payload.get('review') != review:
        raise ValueError('미리보기와 입력 또는 저장 상태가 다릅니다. 다시 검토하세요.')

    def check_current():
        if current_folder(job) != folder or revision(folder) != initial:
            raise ValueError('작업이 변경되었습니다. 다시 검토하세요.')

    output = frame_png(folder, edit='merge', count=len(layers), payload=data, before_edit=check_current)
    with Image.open(BytesIO(output)) as image:
        if hashlib.sha256(image.tobytes()).hexdigest() != result['rgba_sha256']:
            raise ValueError('저장 결과의 픽셀이 미리보기와 다릅니다.')
    return dict(result, saved=True, verified=True)
