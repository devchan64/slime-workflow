"""높이가 고정된 귀 단면의 투영 교점을 재사용해 외곽과 후연을 동시에 맞춘다."""
import numpy as np
from scipy.optimize import least_squares
from scripts.map_ear_pairs import camera,MARGIN,surface

SLOTS=(0,2,1,4,3)
HEIGHTS=np.arange(790,851,10)
BANDS=((32,9,0),(32,8,2),(21,5,2),(21,5,0))

def basis(points,steps):
    """이륜 폭·전후 기울기·측면 후연을 구분한다. 뿌리와 이개강 중앙은 고정한다."""
    n=(len(points)-1)//steps
    if n<3 or n*steps!=len(points)-1:raise ValueError("고리 정점 배열을 확인하세요.")
    ring=np.arange(len(points))//n
    u,y,z=points.T*1000
    envelope=np.clip((ring-5)/10,0,1)*np.clip((54-ring)/10,0,1)*np.clip((-z-13)/13,0,1)
    profiles=np.exp(-.5*((y[:,None]-HEIGHTS)/8)**2)
    profiles/=profiles.sum(1,keepdims=True)
    modes=[]
    for center,width,axis in BANDS:
        influence=np.exp(-.5*((ring-center)/width)**2)*envelope
        modes.append(profiles[:,:,None]*influence[:,None,None]*np.eye(3)[axis])
    return np.concatenate(modes,axis=1)

def support(points,edges,modes,views,entry,steps):
    """각 행마다 원본과 선형 변위의 외곽 후보를 만든다. Y 불변이라 교점의 보간 비율도 불변이다."""
    slot=entry["slot"]
    offset,axes=camera(slot,views)
    normal=axes[0]*surface.REFLECTION
    xy=(points*1000*surface.REFLECTION)@axes.T+offset
    shifts=modes@normal
    a,b=edges.T
    if slot==3:
        # 뒤사선에서 두상 쪽 절개선이 후연으로 선택되지 않도록 이륜 고리만 사용한다.
        ring=a//((len(points)-1)//steps)
        active=(ring>=19)&(ring<=34)
        a,b=a[active],b[active]
    rows=[]
    for row in entry["rows"]:
        if row["x"] is None or (slot!=2 and row["errorPx"] is None):continue
        y=row["y"]
        cross=(xy[a,1]>y)!=(xy[b,1]>y)
        left,right=a[cross],b[cross]
        if not len(left):raise ValueError("외곽 단면이 누락되었습니다.")
        w=(y-xy[left,1])/(xy[right,1]-xy[left,1])
        x=xy[left,0]*(1-w)+xy[right,0]*w
        vec=shifts[left]*(1-w[:,None])+shifts[right]*w[:,None]
        first,second,_=row["x"]
        direction=-1 if slot==4 else 1
        lo,hi=sorted((direction*first,direction*second))
        if slot==2:lo=hi=first
        rows.append((direction*x,vec*direction,lo-.5,hi-.5,slot))
    return rows

def fit(points,faces,steps,report,strength):
    if not 0<strength<=1:raise ValueError("외곽 조정량은 0 초과 1 이하입니다.")
    modes=basis(points,steps)
    if modes[:,:,1].any():raise ValueError("수평 단면 높이가 바뀌었습니다.")
    edges=surface.edge_table(faces)[0]
    entries={r["slot"]:r for r in report["reports"]}
    rows=[r for slot in SLOTS for r in support(points,edges,modes,report["views"],entries[slot],steps)]
    def evaluate(params):
        residual=[]
        jac=[]
        for x,vec,lo,hi,slot in rows:
            values=x+vec@params
            i=values.argmin()
            value=values[i]
            margin=.35 if slot==2 else MARGIN-.25
            target=np.clip(value,lo-margin,hi+margin)
            scale=2 if slot==2 else (0.75 if slot==3 else 1)
            residual.append(scale*(value-target+.08*(value-(lo+hi)/2)))
            jac.append(scale*(.08+(value!=target))*vec[i])
        return np.r_[residual,penalty@params],np.vstack([jac,penalty])
    n=modes.shape[1]
    penalty=np.vstack([.4*np.eye(n),np.kron(np.eye(len(BANDS)),np.diff(np.eye(len(HEIGHTS)),2,axis=0))])
    solution=least_squares(lambda v:evaluate(v)[0],np.zeros(n),jac=lambda v:evaluate(v)[1],bounds=(-6,6),max_nfev=50)
    return points+np.einsum("ijk,j->ik",modes,solution.x)*(.001*strength),solution.x.tolist()
