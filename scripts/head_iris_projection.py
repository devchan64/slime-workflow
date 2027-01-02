"""정면을 보는 구형 안구의 홍채 경계와 회전 중심을 직교 카메라로 비교한다."""
import numpy as np

def iris_band(rgb, bounds, *, min_width=6):
    """마네킨의 갈색 홍채를 지정한 눈 안쪽 구간에서 행별로 측정한다."""
    left,top,right,bottom=bounds
    if not (0<=left<right<=rgb.shape[1] and 0<=top<bottom<=rgb.shape[0]):
        raise ValueError("홍채 측정 범위를 확인하세요.")
    crop=rgb[top:bottom,left:right]
    inside=(crop[:,:,2]<55)&(crop[:,:,1]<135)
    centers=[]
    widths=[]
    for row in inside:
        xs=np.flatnonzero(row)
        if len(xs)<min_width:
            continue
        centers.append(left+np.median(xs))
        widths.append(len(xs))
    if len(centers)<3:
        raise ValueError("홍채 경계를 확인할 행이 부족합니다.")
    return float(np.median(centers)),float(np.median(widths)),np.percentile(centers,[10,90])

def estimate_center(front,side,front_scale,side_camera,radius):
    """두 눈의 정면 간격과 측면 홍채 평면으로 X 절댓값과 Z를 추정한다. 단위는 mm."""
    left,right=front
    origin,basis=side_camera
    if not (front_scale>0 and basis[0,2]>0 and left[0]<right[0]):
        raise ValueError("정면과 측면 투영 방향을 확인하세요.")
    lateral=(right[0]-left[0])/(2*front_scale)
    iris_radius=(left[1]+right[1])/(4*front_scale)
    if not 0<iris_radius<radius:
        raise ValueError("홍채 반경은 안구 반경보다 작아야 합니다.")
    offset=np.sqrt(radius**2-iris_radius**2)
    def unproject(pixel):
        return (pixel-origin[0]+lateral*basis[0,0])/basis[0,2]-offset
    return lateral,unproject(side[0]),unproject(np.asarray(side[2])),offset
