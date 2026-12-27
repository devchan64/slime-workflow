"""Read proposal references from the original snapshot for generator forms."""
from .context_runtime import USER_MESSAGE_ROLE
from .workspace_snapshot import MULTIPLE_REPOSITORY_MODE, WORKFLOW_REPOSITORY_NAME
import base64
import json
import re
import subprocess
from pathlib import Path

WORKFLOW_ROOT = Path(__file__).resolve().parents[3]


def _reference_paths(text):
    if not isinstance(text, str):
        return []
    prefixes = (f'/workspace/{WORKFLOW_REPOSITORY_NAME}/', '/workspace/', str(WORKFLOW_ROOT) + '/')
    pattern = r'(?<![A-Za-z0-9_./-])(?:' + '|'.join(re.escape(prefix) for prefix in prefixes) + r')?(baseline/[A-Za-z0-9_./-]+\.png)(?![A-Za-z0-9_./-])'
    paths = list(dict.fromkeys(re.findall(pattern,text)))
    if any('..' in path.split('/') or '.' in path.split('/') for path in paths):
        raise ValueError('참조 이미지 경로를 확인하세요.')
    return paths


def proposal_reference_paths(message, detail, answer):
    """Bind a reference to user-authored paths and the proposal's own description."""
    direct = _reference_paths(message.get('text',''))
    if direct:
        if len(direct)>2: raise ValueError('참조 이미지는 최대 2장입니다.')
        return direct
    request=detail.get('request') or {}
    context=request.get('context') if isinstance(request,dict) else None
    messages=context.get('messages',[]) if isinstance(context,dict) else []
    mentioned=set(_reference_paths(answer))
    for item in reversed(messages if isinstance(messages,list) else []):
        if not isinstance(item,dict) or item.get('role')!=USER_MESSAGE_ROLE:continue
        paths=_reference_paths(item.get('content',''))
        if paths:
            matched=[path for path in paths if path in mentioned]
            if len(matched)!=len(paths) or len(matched)>2:
                raise ValueError('이전 요청과 생성 제안의 참조 이미지가 일치하지 않습니다. 폼에서 참조를 확인하세요.')
            return matched
    return []


def snapshot_reference_images(directory, paths):
    """Read requested baseline PNGs from the immutable proposal snapshot."""
    baseline = json.loads((directory/'baseline.json').read_text())
    commit = baseline['baseline_commit']
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('제안 시점의 참조 버전을 확인하세요.')
    images = []
    for path in paths:
        snapshot_path = (WORKFLOW_REPOSITORY_NAME + '/' if baseline.get('workspace_mode') == MULTIPLE_REPOSITORY_MODE else '') + path
        blob = subprocess.check_output(['git','-C',str(directory/'workspace'),'show',commit+':'+snapshot_path],timeout=10)
        if len(blob)>3*1024*1024 or not blob.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('참조 PNG를 확인하세요.')
        images.append(base64.b64encode(blob).decode('ascii'))
    return images
