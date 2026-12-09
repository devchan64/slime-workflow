"""기존 import 경로 호환. 원본은 헤르메스 문서 도메인에 있다."""
import sys
if __name__ == '__main__':
    import runpy
    runpy.run_module('workflow.domains.hermes_agent.documents.prepare', run_name='__main__')
else:
    from workflow.domains.hermes_agent.documents import prepare as document_module
    sys.modules[__name__] = document_module
