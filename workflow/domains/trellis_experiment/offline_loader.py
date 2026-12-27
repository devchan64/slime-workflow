"""Resolve retained TRELLIS 1 and DINOv2 model locations."""
import json
from pathlib import Path

MODEL_VERIFIED = 'verified'
DINO_SHA256 = "36e4deffbaef061a2576705b0c36f93621e2ae20bf6274694821b0b492551b51"
WORKFLOW_ROOT = Path(__file__).resolve().parents[3]
DINO_FILENAME = 'dinov2_vitl14_reg4_pretrain.pth'
TRELLIS_ID = 'microsoft/TRELLIS-image-large'
TRELLIS_REVISION = '25e0d31ffbebe4b5a97464dd851910efc3002d96'


def resolve_trellis_model(model_root=None):
    root = Path(model_root) if model_root is not None else WORKFLOW_ROOT / '.model'
    candidate = root / 'models' / 'trellis-image-large'
    marker = candidate / '.catalog-migration.json'
    original = root / 'trellis-image-large'
    retained = root.parent / '.local/model-catalog/retained/trellis-image-large/original'
    def fallback():
        if original.is_dir() and not original.is_symlink():
            return original
        if retained.is_dir() and not any(p.is_symlink() for p in (retained, *retained.parents)):
            return retained
        return original
    try:
        if candidate.parent.is_symlink() or candidate.is_symlink() or marker.is_symlink() or marker.stat().st_size > 4096:
            return fallback()
        record = json.loads(marker.read_text(encoding='utf-8'))
        if (record.get('schema_version') == 1 and record.get('model_id') == TRELLIS_ID
                and record.get('revision') == TRELLIS_REVISION and record.get('state') == MODEL_VERIFIED
                and (candidate / 'pipeline.json').is_file() and not (candidate / 'pipeline.json').is_symlink()):
            return candidate
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return fallback()


def resolve_dino_weights(model_root=None):
    root = Path(model_root) if model_root is not None else WORKFLOW_ROOT / '.model'
    new_parent = root / 'models' / 'trellis-dinov2'
    candidate = new_parent / DINO_FILENAME
    if (not new_parent.parent.is_symlink() and not new_parent.is_symlink()
            and not candidate.is_symlink() and candidate.is_file()):
        return candidate
    original = root / 'trellis-dinov2' / DINO_FILENAME
    if original.is_file() and not original.is_symlink():
        return original
    retained = root.parent / '.local/model-catalog/retained/trellis-dinov2/original' / DINO_FILENAME
    if (not retained.is_symlink() and not retained.parent.is_symlink()
            and not retained.parent.parent.is_symlink() and retained.is_file()):
        return retained
    return original
