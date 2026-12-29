"""공용 큐와 이미지 워커가 같은 가중치·설정 파일을 확인한다."""
from dataclasses import dataclass

IMAGE_WORKER_PATH = 'generators/minimax_h3_image/worker.py'
IMAGE_RESERVATION_MIB = 80 * 1024
BACKEND_SOURCE_DIRECTORY = 'backend/core/inference'
BACKEND_SOURCE_NAMES = ('video_minimax_h3_te.py', 'diffusion_prequant.py')


def image_model_identity():
    from generators.minimax_h3_image.contracts import RUNTIME, current_files, image_runtime_files

    identity_file_records = []
    for model_file_path, expected_file_size in current_files():
        if model_file_path.is_symlink() or model_file_path.stat().st_size != expected_file_size:
            raise ValueError('이미지 가중치 파일 변경')
        identity_file_records.append(model_file_path)
    identity_file_records.extend(image_runtime_files())
    identity_file_records.extend(RUNTIME / BACKEND_SOURCE_DIRECTORY / source_file_name
                                 for source_file_name in BACKEND_SOURCE_NAMES)
    model_file_versions = []
    for model_file_path in identity_file_records:
        current_file_stat = model_file_path.stat()
        model_file_versions.append((str(model_file_path.resolve(strict=True)), current_file_stat.st_dev,
                                    current_file_stat.st_ino, current_file_stat.st_size, current_file_stat.st_ctime_ns))
    return tuple(model_file_versions)


@dataclass
class ImageModelCache:
    """한 워커에 한 세트만 보존한다. 실패하면 워커가 종료되어 다음 작업에 전달되지 않는다."""
    loaded_file_versions: tuple | None = None
    loaded_image_models: tuple | None = None

    def acquire_image_models(self, load_verified_models):
        current_file_versions = image_model_identity()
        if self.loaded_image_models is not None:
            if self.loaded_file_versions != current_file_versions:
                raise ValueError('인계 중 이미지 모델 파일 변경')
            return self.loaded_image_models, True
        verified_image_models = load_verified_models()
        if current_file_versions != image_model_identity():
            raise ValueError('적재 중 이미지 모델 파일 변경')
        self.loaded_file_versions = current_file_versions
        self.loaded_image_models = verified_image_models
        return verified_image_models, False
