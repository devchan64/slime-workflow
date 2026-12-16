"""상위 레이어부터 누적한 원본색 병합 후보. 기존 결과는 변경하지 않는다."""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from workflow.common.generation_records import write_record_atomically
from .edge_merge import merge_source_edges
from .line_composite import restore_small_internal_holes


def is_background_layer(layer):
    rgba=np.asarray(layer.convert('RGBA')); mask=rgba[:,:,3]>=128
    h,w=mask.shape; corners=np.array([mask[:max(1,h//20),:max(1,w//20)].mean(),mask[:max(1,h//20),-max(1,w//20):].mean(),mask[-max(1,h//20):,:max(1,w//20)].mean(),mask[-max(1,h//20):,-max(1,w//20):].mean()])
    return bool(mask.mean()>=.8 and (corners>=.8).sum()>=3)


def is_ground_shadow_layer(layer):
    rgba=np.asarray(layer.convert('RGBA')); mask=rgba[:,:,3]>=128
    if not mask.any() or mask.mean()>=.02: return False
    y,_=np.where(mask); rgb=rgba[:,:,:3][mask].astype(int)
    return bool(np.mean(y>=rgba.shape[0]*.75)>=.95 and np.median(rgb.max(axis=1)-rgb.min(axis=1))<=25)


def create_ordered_candidates(directory, record=None, selected_layers=None):
    directory=Path(directory)
    if record is None: record=json.loads((directory/'result.json').read_bytes())
    count=record.get('layers')
    if count not in (4,5,6,7,8) or record.get('attempt')!=directory.name: raise ValueError('4~8개 레이어 결과가 필요합니다.')
    if selected_layers is not None and (not isinstance(selected_layers,list) or not selected_layers or any(type(n) is not int or n<1 or n>count for n in selected_layers) or len(set(selected_layers))!=len(selected_layers)):
        raise ValueError('병합할 레이어를 확인하세요.')
    reference=directory.parents[1]/'reference-1.png'
    paths=[reference,*[directory/f'output-{i:03d}.png' for i in range(count)]]
    if any(p.is_symlink() or not p.is_file() for p in paths): raise ValueError('원본 또는 레이어를 확인할 수 없습니다.')
    with Image.open(reference) as image: source=image.convert('RGB')
    layers=[]
    for path in paths[1:]:
        with Image.open(path) as image: layers.append(image.convert('RGBA'))
    if any(layer.size!=source.size for layer in layers): raise ValueError('레이어 크기가 일치하지 않습니다.')
    candidates=[]
    orders = [[count,count-1]] if selected_layers is None else [sorted(selected_layers,reverse=True)]
    for order in orders:
        excluded=[n for n in order if is_background_layer(layers[n-1]) or is_ground_shadow_layer(layers[n-1])]
        active=[n for n in order if n not in excluded]
        result={'layers':order,'excluded_background':excluded,'index':11 if selected_layers is None else (2*count+2 if count>=7 else 15),'available':False}
        if active:
            # 표시 순서대로 4가 가장 위에 오도록 뒤에서부터 합성한다.
            combined=Image.new('RGBA',source.size)
            for layer in reversed(active): combined=Image.alpha_composite(combined,layers[layer-1])
            metrics={};combined=restore_small_internal_holes(source,combined,metrics)
            candidate=merge_source_edges(source,combined,metrics)
            if candidate is not None:
                path=directory/f'output-{result["index"]:03d}.png'
                if path.is_symlink(): raise ValueError('결과 경로 오류')
                candidate.save(path);result.update(available=True,alpha=metrics)
        candidates.append(result)
    write_record_atomically(directory/('ordered-composites.json' if selected_layers is None else 'selected-composite.json'),{'candidates':candidates})
    return candidates
