"""흰 배경 스프라이트의 전경과 분리 결과를 같은 크기로 비교한다."""
import json
from functools import lru_cache
from PIL import Image, ImageChops


def mask_score(source, mask):
    area = mask.histogram()[255]
    ratio = area / (mask.width * mask.height)
    if ratio < .01 or ratio > .90:
        return 0
    left, top, right, bottom = mask.getbbox()
    if area / ((right-left)*(bottom-top)) > .94:
        return 0
    overlap = ImageChops.multiply(source, mask).histogram()[255]
    return overlap / (source.histogram()[255] + area - overlap)


@lru_cache(maxsize=128)
def assess_layers(directory, signature):
    reference = directory.parents[1] / 'reference-1.png'
    with Image.open(reference, formats=['PNG']) as image:
        image.thumbnail((256, 256))
        rgba = image.convert('RGBA')
        red, green, blue, alpha = rgba.split()
        if alpha.getextrema()[0] < 128:
            source = alpha.point(lambda a: 255 if a >= 128 else 0)
        else:
            darkest = ImageChops.darker(red, ImageChops.darker(green, blue))
            source = darkest.point(lambda x: 255 if x < 215 else 0)
    scores = {}
    for index, _ in signature:
        with Image.open(directory / f'output-{index:03d}.png', formats=['PNG']) as image:
            if image.mode != 'RGBA':
                continue
            mask = image.getchannel('A').resize(source.size, Image.Resampling.BOX)
            scores[index] = mask_score(source, mask.point(lambda a: 255 if a >= 128 else 0))
    return scores


def layer_quality(directory, selection=None, *, save=False):
    from workflow.common.generation_records import write_record_atomically
    if directory.resolve() != directory.absolute():
        raise ValueError('잘못된 작업 경로')
    metadata = directory / 'result.json'
    reference = directory.parents[1] / 'reference-1.png'
    choice = directory / 'representative.json'
    if any(path.is_symlink() for path in (metadata, reference, choice)):
        raise ValueError('잘못된 결과 경로')
    record = json.loads(metadata.read_bytes())
    count = record['layers']
    merged = record.get('merged_indices', [])
    if record['attempt'] != directory.name or type(count) is not int or not 1 <= count <= 16:
        raise ValueError('레이어 기록 오류')
    if not isinstance(merged, list) or any(type(i) is not int or not 0 <= i < count for i in merged):
        raise ValueError('병합 기록 오류')
    signature = []
    for index in [*range(count), *(count+i for i in merged)]:
        path = directory / f'output-{index:03d}.png'
        if not path.is_symlink() and path.is_file():
            signature.append((index, path.stat().st_mtime_ns))
    auto_indices = {index for index, _ in signature if count not in (4,5,6,7,8) or index < count}
    combined = record.get('line_composite')
    if combined is not None:
        if not isinstance(combined, dict) or combined.get('index') != 2 * count or any(type(combined.get(k)) is not int or not 0 <= combined[k] < count for k in ('base','line')) or combined['base'] == combined['line']:
            raise ValueError('선화 결합 기록 오류')
        path = directory / f'output-{combined["index"]:03d}.png'
        if not path.is_symlink() and path.is_file():
            signature.append((combined['index'], path.stat().st_mtime_ns))
    custom=directory/'manual-composite.json'
    if not custom.is_symlink() and custom.is_file():
        data=json.loads(custom.read_bytes()); index=data.get('index')
        path=directory/f'output-{index:03d}.png' if type(index) is int else None
        if index==2*count+1 and path and not path.is_symlink() and path.is_file():
            signature.append((index,path.stat().st_mtime_ns))
    ordered=directory/'ordered-composites.json'
    if not ordered.is_symlink() and ordered.is_file():
        candidates=json.loads(ordered.read_bytes()).get('candidates',[])
        for item in candidates if isinstance(candidates,list) else []:
            index=item.get('index') if isinstance(item,dict) else None
            if index not in (10,11,12) or not item.get('available'): continue
            path=directory/f'output-{index:03d}.png'
            if not path.is_symlink() and path.is_file(): signature.append((index,path.stat().st_mtime_ns))
    selected=directory/'selected-composite.json'
    if not selected.is_symlink() and selected.is_file():
        candidates=json.loads(selected.read_bytes()).get('candidates',[])
        selected_index=2*count+2 if count>=7 else 15
        if any(isinstance(item,dict) and item.get('index')==selected_index and item.get('available') for item in candidates):
            path=directory/f'output-{selected_index:03d}.png'
            if not path.is_symlink() and path.is_file(): signature.append((selected_index,path.stat().st_mtime_ns))
    scores = assess_layers(directory, tuple(signature))
    ordered_default = count in (4,5,6,7,8) and record.get('merge_edges', bool(merged) or ordered.is_file())
    best = (11 if 11 in scores else None) if ordered_default else max((i for i in scores if i in auto_indices), key=lambda i: scores[i] + (.02 if i >= count and scores[i] >= .45 else 0), default=None)
    if save:
        if selection is not None and (type(selection) is not int or selection not in scores):
            raise ValueError('선택한 결과가 없습니다.')
        write_record_atomically(choice, {'index': selection})
    elif choice.is_file():
        selection = json.loads(choice.read_bytes()).get('index')
    manual = type(selection) is int and selection in scores
    score = scores.get(selection if manual else best, 0)
    state = '검수 필요' if not manual and ordered_default and best is None else '정상' if score >= .75 else '검수 필요' if score >= .45 else '분리 실패'
    index = selection if manual else best if score >= .45 else None
    result = dict(state=state, index=index, manual=manual, score=round(score*100), inspection_index=best)
    report = record.get('alpha_reports', {}).get(str(index))
    if report:
        result['alpha'] = report
        if report['remaining']:
            result['state'] = '배경 잔존'
    return result
