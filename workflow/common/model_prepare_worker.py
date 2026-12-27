"""공용 모델 준비 작업자: 게이트웨이와 별도 프로세스에서 고정된 준비 함수를 실행한다."""
from workflow.common.management_commands import (
    HERMES_MODEL_SERVICE,
    MODEL_PREPARATION_FAILED,
    MODEL_PREPARATION_RUNNING,
)
from workflow.common.model_prepare_contract import (
    LICENSES_ONLY_OPTION,
    LOCK_FD_OPTION,
    PROFILE_OPTION,
    STATUS_PATH_OPTION,
)
from workflow.common.preparation_contract import MODEL_PREPARATION_COMPLETED
import argparse
import importlib
import os
from pathlib import Path
import traceback

from workflow.common.generation_records import write_record_atomically

MODEL_PREPARATION_PROFILES = {
    'minimax-h3-ref2va': (),  # 모델 준비는 지원하지 않으며 등록 문서만 준비한다.
    'minimax-h3-image-licenses': (),  # 모델 준비는 지원하지 않으며 등록 문서만 준비한다.
    'minimax-h3-i2v-licenses': (),  # 공유 VAE와 Turbo 문서만 준비한다.
    'minimax-h3-int8-encoder': (('generators.minimax_h3.assets', 'prepare_int8_encoder_from_backup'),),
    'animationgpt': (('workflow.common.animationgpt_model_download', 'prepare_animationgpt_model_files'),
                     ('workflow.common.animationgpt_model_download', 'prepare_author_t5_model_files'),
                     ('workflow.common.animationgpt_model_download', 'prepare_author_weight')),
    HERMES_MODEL_SERVICE: (('workflow.common.hermes_model_download', 'prepare_hermes_model_files'),),
    'kimodo': (('generators.kimodo.prepare', 'prepare_kimodo_assets'),),
    'lightx2v-runtime': (('workflow.common.lightx2v_runtime','prepare'),),
    'dwpose-pose': (('generators.dwpose.prepare', 'prepare_dwpose_model_files'),),
    'writer-model': (('generators.writer_agent.prepare', 'prepare_writer_model_files'),),
    'heartmula-model': (),  # 과거 라이선스 문서만 유지한다.
    'demucs-model': (),  # 실제 가중치는 demucs-runtime에서 검증한다.
    'dasheng-model': (('workflow.common.audio_model_download', 'download_dasheng_model_files'),),
    'prompt-translation-model': (('generators.prompt_translation.prepare', 'prepare_translation_model'),),
}


def run_registered_model_preparation():
    current_parser_value = argparse.ArgumentParser()
    current_parser_value.add_argument(PROFILE_OPTION, required=True, choices=tuple(MODEL_PREPARATION_PROFILES))
    current_parser_value.add_argument(STATUS_PATH_OPTION, type=Path, required=True)
    current_parser_value.add_argument(LOCK_FD_OPTION, type=int, required=True)
    current_parser_value.add_argument(LICENSES_ONLY_OPTION, action='store_true')
    current_argument_values = current_parser_value.parse_args()
    with os.fdopen(current_argument_values.lock_fd, 'a'):
        write_record_atomically(current_argument_values.status_path, {'status': MODEL_PREPARATION_RUNNING})
        try:
            if not current_argument_values.licenses_only:
                for current_module_name, current_function_name in MODEL_PREPARATION_PROFILES[current_argument_values.profile]:
                    getattr(importlib.import_module(current_module_name), current_function_name)()
            from workflow.common.model_licenses import prepare_model_licenses
            prepare_model_licenses(current_argument_values.profile)
        except BaseException:
            traceback.print_exc()
            write_record_atomically(current_argument_values.status_path, {'status': MODEL_PREPARATION_FAILED})
            raise
        else:
            write_record_atomically(current_argument_values.status_path, {'status': MODEL_PREPARATION_COMPLETED})


if __name__ == '__main__':
    run_registered_model_preparation()
