"""고정 Fun Control 모델을 다운로드하고 공용 실행 자산을 확인한다."""
import shutil
import hashlib
import fcntl
import os
import subprocess
import sys
import threading
import traceback
from datetime import datetime

from generators.wan_fun.contracts import FUN_MODEL_FILES, FUN_MODEL_IDENTIFIER, FUN_MODEL_REVISION, FUN_RUNTIME_DIRECTORY, FUN_WORKSPACE_ROOT, inspect_fun_assets, fun_model_path

FUN_MODEL_DIRECTORY = FUN_WORKSPACE_ROOT / '.model/wan22-fun-control'
FUN_PREPARE_LOG_DIRECTORY = FUN_WORKSPACE_ROOT / '.tmp/test/wan22-fun-control-prepare'
FUN_SHARED_MODEL_SOURCES = {
    'encoder': ('Comfy-Org/Wan-2.1', '2bb519992ec7fb8ca66f6807335f67a92bf13e0b', 'split_files/text_encoders/umt5_xxl_fp16.safetensors', '7b8850f1961e1cf8a77cca4c964a358d303f490833c6c087d0cff4b2f99db2af'),
    'vae': ('Comfy-Org/Wan-2.1', '2bb519992ec7fb8ca66f6807335f67a92bf13e0b', 'split_files/vae/wan_2.1_vae.safetensors', '2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b'),
}
FUN_RUNTIME_SOURCES = {
    'ComfyUI': ('https://github.com/Comfy-Org/ComfyUI.git', 'b8730510db30c8858e1e5d8e126ef19eac395560'),
}
FUN_DIFFUSION_HASHES = {'high': 'e4be07ca25d67aaf3461ef87fbb5ad8762f602a5efa620aea9dc250ac2747a9d',
                        'low': 'd82bc21cd703e089eee4f6fabc25e90ebbd00965623fdc5e83d46d01dbeac2c3'}


def restore_missing_fun_asset(path, expected_hash, expected_size):
    """Restore absent pinned bytes without changing an existing installation."""
    if path.exists() or path.is_symlink():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    from workflow.common.model_backup_restore import restore_verified_backup
    return restore_verified_backup(path, expected_hash, expected_size)


def download_fun_control_models():
    raise ValueError('Wan 모델 준비 기능은 폐기되었습니다.')


def prepare_fun_control_models():
    raise ValueError('Wan 모델 준비 기능은 폐기되었습니다.')


if __name__ == '__main__':
    prepare_fun_control_models()
