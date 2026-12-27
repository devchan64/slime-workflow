"""명시적으로 승인한 호스트 작업 한 건을 이미지 브리지로 전달한다."""
import hashlib
import io
import json
import os
import re
from pathlib import Path

from .openai_bridge import chat_key_path
from .openai_image import (
    IMAGE_RECEIPT_FILENAME, IMAGE_RESULT_FILENAME, IMAGE_REQUEST_COMPLETED,
    IMAGE_MODEL, JOB_PATTERN, MAX_IMAGE_PROMPT_BYTES, MAX_RESPONSE,
    SUPPORTED_IMAGE_QUALITIES, SUPPORTED_IMAGE_SIZES, generate_image,
    image_status, read_explicit_png_reference,
)

WORKFLOW_ROOT_PATH = Path(__file__).resolve().parents[3]
OPENAI_CLI_JOB_ROOT = WORKFLOW_ROOT_PATH / '.local/generation-history/openai-image/jobs'


def resolve_image_job_path(job_identifier):
    if not isinstance(job_identifier, str) or not JOB_PATTERN.fullmatch(job_identifier):
        raise ValueError('작업 ID 형식은 YYYY-MM-DD_HH-MM-SS-<소문자 16진수 8자리>입니다.')
    job_path = OPENAI_CLI_JOB_ROOT / job_identifier[:19] / job_identifier
    if job_path.resolve() != job_path:
        raise ValueError('작업 경로에 심볼릭 링크를 사용할 수 없습니다.')
    return job_path


def read_host_image_status(job_identifier):
    job_path = resolve_image_job_path(job_identifier)
    if not job_path.is_dir():
        raise ValueError('이미지 작업을 찾을 수 없습니다.')
    receipt_path = job_path / IMAGE_RECEIPT_FILENAME
    result_record = {'job_id': job_identifier, 'job_path': str(job_path), 'receipt_path': None, 'image_path': None}
    if not os.path.lexists(receipt_path):
        return {**result_record, 'status': 'reserved', 'message': '브리지 영수증 없음. 같은 작업 ID로 재제출할 수 없습니다.'}
    status_record = image_status(job_path)
    result_record.update(status=status_record['status'], message=status_record['message'], receipt_path=str(receipt_path))
    if status_record['status'] == IMAGE_REQUEST_COMPLETED:
        image_path = job_path / IMAGE_RESULT_FILENAME
        if not status_record['image'] or image_path.stat().st_size > MAX_RESPONSE:
            raise ValueError('완료 영수증의 원본 PNG를 확인할 수 없습니다.')
        image_checksum = hashlib.sha256(image_path.read_bytes()).hexdigest()
        receipt_record = json.loads(receipt_path.read_text(encoding='utf-8'))
        if image_checksum != receipt_record.get('sha256'):
            raise ValueError('원본 PNG와 완료 영수증의 SHA-256이 다릅니다.')
        result_record.update(image_path=str(image_path), image_sha256=image_checksum)
    return result_record


def execute_host_image_generation(job_id, prompt_file, reference_paths, size, quality, submit, expect_plan_sha256):
    job_path = resolve_image_job_path(job_id)
    if submit and os.path.lexists(job_path):
        raise ValueError('이미 예약되거나 접수한 작업입니다. 재제출하지 말고 status를 확인하세요.')
    if size not in SUPPORTED_IMAGE_SIZES or quality not in SUPPORTED_IMAGE_QUALITIES:
        raise ValueError('이미지 크기 또는 품질 오류')
    if (not isinstance(reference_paths, list) or any(not isinstance(path, str) for path in reference_paths)
            or len(reference_paths) > 4 or len(set(reference_paths)) != len(reference_paths)):
        raise ValueError('참조는 중복 없는 PNG 0~4장이어야 합니다.')
    if (type(submit) is not bool or (submit and (not isinstance(expect_plan_sha256, str)
            or not re.fullmatch(r'[0-9a-f]{64}', expect_plan_sha256))) or (not submit and expect_plan_sha256 is not None)):
        raise ValueError('--submit과 사전 검증에서 얻은 --expect-plan-sha256을 함께 지정하세요.')
    prompt_path = Path(prompt_file)
    if not prompt_path.is_file():
        raise ValueError('프롬프트는 UTF-8 일반 파일이어야 합니다.')
    with prompt_path.open('rb') as prompt_stream:
        prompt_bytes = prompt_stream.read(MAX_IMAGE_PROMPT_BYTES + 1)
    prompt_text = prompt_bytes.decode('utf-8')
    if not prompt_text.strip() or len(prompt_bytes) > MAX_IMAGE_PROMPT_BYTES:
        raise ValueError('프롬프트가 비어 있거나 최대 UTF-8 바이트 수를 초과했습니다.')
    reference_metadata = []
    reference_payloads = []
    if reference_paths:
        from PIL import Image
        for reference_path in reference_paths:
            try:
                reference_bytes = read_explicit_png_reference(reference_path)
                with Image.open(io.BytesIO(reference_bytes), formats=['PNG']) as reference_image:
                    reference_image.load()
            except (OSError, RuntimeError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
                raise ValueError(f'참조 PNG 검증 실패: {reference_path}: {error}') from None
            reference_metadata.append({'path': reference_path, 'sha256': hashlib.sha256(reference_bytes).hexdigest()})
            reference_payloads.append(reference_bytes)
    plan_record = dict(job_id=job_id, model=IMAGE_MODEL, size=size, quality=quality, n=1, output_format='png',
                       prompt_sha256=hashlib.sha256(prompt_bytes).hexdigest(), references=reference_metadata)
    plan_bytes = json.dumps(plan_record, ensure_ascii=False, sort_keys=True).encode('utf-8')
    plan_record['plan_sha256'] = hashlib.sha256(plan_bytes).hexdigest()
    if not submit:
        return {'status': 'preflight', **plan_record}
    if plan_record['plan_sha256'] != expect_plan_sha256:
        raise ValueError('입력 계획 SHA-256이 사전 검증과 다릅니다.')

    # 디렉터리의 독점 생성이 접수 예약이다. 비정상 종료 뒤에도 자동으로 재시도하지 않는다.
    job_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        job_path.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError('이미 예약되거나 접수한 작업입니다. 재제출하지 말고 status를 확인하세요.') from None
    with (job_path / 'openai-image-plan.json').open('x', encoding='utf-8') as plan_stream:
        json.dump(plan_record, plan_stream, ensure_ascii=False, indent=2)
        plan_stream.write('\n')
        plan_stream.flush()
        os.fsync(plan_stream.fileno())
    staged_path_values = []
    for reference_index, reference_bytes in enumerate(reference_payloads, 1):
        staged_path = job_path / f'reference-{reference_index}.png'
        with staged_path.open('xb') as staged_stream:
            staged_stream.write(reference_bytes)
        staged_path_values.append(str(staged_path))
    bridge_payload = {'prompt': prompt_text, 'size': size, 'quality': quality}
    if staged_path_values:
        bridge_payload['reference_paths'] = staged_path_values
    generate_image(job_path, chat_key_path(WORKFLOW_ROOT_PATH), bridge_payload, workspace=job_path,
                   user_prompt='\n'.join(staged_path_values),
                   expected_reference_sha256s=[entry['sha256'] for entry in reference_metadata])
    return read_host_image_status(job_id)
