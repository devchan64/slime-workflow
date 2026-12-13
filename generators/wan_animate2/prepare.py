"""고정된 공식 모델을 .model에 준비하고 전체 파일 해시를 기록한다."""
import fcntl
import hashlib
import sys
import subprocess
import threading
from datetime import datetime
from pathlib import Path
if __name__ == '__main__' and not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from workflow.common.generation_records import write_record_atomically
from generators.wan_animate2.contracts import ANIMATE_MODEL_DIRECTORY, ANIMATE_MODEL_IDENTIFIER, ANIMATE_MODEL_REVISION, ANIMATE_RUNTIME_DIRECTORY, ANIMATE_RUNTIME_REVISION


def prepare_animate_models():
    raise ValueError('Wan 모델 준비 기능은 폐기되었습니다.')


def download_animate_pinned_assets():
    raise ValueError('Wan 모델 준비 기능은 폐기되었습니다.')

if __name__=='__main__':
    prepare_animate_models()
