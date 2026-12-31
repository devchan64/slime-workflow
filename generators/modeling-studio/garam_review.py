"""가람 r5의 카메라와 목까지 고정한 채 머리만 평가하는 읽기 전용 분석."""
from pathlib import Path
import json, hashlib
import numpy as np
import cv2
from workflow.domains.modeling_studio import pose_fit as pose, appearance, camera_fit, silhouette, face_contour, service

import argparse

HEAD_FIT = 'head-fit'
CLAY = 'clay'

# 원화 414x620 좌표에서 눈 중심들, 콧끝. 측면 코는 윤곽 측정기를 사용한다.
POINTS = {0: ([(192,87),(224,87)],(208,103)), 1: ([(213,86),(240,86)],(232,102)),
          2: ([(232,84)],None), 6: ([(181,83)],None), 7: ([(182,85),(207,85)],(190,100))}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=(HEAD_FIT, CLAY))
    parser.add_argument('source', type=Path, help="가람 45도 턱끝 r5 폴더")
    parser.add_argument('output', type=Path, help="새 검수 폴더")
    args = parser.parse_args()
    SOURCE = args.source
    OUT = args.output
    OUT.mkdir(parents=True, exist_ok=False)
    MODEL = SOURCE/'model.glb'
    REFERENCE = SOURCE/'reference.png'
    PROJECT = SOURCE/'project.json'
    record = json.loads(PROJECT.read_bytes())
    binary = MODEL.read_bytes()
    model = service.parse_binary_model(binary)
    joints = pose.resolve_pose_joints(model)
    face = record['appearanceParts'].index(face_contour.GARAM_FACE_MATERIAL)
    _, fixed, parts = appearance.collect_comparison_views(model, REFERENCE.read_bytes())
    _, triangles, _ = silhouette.collect_world_geometry(model)
    attrs, textures = zip(*(appearance.load_surface_attributes(model, part, pos) for part,pos,_ in parts))
    inputs = np.vstack(attrs), textures, np.repeat(np.arange(len(attrs)),list(map(len,attrs)))


    if args.mode == HEAD_FIT:
        def patch_error(ref, image, point, radius):
            # 작은 영역 내 밝기 패턴의 이동량을 추정한다. 경계에 걸리면 측정 범위 밖일 수 있다.
            x,y = point
            search = 10
            def crop(src,r):
                return cv2.cvtColor(src[y-r:y+r+1,x-r:x+r+1],cv2.COLOR_RGB2GRAY)
            scores = cv2.matchTemplate(crop(image,radius+search),crop(ref,radius),cv2.TM_CCOEFF_NORMED)
            rows,cols = np.indices(scores.shape)
            y,x = np.unravel_index(np.argmax(scores-.001*((rows-search)**2+(cols-search)**2)),scores.shape)
            return dict(dx=int(x-search),dy=int(y-search),px=float(np.hypot(x-search,y-search)),confidence=float(scores[y,x]))

        def evaluate(slot,angles):
            vertices = pose.project_pose_vertices(model,joints,angles,record['cameraFit']['views'][slot])
            mask = camera_fit.sample_camera_mask(vertices,triangles)
            image,ids = appearance.render_surface_view(vertices,triangles,camera_fit.FRONT_CAMERA_AXIS,*inputs)
            ref,_,target,original,_ = fixed[slot]
            view = ref,image,target,mask,ids
            metrics = dict(head=angles[-1].tolist(),iou=silhouette.calculate_mask_overlap(target,mask))
            if slot in POINTS:
                marks = pose.measure_pose_landmarks(view,silhouette.calculate_mask_bounds(original),slot,face)
                eyes,nose = POINTS[slot]
                metrics.update(eyes=[patch_error(ref,image,pt,8) for pt in eyes],
                               nose=patch_error(ref,image,nose,6) if nose else dict(px=marks['profile']['tip']['offset']),
                               chin=marks['jaw']['chin']['offset'],jaw=marks['jaw']['meanPx'],landmarks=marks)
            return metrics,view

        def loss(metrics):
            patches = metrics['eyes']+[metrics['nose']]
            return (sum(p['px']+3*(1-p.get('confidence',1)) for p in patches)/len(patches)
                    +metrics['chin']+metrics['jaw'])

        def refine(slot,angles):
            base,view = evaluate(slot,angles)
            best = base
            if slot in POINTS:
                assert abs(record['poseFit']['views'][slot]['landmarks'][-1]['jaw']['chin']['offset']-base['chin'])<1e-6
                for step in (3,1,.5,.25):
                    center = np.array(best['head'])
                    for dx,dy in np.ndindex(3,3):
                        if dx==dy==1:
                            continue
                        trial = angles.copy()
                        trial[-1] = center+step*(np.array([dx,dy])-1)
                        candidate,render = evaluate(slot,trial)
                        if candidate['iou']>=base['iou'] and loss(candidate)<loss(best):
                            best,view = candidate,render
            return dict(slot=slot,before=base,after=best),view

        results,views = [],[]
        for item in record['poseFit']['views']:
            row,view = refine(item['slot'],np.array(item['angles'],float))
            results.append(row)
            views.append(view)
            print(row['slot'],row['after']['head'],row['after']['iou'])
        scores = [v['after']['iou'] for v in results]
        assert MODEL.read_bytes()==binary
        report = dict(sha256=hashlib.sha256(binary).hexdigest(),anchors=POINTS,views=results,mean=np.mean(scores),
                      appearance=appearance.summarize_appearance_scores(dict(views=scores),views))
        (OUT/'metrics.json').write_text(json.dumps(report,indent=2))
        (OUT/'aligned.png').write_bytes(appearance.create_comparison_sheet(views))
        old = cv2.imread(str(SOURCE/'pose-comparison.png'))
        new = cv2.imread(str(OUT/'aligned.png'))
        rows = [np.hstack([img[y+45:y+140,414*i+142:414*i+272] for i in POINTS]) for img,y in [(old,0),(old,620),(new,620)]]
        cv2.imwrite(str(OUT/'faces.png'),cv2.resize(np.vstack(rows),None,fx=2,fy=2))
        return

    world,_,_=silhouette.collect_world_geometry(model)
    ids=inputs[-1]
    skin=world[ids==face]
    def camera(slot):
        return pose.project_pose_vertices(model,joints,np.array(record['poseFit']['views'][slot]['angles']),record['cameraFit']['views'][slot])
    front=camera(0)
    pixel=camera_fit.project_camera_pixels(front)
    faces=triangles[ids[triangles[:,0]]==face]
    def clay(vertices):
        p=camera_fit.project_camera_pixels(vertices)
        screen=np.c_[(p-[207,85])*4+[207,310],vertices[:,2]]
        indices,weights=appearance.visible_triangle_samples(screen,faces)
        a,b,c=vertices[faces].transpose(1,0,2)
        normals=np.zeros_like(vertices)
        normal=np.cross(b-a,c-a)
        normal*=np.sign(np.sum(normal*(a-vertices[ids==face].mean(0)),axis=1,keepdims=True))
        for k in range(3):
            np.add.at(normals,faces[:,k],normal)
        n=(normals[faces[indices]]*weights[...,None]).sum(axis=2)
        n/=np.maximum(np.linalg.norm(n,axis=2,keepdims=True),1e-10)
        n*=np.sign(n[:,:,2:])
        shade=90+145*np.maximum(0,n@[-.42,.53,.73])
        shade[indices<0]=250
        return cv2.cvtColor(shade.astype('uint8'),cv2.COLOR_GRAY2BGR)[80:510]
    # 정면의 실제 삼각형을 찾아 같은 무게중심 좌표를 모든 자세에 적용한다.
    index,weight=appearance.visible_triangle_samples(np.c_[pixel,front[:,2]],faces)
    def surface(x,y):
        assert index[y,x]>=0
        return faces[index[y,x]],weight[y,x]
    def vertex(i):
        return np.array([i]),np.ones(1)
    def point(vertices,anchor):
        corners,w=anchor
        return w@vertices[corners]

    anchors=dict(tip=vertex(skin[:,2].argmax()),chin=vertex(skin[:,1].argmin()))
    for label,x in zip(('L','R'),(192,224)):
        # 수평 위치는 정면 눈 기준에 고정하고 깊이 최솟값으로 눈높이만 추정한다.
        y=min(range(80,91),key=lambda row:point(world,surface(x,row))[2])
        anchors[label]=surface(x,y)
        anchors['paint'+label]=surface(x,87)
    anchors['paintNose']=surface(208,103)
    sheet=cv2.imread(str(SOURCE/'pose-comparison.png'))
    def crop(slot,row):
        matrix=np.float32([[4,0,207-4*(414*slot+207)],[0,4,230-4*(620*row+85)]])
        return cv2.warpAffine(sheet,matrix,(414,430))

    def marker(image,xy,color):
        center=tuple(np.rint((np.array(xy)-[207,85])*4+[207,230]).astype(int))
        cv2.circle(image,center,6,(30,30,30),3,cv2.LINE_AA)
        cv2.circle(image,center,6,color,2,cv2.LINE_AA)

    report=dict(sha256=hashlib.sha256(binary).hexdigest(),anchors={k:dict(vertices=i.tolist(),weights=w.tolist(),
        xyz=point(world,(i,w)).tolist()) for k,(i,w) in anchors.items()},views=[])
    tiles=[]
    heads=[]
    for slot in range(8):
        vertices=camera(slot)
        head=clay(vertices)
        heads.append(head.copy())
        uv=camera_fit.project_camera_pixels(vertices)
        projected={k:point(uv,v).tolist() for k,v in anchors.items()}
        data=dict(slot=slot,projected=projected)
        _,parts_visible=appearance.render_surface_view(vertices,triangles,camera_fit.FRONT_CAMERA_AXIS,*inputs)
        data["faceAtPixel"]={k:bool(parts_visible[round(y),round(x)]==face) for k,(x,y) in projected.items()}
        report['views'].append(data)
        if slot not in POINTS:
            continue
        marks=record['poseFit']['views'][slot]['landmarks'][-1]
        eyes,nose=POINTS[slot]
        keys=['L'] if slot==2 else ['R'] if slot==6 else ['L','R']
        targets=dict(zip(keys,eyes))
        targets['chin']=marks['jaw']['chin']['reference']
        if nose is None:
            targets['tip']=marks['profile']['tip']['reference']
        else:
            targets['paintNose']=nose
        ref,paint=crop(slot,0),crop(slot,1)
        errors={}
        for key,target in targets.items():
            marker(ref,target,(55,220,255))
            def delta(name):
                return (np.array(projected[name])-target).tolist()
            errors[key]=delta(key)
            if key!='paintNose':
                marker(head,projected[key],(255,210,30))
            texture='paint'+key if key in keys else key
            marker(paint,projected[texture],(150,60,255))
            if texture!=key:
                errors[texture]=delta(texture)
                errors[texture+'MinusSocket']=(np.array(projected[texture])-projected[key]).tolist()
        data["relativeToChin"]={k:(np.array(errors[k])-errors["chin"]).tolist() for k in targets}
        data.update(reference=targets,delta=errors,contour=marks['jaw']['chin'])
        print(slot,{k:np.round(v,1).tolist() for k,v in errors.items()})
        tiles.append(np.vstack([ref,head,paint]))
    assert binary==MODEL.read_bytes()
    cv2.imwrite(str(OUT/'compare.png'),np.hstack(tiles))
    cv2.imwrite(str(OUT/'clay.png'),np.vstack([np.hstack(heads[:4]),np.hstack(heads[4:])]))
    (OUT/'points.json').write_text(json.dumps(report,indent=2))


if __name__ == "__main__":
    main()
