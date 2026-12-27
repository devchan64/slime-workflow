"""호스트에서 OpenAI 이미지 한 장을 생성하고 작업별 접수 기록을 보존한다."""
from workflow.common.hermes_model_routing import OPENAI_MODEL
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

IMAGE_RECEIPT_FILENAME = 'openai-image-request.json'
IMAGE_RESULT_FILENAME = 'openai-image.png'
IMAGE_REQUEST_COMPLETED = 'completed'
IMAGE_REQUEST_SUBMITTED = 'submitted'
IMAGE_REQUEST_FAILED = 'failed'
IMAGE_REQUEST_UNKNOWN = 'unknown'
IMAGE_MODEL = 'gpt-image-2.5-sunburst'
IMAGE_ENDPOINT = 'https://api.openai.com/v1/images/generations'
IMAGE_EDIT_ENDPOINT = 'https://api.openai.com/v1/images/edits'
MAX_RESPONSE = 32 * 1024 * 1024
MAX_IMAGE_PROMPT_BYTES = 12000
SUPPORTED_IMAGE_SIZES = ('1024x1024', '1024x1536', '1536x1024')
SUPPORTED_IMAGE_QUALITIES = ('low', 'medium', 'high')
JOB_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')


def authorizes_image_request(prompt, model_profile=None):
    return bool(isinstance(prompt, str)
        and (model_profile == OPENAI_MODEL
             or re.search(r'open\s*ai|오픈\s*ai|오픈에이아이', prompt, re.I)
             or (re.search(r'필드|field', prompt, re.I) and re.search(r'이글아이|조감도|eagle[ -]?eye', prompt, re.I)))
        and re.search(r'이미지|그림|사진|image|picture|이글아이|조감도|eagle[ -]?eye', prompt, re.I)
        and re.search(r'생성|만들|그려|제작|수정|편집|generate|create|draw|edit', prompt, re.I)
        # 이미지 속 요소를 제외하는 지시와 생성 자체를 거부하는 지시를 구분한다.
        and not re.search(r'(?:생성|제작|편집|수정)(?:을|를)?\s*(?:하지\s*(?:마|말)|금지|검토|확인해\s*봐)|(?:생성|제작|편집|수정)\s*하지\s*(?:마|말)|(?:만들|그리|그려|생성하|제작하|편집하|수정하)지\s*(?:마|말)|(?:생성|제작|편집|수정)\s*금지|(?:don.t|do not)\s+(?:generate|create|draw|edit)|가능한지|가능할까|가능한가|방법|\?', prompt, re.I))


def read_explicit_png_reference(reference_path):
    """호출자가 명시한 일반 PNG의 바이트를 읽는다. 인증·네트워크·저장 없음."""
    source = Path(reference_path)
    if not source.is_absolute() or source.suffix.lower() != '.png' or '..' in source.parts or source.resolve(strict=True) != source:
        raise ValueError('참조는 심볼릭 링크가 없는 절대 PNG 경로여야 합니다.')
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('참조 이미지는 일반 파일이어야 합니다.')
        data = stream.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise ValueError('참조 이미지 크기 초과')
    from PIL import Image
    with Image.open(io.BytesIO(data), formats=['PNG']) as image:
        image.verify()
    return data


def stage_external_reference(job_directory, reference_path, user_prompt):
    """현재 요청에 명시된 외부 PNG 한 장을 작업 디렉터리에 보관한다."""
    directory = Path(job_directory)
    if not JOB_PATTERN.fullmatch(directory.name) or directory.is_symlink() or not directory.is_dir():
        raise ValueError('작업 경로 오류')
    if not isinstance(reference_path, str) or not isinstance(user_prompt, str) or reference_path not in user_prompt:
        raise ValueError('사용자가 지정한 참조 경로가 필요합니다.')
    data = read_explicit_png_reference(reference_path)
    digest = hashlib.sha256(data).hexdigest()
    staged = directory / ('openai-reference-' + digest + '.png')
    try:
        fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        if staged.is_symlink() or not staged.is_file() or hashlib.sha256(staged.read_bytes()).hexdigest() != digest:
            raise ValueError('기존 참조 사본이 일치하지 않습니다.')
    else:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    return {'reference_path': reference_path, 'sha256': digest, 'size_bytes': len(data), 'staged_name': staged.name}


def generate_image(job_directory, key_path, payload, *, opener=None, workspace=None, user_prompt=None,
                   image_model_name=IMAGE_MODEL, expected_reference_sha256s=None):
    """한 작업에서 한 번만 발송한다. 응답 불명확 상태도 재발송하지 않는다."""
    directory = Path(job_directory)
    if not JOB_PATTERN.fullmatch(directory.name) or directory.is_symlink() or not directory.is_dir():
        raise ValueError('작업 경로 오류')
    if not isinstance(payload, dict) or set(payload) - {'prompt', 'size', 'quality', 'reference_path', 'reference_paths', 'capture_request_id'}:
        raise ValueError('이미지 입력 형식 오류')
    if image_model_name not in (IMAGE_MODEL, 'gpt-image-2.6-flare'):
        raise ValueError('지원하지 않는 이미지 모델입니다.')
    prompt = payload.get('prompt')
    size = payload.get('size', '1024x1024')
    quality = payload.get('quality', 'low')
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode('utf-8')) > MAX_IMAGE_PROMPT_BYTES:
        raise ValueError('이미지 프롬프트 오류')
    if size not in SUPPORTED_IMAGE_SIZES or quality not in SUPPORTED_IMAGE_QUALITIES:
        raise ValueError('이미지 크기 또는 품질 오류')
    reference_path = payload.get('reference_path')
    ordered_reference_paths = payload.get('reference_paths')
    capture_request_id = payload.get('capture_request_id')
    if sum(value is not None for value in (reference_path, ordered_reference_paths, capture_request_id)) > 1:
        raise ValueError('단일 파일, 파일 목록, 맵 캡처 중 하나만 선택하세요.')
    if ordered_reference_paths is not None and (
        not isinstance(ordered_reference_paths, list) or not 1 <= len(ordered_reference_paths) <= 4
        or any(not isinstance(value, str) or not value for value in ordered_reference_paths)
        or len(set(ordered_reference_paths)) != len(ordered_reference_paths)
    ):
        raise ValueError('참조 파일 목록은 중복 없는 경로 1~4개여야 합니다.')
    requested_reference_paths = ordered_reference_paths if ordered_reference_paths is not None else ([reference_path] if reference_path is not None else [])
    if requested_reference_paths and (
        workspace is None or not isinstance(user_prompt, str)
        or any(not isinstance(value, str) or not value or value not in user_prompt for value in requested_reference_paths)
    ):
        raise ValueError('사용자가 지정한 참조 경로가 필요합니다.')
    reference_image_bytes = []
    capture_provenance = None
    if capture_request_id is not None:
        if not isinstance(user_prompt, str) or not isinstance(capture_request_id, str) or capture_request_id not in user_prompt or workspace is None:
            raise ValueError('사용자가 지정한 캡처 접수 ID가 필요합니다.')
        from workflow.domains.hermes_agent.capture_reference import read_map_capture_reference
        from workflow.domains.hermes_agent.delegation_store import HermesDelegationStore
        capture_provenance = read_map_capture_reference(HermesDelegationStore(), capture_request_id, Path(workspace).resolve(strict=True))
        reference_image_bytes.append(capture_provenance['bytes'])
    for selected_reference_path in requested_reference_paths:
        if workspace is None:
            raise ValueError('참조 작업 공간이 필요합니다.')
        root = Path(workspace).resolve(strict=True)
        source = Path(selected_reference_path).expanduser()
        if not source.is_absolute():
            relative = source
            source = root / relative
            # 여러 저장소를 열었을 때도 워크플로우 상대 경로를 허용한다.
            workflow_source = root / 'slime-workflow' / relative
            if not os.path.lexists(source) and os.path.lexists(workflow_source):
                source = workflow_source
        source = Path(os.path.abspath(source))
        if not source.is_relative_to(root):
            staged = stage_external_reference(directory, selected_reference_path, user_prompt)
            source = directory / staged['staged_name']
        elif any(part.startswith('.') for part in source.relative_to(root).parts):
            raise ValueError('참조는 작업 공간 안의 일반 PNG여야 합니다.')
        try:
            resolved = source.resolve(strict=True)
        except FileNotFoundError:
            raise ValueError('지정한 참조 PNG를 찾을 수 없습니다. 작업 공간 또는 slime-workflow 기준 경로를 확인하세요.') from None
        if resolved != source:
            raise ValueError('참조는 작업 공간 안의 일반 PNG여야 합니다.')
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('참조 이미지는 일반 파일이어야 합니다.')
            reference = stream.read(10 * 1024 * 1024 + 1)
        if len(reference) > 10 * 1024 * 1024:
            raise ValueError('참조 이미지 크기 초과')
        from PIL import Image
        with Image.open(io.BytesIO(reference), formats=['PNG']) as decoded:
            decoded.verify()
        reference_image_bytes.append(reference)
    ordered_reference_digests = [hashlib.sha256(data).hexdigest() for data in reference_image_bytes]
    if expected_reference_sha256s is not None and ordered_reference_digests != list(expected_reference_sha256s):
        raise ValueError('실제 전송 참조의 SHA-256이 검토한 입력과 다릅니다.')
    key = read_api_key(key_path)
    receipt = directory / IMAGE_RECEIPT_FILENAME
    request_record = {'status': IMAGE_REQUEST_SUBMITTED, 'prompt': prompt, 'model': image_model_name, 'size': size, 'quality': quality,
                      'reference_path': reference_path, 'capture_request_id': capture_request_id, 'capture_job_id': capture_provenance['job_id'] if capture_provenance else None, 'capture_settings': capture_provenance['settings'] if capture_provenance else None,
                      'reference_sha256': ordered_reference_digests[0] if ordered_reference_digests and ordered_reference_paths is None else None}
    if ordered_reference_paths is not None:
        request_record.update(reference_paths=ordered_reference_paths, reference_sha256s=ordered_reference_digests)
    try:
        fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        existing = json.loads(receipt.read_text(encoding='utf-8'))
        if any(existing.get(name) != request_record.get(name) for name in ('prompt', 'model', 'size', 'quality', 'reference_path', 'capture_request_id', 'capture_job_id', 'capture_settings', 'reference_sha256', 'reference_paths', 'reference_sha256s')):
            raise ValueError('이미지 요청이 기존 접수와 다릅니다.')
        return image_status(directory)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(request_record, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    fields = {'model': image_model_name, 'prompt': prompt, 'size': size, 'quality': quality, 'n': 1, 'output_format': 'png'}
    if not reference_image_bytes:
        body = json.dumps(fields).encode('utf-8')
        content_type = 'application/json'
        endpoint = IMAGE_ENDPOINT
    else:
        import uuid
        boundary = uuid.uuid4().hex
        chunks = []
        for name, value in fields.items():
            chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode('utf-8'))
        for image_index, image_bytes in enumerate(reference_image_bytes, start=1):
            chunks.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="reference-{image_index}.png"\r\nContent-Type: image/png\r\n\r\n'.encode(), image_bytes, b'\r\n'])
        chunks.append(f'--{boundary}--\r\n'.encode())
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
        result = directory / IMAGE_RESULT_FILENAME
        image_fd = os.open(result, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(image_fd, 'wb') as stream:
            stream.write(image)
        request_record.update(status=IMAGE_REQUEST_COMPLETED, sha256=hashlib.sha256(image).hexdigest(), usage=data.get('usage'))
    except urllib.error.HTTPError as error:
        request_record.update(status=IMAGE_REQUEST_FAILED, error=f'OpenAI HTTP {error.code}')
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        request_record.update(status=IMAGE_REQUEST_UNKNOWN, error='요청 결과를 확인할 수 없습니다. 자동 재시도하지 않습니다.')
    temporary = directory / 'openai-image-request.tmp'
    temporary.write_text(json.dumps(request_record, ensure_ascii=False), encoding='utf-8')
    os.chmod(temporary, 0o600)
    os.replace(temporary, receipt)
    return image_status(directory)


def image_status(directory):
    directory = Path(directory)
    receipt = directory / IMAGE_RECEIPT_FILENAME
    if receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size > 30000:
        raise ValueError('이미지 요청 기록 없음')
    record = json.loads(receipt.read_text(encoding='utf-8'))
    result = directory / IMAGE_RESULT_FILENAME
    status = record.get('status')
    available = status == IMAGE_REQUEST_COMPLETED and not result.is_symlink() and result.is_file()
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
