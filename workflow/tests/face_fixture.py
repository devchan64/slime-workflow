"""Fixed geometry for motion tests independent of the current player artwork."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
import yaml

from generators.kimodo import reference_face_anchors as anchors


def install_face_fixture(case):
    parent = anchors.KIMODO_CONFIG_ROOT.parents[2]
    scratch = parent / '.tmp' / 'test'
    scratch.mkdir(parents=True, exist_ok=True)
    root = Path(case.enterContext(TemporaryDirectory(dir=scratch)))
    image = root / 'test-face.png'
    Image.new('RGB', (100, 100), 'white').save(image)
    config = {
        'schema_version': 1, 'source_generation': 'synthetic', 'limitations': ['unit test'],
        'reference_image': image.relative_to(parent).as_posix(),
        'reference_sha256': sha256(image.read_bytes()).hexdigest(),
        'front_points': dict(nose=[50, 20], right_eye=[45, 17], left_eye=[55, 17],
                             right_ear=[40, 18], left_ear=[60, 18], right_shoulder=[30, 35],
                             left_shoulder=[70, 35], right_hip=[40, 85], left_hip=[60, 85]),
        'profile_points': dict(nose=[65, 20], right_eye=[60, 17], right_ear=[50, 18]),
    }
    path = root / 'anchors.yaml'
    path.write_text(yaml.safe_dump(config))
    case.enterContext(patch.object(anchors, 'REFERENCE_FACE_CONFIG_PATH', path))
    return image
