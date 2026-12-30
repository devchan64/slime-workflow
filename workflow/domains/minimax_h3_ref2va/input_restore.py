"""Ref2VA 작업의 저장 입력을 무결성 확인 후 복원한다."""
from workflow.generators.minimax_h3_ref2va.attention_backend import BACKEND_FIELD, backend_name
from workflow.common.video_masks import MASK_FIELD, read_snapshot
from workflow.generators.minimax_h3_ref2va.vanish import VANISH_FIELD
from generators.minimax_h3.video_contract import DIFFUSERS_STEPS, EDIT_VIDEO_FILENAME, inference_steps
import base64
import os
import stat
from pathlib import Path
from workflow.common.video_attachment_verification import verify_saved_video_attachments
from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier, read_bounded_delegation_record
from workflow.generators.minimax_h3_ref2va.contracts import MAX_VIDEO_BYTES, validate_request


def load_saved_input(root, job):
    root = Path(root)
    if not validate_service_job_identifier('minimax-h3-ref2va', job):
        raise ValueError('작업 ID가 올바르지 않습니다.')
    directory = root / job
    if root.is_symlink() or directory.is_symlink() or not directory.is_dir() or directory.resolve().parent != root.resolve():
        raise ValueError('작업 폴더를 확인할 수 없습니다.')
    saved = read_bounded_delegation_record(directory / 'request.json')
    verify_saved_video_attachments(directory, saved, ('edit_video',))
    descriptor = os.open(directory / EDIT_VIDEO_FILENAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as video:
        before = os.fstat(video.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_VIDEO_BYTES:
            raise ValueError('영상 사본을 확인할 수 없습니다.')
        content = video.read(MAX_VIDEO_BYTES + 1)
        after = os.fstat(video.fileno())
    import hashlib
    if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            or hashlib.sha256(content).hexdigest() != saved.get('edit_video_sha256')):
        raise ValueError('영상 사본이 변경되었습니다.')
    from workflow.domains.image.three_reference_generation import verify_reference_snapshots
    verify_reference_snapshots(directory, saved)
    images = [base64.b64encode((directory / name).read_bytes()).decode('ascii') for name in saved['references']]
    fields = ('action', 'prompt', 'width', 'height', 'frames', 'steps', 'seed')
    request = {key: saved[key] for key in fields}
    if 'history_tag' in saved:
        request['history_tag']=saved['history_tag']
    if BACKEND_FIELD in saved:
        request[BACKEND_FIELD] = backend_name(saved)
    if VANISH_FIELD in saved:
        request[VANISH_FIELD] = saved[VANISH_FIELD]
    if 'motion_repair_weight' in saved:
        request['motion_repair_weight']=saved['motion_repair_weight']
    if 'text_encoder_offload' in saved:
        request['text_encoder_offload']=saved['text_encoder_offload']
    if 'turbo' in saved:
        request['turbo']=saved['turbo']
    request['steps'] = inference_steps(saved)
    request['step_convention'] = DIFFUSERS_STEPS
    request.update(images=images, edit_video=base64.b64encode(content).decode('ascii'))
    edit = read_snapshot(directory, saved)
    if edit is not None:
        request[MASK_FIELD] = edit
    validate_request(request)
    return {'id': job, 'request': request}
