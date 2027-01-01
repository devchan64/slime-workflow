"""화면 전용 GLB에서 이전 편집이 남긴 미참조 버퍼를 제외한다."""

from .geometry import parse_binary_model

DISPLAY = "displayOnly"
SKINS = "skins"
INVERSE_BIND = "inverseBindMatrices"
ANIMATIONS = "animations"
SAMPLERS = "samplers"
ANIMATION_FIELDS = ("input", "output")
UNSUPPORTED = {"images", "extensionsUsed", "extensionsRequired"}
VIEW = "bufferView"
VIEWS = "bufferViews"
ACCESSORS = "accessors"
INDICES = "indices"
ATTRIBUTES = "attributes"
TARGETS = "targets"
SPARSE = "sparse"


def compact(source):
    """참조 종류를 확실히 알 수 있는 메시와 스킨, 애니메이션만 재포장한다. 원본과 속성 값은 유지한다."""
    model = parse_binary_model(source, readonly=True)
    return compact_model(model, source)


def compact_model(model, source=None):
    """편집이 끝난 전용 모델을 직접 재포장한다. 성공하면 내부 버퍼와 인덱스가 바뀐다."""
    doc = model.document
    if UNSUPPORTED.intersection(doc):
        return source if source is not None else model.serialize_binary_model()
    references = []
    # 채널의 sampler 번호는 클립 내부 순번이며 재배치 대상은 입출력 접근자뿐이다.
    if ANIMATIONS in doc:
        clips = doc[ANIMATIONS]
        if not clips or any(not clip.get(SAMPLERS) for clip in clips):
            return source if source is not None else model.serialize_binary_model()
        for clip in clips:
            for sampler in clip[SAMPLERS]:
                for field in ANIMATION_FIELDS:
                    index = sampler.get(field)
                    if type(index) is not int or not 0 <= index < len(doc[ACCESSORS]):
                        return source if source is not None else model.serialize_binary_model()
                    references.append((sampler, field))
    if SKINS in doc:
        skins = doc[SKINS]
        if not skins or any(INVERSE_BIND not in skin for skin in skins):
            return source if source is not None else model.serialize_binary_model()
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
        return source if source is not None else model.serialize_binary_model()
    accessors = [doc[ACCESSORS][index] for index in used]
    if any(SPARSE in item or VIEW not in item for item in accessors):
        return source if source is not None else model.serialize_binary_model()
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
            buffer.extend(memoryview(model.binary)[start:end])
            remap[index] = len(views)
            views.append(view)
        item[VIEW] = remap[index]
    doc[ACCESSORS], doc[VIEWS] = accessors, views
    model.binary = buffer
    return model.serialize_binary_model()
