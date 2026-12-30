"""SAM 2.1 영상 분리 서비스와 독립 실행기가 공유하는 계약."""
from pathlib import Path
from workflow.common.cpu_job_files import REQUEST, STATE, STOP, LOCK, LOG, RUNNING, DONE, FAILED, CANCELED, CHUNK
SLOT = 'sam2.lock'


SERVICE = 'sam2'
EXPORT = 'sam-export'
MASKS = 'sam-masks'
PREVIEW = 'sam-preview'
ROOT = Path(__file__).resolve().parents[3]
MODEL = ROOT / '.model/sam2.1-hiera-small'
VIDEO = 'source.mp4'
OUTPUT_DIR = 'frames'
ARCHIVE = 'sam2.zip'
WORKER = 'workflow.generators.sam2.worker'
MAX_OBJECTS = 4
MAX_POINTS = 64
