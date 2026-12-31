"""프로젝트 내부의 명시적으로 등록한 읽기 전용 검수본만 공개한다."""

import base64
import hashlib
import json
import re

from . import display_glb
from .geometry import parse_binary_model
from .modeling import inspect_model_structure

INDEX = "studio-reviews.json"
FIELD = "reviewId"
MODEL = "model"
COMPARISON = "comparison"
ALLOWED = re.compile(r"(?:reviews/r\d+\.\d+|comparison-r\d+\.\d+(?:/[\w-]+)?)/[\w.-]+")
SUFFIX = {MODEL: ".glb", COMPARISON: ".png"}


def entries(root):
    path = root / INDEX
    if path.is_symlink() or not path.is_file():
        return {}
    return json.loads(path.read_text())


def catalog(root):
    return [dict(id=key, label=item["label"]) for key, item in entries(root).items()]


def read_asset(root, item, kind):
    path = item[kind]["path"]
    if not ALLOWED.fullmatch(path) or not path.endswith(SUFFIX[kind]):
        raise ValueError("허용되지 않은 검수 경로입니다.")
    file = root / path
    if file.resolve() != root.resolve() / path or not file.is_file():
        raise ValueError("검수 파일 위치를 확인하세요.")
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != item[kind]["sha256"]:
        raise ValueError("검수 파일이 변경됐습니다. 검수 목록을 갱신하세요.")
    return data


def load(root, key):
    if not isinstance(key, str) or key not in (items := entries(root)):
        raise ValueError("등록된 작업 검수본을 선택하세요.")
    item = items[key]
    data = display_glb.compact(read_asset(root, item, MODEL))
    image = read_asset(root, item, COMPARISON)
    return dict(
        reviewId=key,
        label=item["label"],
        meanIoU=item["meanIoU"],
        structure=inspect_model_structure(parse_binary_model(data, readonly=True)),
        data=base64.b64encode(data).decode(),
        comparison=base64.b64encode(image).decode(),
        sha256=hashlib.sha256(data).hexdigest(),
        sourceHash=item[MODEL]["sha256"],
    )
