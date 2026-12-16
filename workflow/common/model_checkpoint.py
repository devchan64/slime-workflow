"""공용 모델 파일 검사."""
import hashlib
import os


def verify_checkpoint(path, size, digest):
    if path.is_symlink() or not path.is_file():
        raise ValueError('인코더 파일을 확인할 수 없습니다.')
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        after = os.fstat(stream.fileno())
    if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            or before.st_size != size or actual != digest):
        raise ValueError('인코더 크기·해시가 다르거나 검사 중 변경됐습니다.')
    return before
