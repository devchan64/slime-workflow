"""Build a private baseline ledger, including its sibling SQLite directory."""
from hashlib import sha256
from pathlib import Path
from PIL import Image
from workflow.common.baseline_ledger import save_baseline


def baseline_sheet(directory, name, size, columns, rows, **metadata):
    root = Path(directory) / 'baseline'
    key = 'player/default/' + name
    image = root / key
    image.parent.mkdir(parents=True)
    Image.new('RGB', size, 'white').save(image)
    count = columns * rows
    metadata['layout'] = dict(columns=columns, rows=rows, frame_count=count)
    frames = [{'frameId': f'frame.{i}'} for i in range(count)]
    save_baseline(root, key, metadata, dict(sha256=sha256(image.read_bytes()).hexdigest(), frames=frames))
    return root, key
