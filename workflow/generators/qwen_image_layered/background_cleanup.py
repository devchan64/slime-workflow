"""밝은 단색 배경에서 바깥과 연결된 영역만 정리한다."""
import numpy as np
from PIL import Image
from scipy import ndimage


def clean_connected_background(image):
    """가장자리 색을 기준으로 연결된 유사 배경만 통일한다.

    피사체의 밝은 부분 보호를 위해 마스크를 한 픽셀 안쪽으로 줄이고,
    불투명하고 밝으며 가장자리가 대체로 단색일 때만 적용한다.
    """
    rgba=np.asarray(image.convert('RGBA')).copy()
    rgb=rgba[:,:,:3].astype(np.int16)
    border=np.concatenate((rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]),axis=0)
    color=np.median(border,axis=0).astype(np.int16)
    if np.min(color)<225 or np.mean(np.max(np.abs(border-color),axis=1)<=12)<.8 or np.any(rgba[:,:,3]!=255):
        return image.convert('RGBA'), {'applied':False,'reason':'가장자리가 밝은 단색 불투명 배경이 아님'}
    allowed=(np.max(np.abs(rgb-color),axis=2)<=12)
    seeds=np.zeros(allowed.shape,dtype=bool)
    seeds[0,:]=allowed[0,:];seeds[-1,:]=allowed[-1,:];seeds[:,0]|=allowed[:,0];seeds[:,-1]|=allowed[:,-1]
    connected=ndimage.binary_propagation(seeds,structure=np.ones((3,3)),mask=allowed)
    # 피사체에 인접한 픽셀을 보존하되 이미지 바깥 가장자리는 통일한다.
    safe=ndimage.binary_erosion(connected,structure=np.ones((3,3)),border_value=1)
    if safe.mean()<.1:
        return image.convert('RGBA'), {'applied':False,'reason':'연결된 배경 영역이 너무 작음'}
    rgba[safe,:3]=color.astype(np.uint8)
    return Image.fromarray(rgba), {'applied':True,'color':color.tolist(),'pixels':int(safe.sum())}
