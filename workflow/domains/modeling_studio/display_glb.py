"""화면 전용 GLB에서 이전 편집이 남긴 미참조 버퍼를 제외한다."""
from .geometry import parse_binary_model

DISPLAY = "displayOnly"
SKINS = "skins"
INVERSE_BIND = "inverseBindMatrices"
UNSUPPORTED = {"animations", "images", "extensionsUsed", "extensionsRequired"}
VIEW = "bufferView"
VIEWS = "bufferViews"
ACCESSORS = "accessors"
INDICES = "indices"
ATTRIBUTES = "attributes"
TARGETS = "targets"
SPARSE = "sparse"


def compact(source):
    """참조 종류를 확실히 알 수 있는 메시와 스킨만 재포장한다. 원본과 속성 값은 유지한다."""
    model = parse_binary_model(source, readonly=True)
    doc = model.document
    if UNSUPPORTED.intersection(doc):
        return source
    references = []
    if SKINS in doc:
        skins = doc[SKINS]
        if not skins or any(INVERSE_BIND not in skin for skin in skins):
            return source
        references.extend((skin, INVERSE_BIND) for skin in skins)
    for mesh in model.meshes:
        for primitive in mesh["primitives"]:
            for target in primitive.get(TARGETS, []):
                references.extend((target, field) for field in target)
            if INDICES in primitive:
                references.append((primitive, INDICES))
            attrs = primitive[ATTRIBUTES]
            references.extend((attrs, field) for field in attrs)
    used = sorted({parent[key] for parent, key in references})
    if not used or len(used) == len(doc[ACCESSORS]):
        return source
    accessors = [doc[ACCESSORS][index] for index in used]
    if any(SPARSE in item or VIEW not in item for item in accessors):
        return source
    mapping = {old: new for new, old in enumerate(used)}
    for parent, key in references:
        parent[key] = mapping[parent[key]]
    views = []
    buffer = bytearray()
    remap = {}
    for item in accessors:
        index = item[VIEW]
        if index not in remap:
            view = doc[VIEWS][index].copy()
            start = view.get("byteOffset", 0)
            end = start + view["byteLength"]
            if not 0 <= start < end <= len(model.binary):
                raise ValueError("표시할 모델 버퍼 범위를 확인하세요.")
            buffer.extend(bytes(-len(buffer) % 4))
            view["byteOffset"] = len(buffer)
            buffer.extend(model.binary[start:end])
            remap[index] = len(views)
            views.append(view)
        item[VIEW] = remap[index]
    doc[ACCESSORS], doc[VIEWS] = accessors, views
    model.binary = buffer
    return model.serialize_binary_model()
