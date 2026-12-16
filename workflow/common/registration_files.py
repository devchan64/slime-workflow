"""등록 요청 전 파일 교체와 명시적 거절 시 복원. 호출자는 registration_edit 잠금을 유지한다."""
from contextlib import contextmanager
import os
from stat import S_IMODE
from tempfile import NamedTemporaryFile

from workflow.common.asset_registrations import RegistrationPending


def install_file(path, original, updated):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        try:
            temporary.write(updated)
            temporary.flush()
            mode = 0o644 if original is None else S_IMODE(path.lstat().st_mode)
            os.fchmod(temporary.fileno(), mode)
            os.fsync(temporary.fileno())
            identity = os.fstat(temporary.fileno())
            if original is None:
                # 등록 직전 같은 이름으로 만들어진 파일도 덮어쓰지 않는다.
                os.link(temporary.name, path)
            else:
                if path.is_symlink() or path.read_bytes() != original:
                    raise ValueError('저장 전 원본 변경 ' + str(path))
                os.replace(temporary.name, path)
            return identity
        finally:
            if os.path.exists(temporary.name):
                os.unlink(temporary.name)


@contextmanager
def registration_files(changes):
    written = {}
    try:
        for path, (original, updated) in changes.items():
            written[path] = install_file(path, original, updated)
        yield
    except RegistrationPending:
        # DB 커밋 가능성이 있으므로 원본과 잠금을 전달 기록과 함께 유지한다.
        raise
    except Exception as error:
        failed = []
        for path, identity in reversed(written.items()):
            original, updated = changes[path]
            try:
                if not os.path.samestat(identity, path.lstat()) or path.read_bytes() != updated:
                    failed.append(str(path))
                elif original is None:
                    path.unlink()
                else:
                    install_file(path, updated, original)
            except (OSError, ValueError):
                failed.append(str(path))
        if failed:
            raise RuntimeError('외부 변경 또는 복원 실패로 파일 확인 필요: ' + ', '.join(failed)) from error
        raise
