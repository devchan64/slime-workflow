"""모델 서비스별 다운로드 이력과 전송량 표시."""
from workflow.common.model_download_contract import (
    DOWNLOAD_COMPLETED_STATE,
    DOWNLOAD_FAILED_STATE,
    DOWNLOAD_INTERRUPTED_STATE,
    DOWNLOAD_RUNNING_STATE,
    PARTIAL_VERIFICATION_STAGE,
    PREPARATION_COMPLETE_STAGE,
    PREPARING_STAGE,
    TERMINAL_DOWNLOAD_STATES,
)

DOWNLOAD_STATUS_LABELS = {
    DOWNLOAD_RUNNING_STATE: '진행 중',
    DOWNLOAD_COMPLETED_STATE: '완료',
    DOWNLOAD_FAILED_STATE: '실패',
    DOWNLOAD_INTERRUPTED_STATE: '중단됨',
}
LICENSE_DOWNLOAD_PREFIX = 'licenses/'

MODEL_DOWNLOAD_PREFIXES = {
    'minimax-h3-image-licenses': ('MiniMaxAI/MiniMax-H3-Image/LICENSE', 'MiniMaxAI/MiniMax-H3-Image/README.md', 'Comfy-Org/MiniMax-H3-Image/README.md', 'unsloth/MiniMax-H3-Image-FP8/README.md', 'unsloth/MiniMax-H3-Image-FP8/LICENSE', 'unsloth/MiniMax-H3-Image-FP8/NOTICE'),
    'minimax-h3-ref2va-licenses': ('MiniMaxAI/MiniMax-H3/LICENSE', 'MiniMaxAI/MiniMax-H3/README.md',
                                  'lightx2v/Minimax-h3-Turbo/LICENSE', 'lightx2v/Minimax-h3-Turbo/NOTICE', 'lightx2v/Minimax-h3-Turbo/README.md', 'Comfy-Org/MiniMax-H3-Image/README.md', 'MiniMaxAI/MiniMax-H3-Image/LICENSE'),
    'minimax-h3-i2v-licenses': ('MiniMaxAI/MiniMax-H3/LICENSE', 'MiniMaxAI/MiniMax-H3/README.md',
                               'lightx2v/Minimax-h3-Turbo/LICENSE', 'lightx2v/Minimax-h3-Turbo/NOTICE', 'lightx2v/Minimax-h3-Turbo/README.md', 'Comfy-Org/MiniMax-H3-Image/README.md', 'MiniMaxAI/MiniMax-H3-Image/LICENSE', 'Comfy-Org/MiniMax-H3/README.md'),
    'minimax-h3-int8-encoder': ('minimax-h3-int8-encoder/',),
    'animationgpt': ('animationgpt/',),
    'lightx2v-runtime': ('lightx2v-runtime/',),
    'dwpose': ('yzd-v/DWPose',),
    'kimodo': ('nvidia/Kimodo', 'McGill-NLP/LLM2Vec', 'ollama/llama3'),
    'music-minimax': ('music-minimax/demucs',),
    'music-heartmula': ('HeartMuLa/', 'heartmula/'),
    'sfx-dasheng-audiogen': ('mispeech/Dasheng-AudioGen', 'mispeech/dashengtokenizer', 'google/flan-t5-large'),
    'writer-agent': ('writer-agent/',),
    'hermes-model': ('hermes-agent/',),
    'prompt-translation': ('google/translategemma-4b-it',),
}

MODEL_LICENSE_PROFILES = {
    'animationgpt': 'animationgpt', 'hermes-model': 'hermes-model',
    'writer-agent': 'writer-model', 'kimodo': 'kimodo', 'dwpose': 'dwpose-pose',
    'prompt-translation': 'prompt-translation-model',
    'music-minimax': 'demucs-model',
    'music-heartmula': 'heartmula-model', 'sfx-dasheng-audiogen': 'dasheng-model',
    'minimax-h3-ref2va-licenses': 'minimax-h3-ref2va', 'minimax-h3-image-licenses': 'minimax-h3-image-licenses',
    'minimax-h3-i2v-licenses': 'minimax-h3-i2v-licenses',
}


def matches_model_download(model_service_name, model_name):
    if not isinstance(model_name, str):
        return False
    profile = MODEL_LICENSE_PROFILES.get(model_service_name)
    return bool((profile and model_name.startswith(LICENSE_DOWNLOAD_PREFIX + profile + '/')) or
                model_name.startswith(MODEL_DOWNLOAD_PREFIXES[model_service_name]))


def _progress_text(record: dict) -> str:
    """부분 검증 중에는 기존 파일 크기를 우선하고 이전 기록은 전체 크기를 기준으로 표시한다."""
    received = record.get('bytes', 0)
    total = record.get('total_bytes')
    if total:
        progress = f'{received / total * 100:.1f}% ({received:,} / {total:,}바이트)'
    else:
        progress = f'{received:,}바이트 · 전체 크기 확인 중'

    if record['status'] == DOWNLOAD_COMPLETED_STATE:
        if not total:
            progress = '모델 준비 상태 확인' if record.get('stage') == PREPARATION_COMPLETE_STAGE else '크기 정보 없음'
        elif received != total:
            progress = '전송량 기록 불일치 · 파일 준비 상태 확인'

    if record.get('stage') != PARTIAL_VERIFICATION_STAGE:
        return progress
    existing = record.get('existing_bytes')
    if isinstance(existing, int) and existing > 0:
        return (f'기존 부분 {existing:,}바이트 보존 · 검증 {received / existing * 100:.1f}% '
                f'({received:,} / {existing:,}바이트)')
    return f'검증한 데이터 {received:,}바이트 · 전체 파일 기준 {progress}'


def _resume_suffix(record: dict) -> str:
    resumed = record.get('resumed_bytes')
    if resumed is None and record['status'] != DOWNLOAD_RUNNING_STATE:
        return ''
    amount = f'{resumed:,}바이트' if resumed is not None else '확인 불가'
    label = '시작 시 검증 지점' if record.get('stage') == PARTIAL_VERIFICATION_STAGE else '시작 시 이어받은 바이트'
    return f' · {label} {amount}'


def format_model_download_status(current_status_values, model_service_name):
    """최신순 기록에서 서비스의 진행 중 작업 전부와 가장 최근 종료 건 하나를 표시한다."""
    matching = [record for record in current_status_values if matches_model_download(model_service_name, record.get('model'))]
    active = [record for record in matching if record.get('status') == DOWNLOAD_RUNNING_STATE]
    recent = [record for record in matching if record.get('status') in TERMINAL_DOWNLOAD_STATES]
    lines = []
    for record in active + recent[:1]:
        status = record['status']
        label = DOWNLOAD_STATUS_LABELS[status]
        if status == DOWNLOAD_COMPLETED_STATE and record.get('integrity_warning'):
            label = '호출 완료 · 확인 필요'
        stage = record.get('stage', PREPARING_STAGE)
        lines.append(f"- {record['model']} · {label} · {stage} · {_progress_text(record)}{_resume_suffix(record)}")
        if record.get('backup_warning'):
            lines.append('백업 확인: ' + str(record['backup_warning']))
        if record.get('integrity_warning'):
            lines.append('파일 확인: ' + str(record['integrity_warning']))
    return '\n'.join(lines) if lines else '진행 중인 다운로드와 최근 결과가 없습니다.'
