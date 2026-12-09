"""기존 import 경로 호환. 원본은 헤르메스 문서 도메인에 있다."""
import sys
from workflow.domains.hermes_agent.documents import story_consistency as document_module
sys.modules[__name__] = document_module
