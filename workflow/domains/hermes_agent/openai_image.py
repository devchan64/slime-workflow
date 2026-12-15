"""호스트에서 OpenAI 이미지 한 장을 생성하고 작업별 접수 기록을 보존한다."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import urllib.error
import urllib.request

from workflow.domains.hermes_agent.openai_bridge import read_api_key

IMAGE_MODEL = 'gpt-image-2.5-sunburst'
IMAGE_ENDPOINT = 'https://api.openai.com/v1/images/generations'
IMAGE_EDIT_ENDPOINT = 'https://api.openai.com/v1/images/edits'
MAX_RESPONSE = 32 * 1024 * 1024
JOB_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')


def authorizes_image_request(prompt):
    return bool(isinstance(prompt, str)
        and (re.search(r'open\s*ai|오픈\s*ai|오픈에이아이', prompt, re.I)
             or (re.search(r'필드|field', prompt, re.I) and re.search(r'이글아이|조감도|eagle[ -]?eye', prompt, re.I)))
        and re.search(r'이미지|그림|사진|image|picture|이글아이|조감도|eagle[ -]?eye', prompt, re.I)
        and re.search(r'생성|만들|그려|제작|수정|편집|generate|create|draw|edit', prompt, re.I)
        # 이미지 속 요소를 제외하는 지시와 생성 자체를 거부하는 지시를 구분한다.
        and not re.search(r'(?:생성|제작|편집|수정)(?:을|를)?\s*(?:하지\s*(?:마|말)|금지)|(?:생성|제작|편집|수정)\s*하지\s*(?:마|말)|(?:만들|그리|그려|생성하|제작하|편집하|수정하)지\s*(?:마|말)|(?:생성|제작|편집|수정)\s*금지|(?:don.t|do not)\s+(?:generate|create|draw|edit)|가능한지|가능할까|가능한가|방법|검토|확인해\s*봐|\?', prompt, re.I))


def generate_image(job_directory, key_path, payload, *, opener=None, workspace=None, user_prompt=None):
    """한 작업에서 한 번만 발송한다. 응답 불명확 상태도 재발송하지 않는다."""
    directory = Path(job_directory)
    if not JOB_PATTERN.fullmatch(directory.name) or directory.is_symlink() or not directory.is_dir():
        raise ValueError('작업 경로 오류')
    if not isinstance(payload, dict) or set(payload) - {'prompt', 'size', 'quality', 'reference_path', 'capture_request_id'}:
        raise ValueError('이미지 입력 형식 오류')
    prompt = payload.get('prompt')
    size = payload.get('size', '1024x1024')
    quality = payload.get('quality', 'low')
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode('utf-8')) > 12000:
        raise ValueError('이미지 프롬프트 오류')
    if size not in ('1024x1024', '1024x1536', '1536x1024') or quality not in ('low', 'medium', 'high'):
        raise ValueError('이미지 크기 또는 품질 오류')
    reference_path = payload.get('reference_path')
    capture_request_id = payload.get('capture_request_id')
    if reference_path is not None and capture_request_id is not None:
        raise ValueError('참조는 파일 또는 맵 캡처 중 하나만 선택하세요.')
    reference = None
    capture_provenance = None
    if capture_request_id is not None:
        if not isinstance(user_prompt, str) or not isinstance(capture_request_id, str) or capture_request_id not in user_prompt or workspace is None:
            raise ValueError('사용자가 지정한 캡처 접수 ID가 필요합니다.')
        from workflow.domains.hermes_agent.capture_reference import read_map_capture_reference
        from workflow.domains.hermes_agent.delegation_store import HermesDelegationStore
        capture_provenance = read_map_capture_reference(HermesDelegationStore(), capture_request_id, Path(workspace).resolve(strict=True))
        reference = capture_provenance['bytes']
    if reference_path is not None:
        if not isinstance(reference_path, str) or not reference_path or not isinstance(user_prompt, str) or reference_path not in user_prompt or workspace is None:
            raise ValueError('사용자가 지정한 참조 경로가 필요합니다.')
        root = Path(workspace).resolve(strict=True)
        source = Path(reference_path).expanduser()
        if not source.is_absolute():
            relative = source
            source = root / relative
            # Multi-repository workspaces also accept paths relative to the
            # workflow repository, as used by the workflow UI and CLI.
            workflow_source = root / 'slime-workflow' / relative
            if not os.path.lexists(source) and os.path.lexists(workflow_source):
                source = workflow_source
        source = Path(os.path.abspath(source))
        if not source.is_relative_to(root) or any(part.startswith('.') for part in source.relative_to(root).parts):
            raise ValueError('참조는 작업 공간 안의 일반 PNG여야 합니다.')
        try:
            resolved = source.resolve(strict=True)
        except FileNotFoundError:
            raise ValueError('지정한 참조 PNG를 찾을 수 없습니다. 작업 공간 또는 slime-workflow 기준 경로를 확인하세요.') from None
        if resolved != source:
            raise ValueError('참조는 작업 공간 안의 일반 PNG여야 합니다.')
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('참조 이미지는 일반 파일이어야 합니다.')
            reference = stream.read(10 * 1024 * 1024 + 1)
        if len(reference) > 10 * 1024 * 1024:
            raise ValueError('참조 이미지 크기 초과')
        from PIL import Image
        with Image.open(io.BytesIO(reference), formats=['PNG']) as decoded:
            decoded.verify()
    key = read_api_key(key_path)
    receipt = directory / 'openai-image-request.json'
    request_record = {'status': 'submitted', 'prompt': prompt, 'model': IMAGE_MODEL, 'size': size, 'quality': quality,
                      'reference_path': reference_path, 'capture_request_id': capture_request_id, 'capture_job_id': capture_provenance['job_id'] if capture_provenance else None, 'capture_settings': capture_provenance['settings'] if capture_provenance else None, 'reference_sha256': hashlib.sha256(reference).hexdigest() if reference is not None else None}
    try:
        fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        existing = json.loads(receipt.read_text(encoding='utf-8'))
        if any(existing.get(name) != request_record[name] for name in ('prompt', 'model', 'size', 'quality', 'reference_path', 'capture_request_id', 'capture_job_id', 'capture_settings', 'reference_sha256')):
            raise ValueError('이미지 요청이 기존 접수와 다릅니다.')
        return image_status(directory)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(request_record, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    fields = {'model': IMAGE_MODEL, 'prompt': prompt, 'size': size, 'quality': quality, 'n': 1, 'output_format': 'png'}
    if reference is None:
        body = json.dumps(fields).encode('utf-8')
        content_type = 'application/json'
        endpoint = IMAGE_ENDPOINT
    else:
        import uuid
        boundary = uuid.uuid4().hex
        chunks = []
        for name, value in fields.items():
            chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode('utf-8'))
        chunks.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="reference.png"\r\nContent-Type: image/png\r\n\r\n'.encode(), reference, f'\r\n--{boundary}--\r\n'.encode()])
        body = b''.join(chunks)
        content_type = 'multipart/form-data; boundary=' + boundary
        endpoint = IMAGE_EDIT_ENDPOINT
    request = urllib.request.Request(endpoint, data=body, method='POST', headers={'Authorization': 'Bearer ' + key, 'Content-Type': content_type})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=240) as response:
            raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError('응답 크기 초과')
        data = json.loads(raw)
        encoded = data['data'][0]['b64_json']
        image = base64.b64decode(encoded, validate=True)
        from PIL import Image
        with Image.open(io.BytesIO(image), formats=['PNG']) as decoded:
            decoded.verify()
        result = directory / 'openai-image.png'
        image_fd = os.open(result, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(image_fd, 'wb') as stream:
            stream.write(image)
        request_record.update(status='completed', sha256=hashlib.sha256(image).hexdigest(), usage=data.get('usage'))
    except urllib.error.HTTPError as error:
        request_record.update(status='failed', error=f'OpenAI HTTP {error.code}')
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        request_record.update(status='unknown', error='요청 결과를 확인할 수 없습니다. 자동 재시도하지 않습니다.')
    temporary = directory / 'openai-image-request.tmp'
    temporary.write_text(json.dumps(request_record, ensure_ascii=False), encoding='utf-8')
    os.chmod(temporary, 0o600)
    os.replace(temporary, receipt)
    return image_status(directory)


def image_status(directory):
    directory = Path(directory)
    receipt = directory / 'openai-image-request.json'
    if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 30000:
        raise ValueError('이미지 요청 기록 없음')
    record = json.loads(receipt.read_text(encoding='utf-8'))
    result = directory / 'openai-image.png'
    status = record.get('status')
    available = status == 'completed' and not result.is_symlink() and result.is_file()
    return {'status': status, 'model': record.get('model'), 'size': record.get('size'), 'quality': record.get('quality'), 'usage': record.get('usage'), 'message': record.get('error'), 'image': f'/management/assistant/hermes-image/{directory.name}' if available else None}


def session_image_status(job_id, session_id, root):
    if not isinstance(job_id, str) or not JOB_PATTERN.fullmatch(job_id) or not isinstance(session_id, str):
        raise ValueError('이미지 작업 또는 세션 오류')
    root = Path(root)
    directory = root / job_id
    request = directory / 'request.json'
    if root.is_symlink() or directory.is_symlink() or request.is_symlink() or not request.is_file() or request.stat().st_size > 1000000:
        raise ValueError('이미지 작업을 찾을 수 없습니다.')
    job = json.loads(request.read_text(encoding='utf-8'))
    if (job.get('context') or {}).get('session_id') != session_id:
        raise ValueError('다른 세션의 이미지 작업입니다.')
    return image_status(directory)
