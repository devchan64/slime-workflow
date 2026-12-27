"""보관된 HeartMuLa 모델 준비 기록의 경로와 출처만 해석한다."""
from generators.music.audio_layout import AUDIO_RUNTIME_DIRECTORY, shared_model_root
from pathlib import Path
from generators.music.receipt_layout import HEART_BUNDLE, HEART_CODEC, HEART_COMPONENT_DIRECTORIES, HEART_MODEL

HEARTMULA_SOURCE_REVISIONS = (
    ('HeartMuLa/HeartMuLaGen','2e18e01702011f4f7dc8642b6260967df62417ea',HEART_BUNDLE),
    ('HeartMuLa/HeartMuLa-oss-3B-happy-new-year','41f6fc68490e11dc43fdabaa6b5767946408c903',f'{HEART_BUNDLE}/{HEART_MODEL}'),
    ('HeartMuLa/HeartCodec-oss-20260123','f889dab0532cfa4bf459f2a3367eb6d346b8eeda',f'{HEART_BUNDLE}/{HEART_CODEC}'),
)

def resolve_heart_component(model_root, component):
    model_root = Path(model_root)
    if component not in HEART_COMPONENT_DIRECTORIES:
        raise ValueError('지원하지 않는 HeartMuLa 구성 요소')
    legacy = model_root/HEART_BUNDLE/component
    project_root = shared_model_root(model_root)
    if project_root is not None:
        separate = project_root / HEART_COMPONENT_DIRECTORIES[component]
        if legacy.exists() and separate.exists():
            raise ValueError('모델이 두 위치에 있습니다.')
        if separate.is_symlink():
            raise ValueError('HeartCodec 모델 경로에 심볼릭 링크를 사용할 수 없습니다.')
        if separate.is_dir():
            return separate
        if model_root.parent.name == AUDIO_RUNTIME_DIRECTORY and not legacy.exists():
            return separate
    return legacy


def resolve_heartcodec_directory(model_root):
    return resolve_heart_component(model_root, HEART_CODEC)


def resolve_heart_bundle(model_root):
    model_root = Path(model_root)
    legacy = model_root/HEART_BUNDLE
    if model_root.parent.name == AUDIO_RUNTIME_DIRECTORY:
        installed = model_root.parents[2]/'.model/heartmula-oss-3b/generation'
        if legacy.exists() and installed.exists():
            raise ValueError('HeartMuLa 설정이 두 위치에 있습니다.')
        if installed.is_symlink():
            raise ValueError('HeartMuLa 설정 경로에 심볼릭 링크를 사용할 수 없습니다.')
        if installed.is_dir(): return installed
        if not legacy.exists(): return installed
    return legacy
