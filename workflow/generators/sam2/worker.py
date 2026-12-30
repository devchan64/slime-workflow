"""게이트웨이가 잠금을 전달한 SAM 2.1 작업 한 건을 CPU에서 수행한다."""
import json
import sys
import time
import traceback
import zipfile

from workflow.common.generation_storage import resolve_generation_paths
from workflow.common.video_sam2 import MANIFEST, digest, extract
from . import contract as c
from .progress import Progress


class Canceled(Exception):
    pass


def run(job):
    state = json.loads((job / c.STATE).read_text())
    output = job / c.OUTPUT_DIR
    reporter = Progress(job, state)

    def check_cancel():
        if (job / c.STOP).exists():
            raise Canceled()

    def progress(count):
        check_cancel()
        reporter.update(count)

    reporter.start()
    try:
        check_cancel()
        if digest(job / c.VIDEO) != state['source']:
            raise ValueError('접수한 원본의 해시가 다릅니다.')
        extract(job / c.VIDEO, c.MODEL, state['frames'], state['objects'], output, progress)
        manifest = json.loads((output / MANIFEST).read_text())
        missing = [i for i, areas in enumerate(manifest['areas'], 1) if not all(areas)]
        with zipfile.ZipFile(job / c.ARCHIVE, 'x') as archive:
            for file in sorted(output.iterdir()):
                check_cancel()
                archive.write(file, file.name)
        checksum = digest(job / c.ARCHIVE)
        check_cancel()
        state.update(status=c.DONE, missing=missing, sha256=checksum, bytes=(job / c.ARCHIVE).stat().st_size)
    except Canceled:
        state.update(status=c.CANCELED)
    except Exception as error:
        traceback.print_exc()
        state.update(status=c.FAILED, error=str(error)[:500])
    finally:
        if state['status'] != c.DONE:
            (job / c.ARCHIVE).unlink(missing_ok=True)
        state.update(finished=time.time())
        reporter.finish()


if __name__ == '__main__':
    from workflow.common.cpu_generation import ID_PATTERN
    identifier = sys.argv[1]
    if not ID_PATTERN.fullmatch(identifier):
        raise ValueError('작업 ID 형식 오류')
    run(resolve_generation_paths(c.ROOT, c.SERVICE)[0] / identifier)
