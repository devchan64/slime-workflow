"""레거시 Agent Hub 호환용 피어 어댑터 재노출.

공식 peer.py와 동일한 샌드박스·비공개 경로·재귀 차단 정책을 공유한다.
"""
from ..peer import *  # noqa: F401,F403
