"""채택된 battle 렌더러 단독 복원 명령."""
import argparse
from pathlib import Path

if __package__:
    from workflow.renderer_release import FILES, VENDORS, read_bundle, replace_file
else:
    from renderer_release import FILES, VENDORS, read_bundle, replace_file

RENDERER_VENDOR_DIRECTORY = VENDORS['battle']
RENDERER_EXPECTED_FILES = FILES['battle']


def install_renderer_bundle(current_source_directory):
    payload = read_bundle('battle', current_source_directory, RENDERER_VENDOR_DIRECTORY)
    for path, data in payload.items():
        replace_file(path, data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    install_renderer_bundle(parser.parse_args().source)
