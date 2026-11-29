"""Verified, fixed-origin Wan 2.1 video model downloads."""
import hashlib


def inspect_files(directory, entries):
    for relative, _, _, _, size, digest in entries:
        path = directory / relative
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
                return False
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                    return False
        except OSError:
            return False
    return True
