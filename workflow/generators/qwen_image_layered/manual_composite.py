"""선택한 레이어의 누락된 전경만 보완한 검수 후보를 만든다."""
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage
from workflow.common.generation_records import write_record_atomically
from .edge_merge import merge_source_edges


def remove_floor_shadow(image):
    """하단에서 본체 고알파 영역과 떨어진 저알파 잔여물만 제거한다."""
    pixels=np.array(image.convert('RGBA'));alpha=pixels[:,:,3]
    labels,count=ndimage.label(alpha>=128,structure=np.ones((3,3)))
    if not count: return image.copy(),0
    sizes=np.bincount(labels.ravel());sizes[0]=0
    body=labels==sizes.argmax();distance=ndimage.distance_transform_edt(~body)
    y=np.arange(alpha.shape[0])[:,None]
    remove=(y>=int(alpha.shape[0]*.6)) & (distance>3) & (alpha>0) & (alpha<128)
    removed=int(np.count_nonzero(remove));pixels[remove,3]=0
    pixels[pixels[:,:,3]==0,:3]=0
    return Image.fromarray(pixels),removed


def create_manual_candidate(directory, base, supplements, remove_shadow=False):
    directory=Path(directory)
    record=json.loads((directory/'result.json').read_text())
    count=record['layers']
    if type(base) is not int or not 1 <= base < count or not isinstance(supplements,list) or len(set(supplements))!=len(supplements) or any(type(i) is not int or not 1 <= i < count or i==base for i in supplements):
        raise ValueError('전경 레이어 선택을 확인하세요.')
    reference=directory.parents[1]/'reference-1.png'
    paths=[reference,*[directory/f'output-{i:03d}.png' for i in [base,*supplements]]]
    if any(path.is_symlink() or not path.is_file() for path in paths): raise ValueError('입력 레이어를 확인할 수 없습니다.')
    with Image.open(reference) as image: source=image.convert('RGB')
    layers=[]
    for path in paths[1:]:
        with Image.open(path) as image: layers.append(np.array(image.convert('RGBA')))
    if any(a.shape[:2] != (source.height,source.width) for a in layers): raise ValueError('레이어 크기가 일치하지 않습니다.')
    pixels=layers[0].copy();mask=pixels[:,:,3]>=128
    # 원본에서 확인되는 윤곽 근처의 누락만 채우고 기존 전경 색은 바꾸지 않는다.
    source_fg=np.min(np.asarray(source),axis=2)<225
    eligible=ndimage.binary_dilation(mask,iterations=2) & ~mask & source_fg
    for layer in layers[1:]:
        add=eligible & (layer[:,:,3]>=128)
        pixels[add]=layer[add];eligible[add]=False
    report={}; candidate=merge_source_edges(source,Image.fromarray(pixels),report)
    if candidate is None: raise ValueError('전경 경계를 확인할 수 없습니다.')
    if type(remove_shadow) is not bool: raise ValueError('그림자 정리 설정 오류')
    if remove_shadow:
        candidate,report['floor_shadow_removed']=remove_floor_shadow(candidate)
    index=2*count+1
    if index>=16: raise ValueError('지원하지 않는 레이어 수입니다.')
    output=directory/f'output-{index:03d}.png'
    if output.is_symlink(): raise ValueError('결과 경로 오류')
    candidate.save(output)
    write_record_atomically(directory/'manual-composite.json',{'index':index,'base':base,'supplements':supplements,'remove_shadow':remove_shadow,'alpha':report})
    return {'index':index,'base':base+1,'supplements':[i+1 for i in supplements],'alpha':report}
