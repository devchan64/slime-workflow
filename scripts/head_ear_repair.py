"""r27.265의 이주 아래와 귓불 사이 작은 꺾임을 제한된 반경에서만 다듬는다."""
from hashlib import sha256
import numpy as np
from scripts.head_helix_roll import diffuse,fit,helix

SOURCE_HASH="2d9db07c0e6bf8fecc821cd04e324cdf0753a82dcc7ab92c35f7c342ecd25dc5"
CENTER=np.array([69.6,796.5,-13.8])

def weights(points,radius_mm):
    if not 3<=radius_mm<=9:
        raise ValueError("이주 하단 반경은 3~9 mm입니다.")
    xyz=points*1000
    xyz[:,0]=np.abs(xyz[:,0])
    distance=np.linalg.norm(xyz-CENTER,axis=1)
    return fit.smooth((radius_mm-distance)/(radius_mm*.6))

def repair(p,f,radius_mm):
    w=weights(p,radius_mm)
    q=diffuse(p,f,w,.18)
    fit.region_transfer.verify(p,q,f,[])
    return q

def build(data,radius_mm):
    if sha256(data).hexdigest()!=SOURCE_HASH:
        raise ValueError("r27.265 두상을 확인하세요.")
    model,part,_=helix.prepare(data,0)
    return helix.encode(model,part,repair(part[2],part[3],radius_mm),0)
