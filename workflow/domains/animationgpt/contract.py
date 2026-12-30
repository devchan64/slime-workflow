"""기존 모델 준비 서비스에 연결한 CPU 생성 계약."""
from pathlib import Path

SERVICE = 'animationgpt'
ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / '.local/animationgpt/upstream'
LEGACY_PYTHON = '.local/animationgpt-legacy/venv/bin/python'
LEGACY = ROOT / LEGACY_PYTHON
PYTHON = ROOT / '.venv/bin/python'
SLOT = 'animationgpt.lock'
WORKER = 'workflow.domains.animationgpt.generate'
EXPORT = 'motion-export'
PREVIEW = 'motion-preview'
ARCHIVE = 'motion.zip'
RESULT = 'result'
JOINTS = 'joints.npy'
POSE = 'pose/pose-001.mp4'
PHASES = ('입력·모델 검증', '모션 추론', '포즈 투영', '결과 압축')
TAG = 'history_tag'
