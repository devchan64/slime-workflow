"""활성 동작의 신체 비율과 배치 앵커를 비교한다."""
import base64
import csv
import json
import os
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from statistics import median

import yaml
from PIL import Image, ImageDraw, ImageFont
from render import load_field_heights, read_height_mapping

ROOT = Path(__file__).resolve().parent
ASSETS = Path(os.environ.get('SLIME_ASSETS_ROOT', ROOT.parents[2] / 'slime-assets'))
LABELS = {'idle':'대기', 'walk':'걷기', 'ready':'전투 준비', 'attack':'공격', 'hurt':'피격',
          'rest-entry':'앉기', 'rest':'휴식', 'rest-exit':'일어나기'}


def read_actor(path,height):
    doc=yaml.load(path.read_bytes(),Loader=getattr(yaml,'CSafeLoader',yaml.SafeLoader))
    def rows(key):
        table=doc[key]
        return [dict(zip(table['columns'],r,strict=True)) for r in table['rows']]
    profile,=rows('sprite_profiles')
    def key(item):
        return item['animation_id'],item['sheet_version']
    sheets={key(s):s for s in rows('sprite_sheet_versions')}
    images={(s['image_id'],s['image_version']):s for s in rows('image_versions')}
    frames={(key(f),f['frame_id']):f for f in rows('sprite_frames')}
    steps,markers=rows('sprite_clip_frames'),rows('sprite_markers')
    bindings={b['action']:b for b in rows('sprite_action_bindings')}
    output={}
    for action,b in bindings.items():
        meta=sheets[key(b)]
        image=images[meta['image_id'],meta['image_version']]
        source=ASSETS/image['source_path']
        if sha256(source.read_bytes()).hexdigest()!=image['image_sha256']:
            raise ValueError(f'이미지 해시 불일치 {source}')
        atlas=Image.open(source).convert('RGBA')
        def matches(item):
            return key(item)==key(b) and item['clip_id']==b['clip_id']
        clip=sorted(filter(matches,steps),key=lambda x:x['frame_index'])
        cues={m['frame_index']:m['marker_type'] for m in markers if matches(m)}
        if profile['actor_kind']=='monster':
            # 전투는 대기 신체 높이를 기준으로 시트 보정값을 한 번 적용한다.
            ref=sheets[key(bindings['walk' if action=='walk' else 'idle'])]['source_metadata']
            body=float(ref['referenceBodyHeight'])
        else:
            ref=meta['source_metadata']
            head=ref.get('bodyReference')
            body=float(ref['referenceBodyHeight'])
            if head:
                frame=frames[key(b),head['frameId']]
                body=float(frame['anchor_y'])-float(head['headY'])
        scale=height/body*float(b['scale_ratio'])
        sequence=[]
        for step in clip:
            f=frames[key(b),step['frame_id']]
            x,y,w,h=(int(f[k]) for k in ('rect_x','rect_y','width','height'))
            ax,ay=float(f['anchor_x']),float(f['anchor_y'])
            cell=atlas.crop((x,y,x+w,y+h))
            l,t,r,d=cell.getchannel('A').point(lambda a:255 if a>=48 else 0).getbbox()
            sequence.append(dict(frame=f['frame_id'],number=step['frame_index']+1,
                x=x,y=y,w=w,h=h,duration=step['duration_ms'],cue=cues.get(step['frame_index'],''),ax=ax,ay=ay,
                scale=scale,body=body,top=(ay-t)*scale,bottom=(d-ay)*scale,
                left=(l-ax)*scale,right=(r-ax)*scale,source=image['source_path'],
                version=b['sheet_version'],sprite=cell))
        output[action]=sequence
    return output


def roster_data():
    roster=read_height_mapping((ROOT/'roster.yaml').read_bytes())
    load_field_heights(roster)
    paths={p.stem.split('-',1)[1]:p for p in (ASSETS/'ledger/actors').glob('*.yaml')}
    cast={}
    for uid,record in roster['people'].items():
        height=roster['field_height_px']*record['percent']/100
        actor=read_actor(paths['default' if uid=='garam' else uid],height)
        cast[uid]=dict(name=record['name'],height=height,percent=record['percent'],actions=actor)
    return roster,cast

INK='#152e3b'
TEAL='#007b75'
ORANGE='#c34526'
GRAY='#526976'


@lru_cache(None)
def font(size,bold=False):
    name='Bold' if bold else 'Regular'
    return ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-'+name+'.ttc',size,index=1)


def label(draw,x,y,value,size=20,ink=INK,bold=False,anchor='mm'):
    draw.text((x,y),str(value),font=font(size,bold),fill=ink,anchor=anchor)


def draw_cell(page,frame,x,y,zoom=2,feet=False):
    scale=frame['scale']*zoom
    sprite=frame['sprite']
    w,h=sprite.size
    if feet:
        half=195 if page.width>2000 else 118
        region=Image.new('RGB',(half*2,88),'#dfe9ed')
        canvas,cx,cy=region,half,58
    else:
        canvas,cx,cy=page,x,y
    patch=sprite.resize((round(w*scale),round(h*scale)),Image.Resampling.LANCZOS)
    canvas.paste(patch,(cx-round(frame['ax']*scale),cy-round(frame['ay']*scale)),patch)
    brush=ImageDraw.Draw(canvas)
    if feet:
        brush.line((0,cy,half*2,cy),TEAL,2)
    brush.ellipse((cx-5,cy-5,cx+5,cy+5),'white')
    brush.ellipse((cx-3,cy-3,cx+3,cy+3),ORANGE)
    if feet:
        page.paste(region,(x-half,y-58))


def select_frames(actions,mode):
    if mode=='field':
        walk=actions['walk']
        return [actions['idle'][0]]+[walk[len(walk)*n//4] for n in range(4)]
    if mode=='rest':
        entry,leave=actions['rest-entry'],actions['rest-exit']
        return [entry[0],entry[len(entry)//2],actions['rest'][0],leave[len(leave)//2],leave[-1]]
    attack=actions['attack']
    hurt=actions.get('hurt',[])
    hit=next((f for f in attack if f['cue']=='hit'),attack[min(16,len(attack)-1)])
    return [actions['ready'][0],attack[0],hit,attack[-1],next((f for f in hurt if f['cue']=='hurtStart'),None)]


def make_page(cast,ids,mode,number):
    titles={'field':('야외  /  대기와 걷기',['대기','걷기  ①','걷기  ②','걷기  ③','걷기  ④']),
            'battle':('전투  /  준비부터 피격까지',['전투 준비','공격 시작','타격','공격 마지막','피격 시작']),
            'rest':('휴식  /  자세 전환',['앉기 시작','앉기 중간','휴식','일어나기 중간','일어나기 끝'])}
    heading,cols=titles[mode]
    gap=400 if mode=='battle' else 222
    row=378 if mode=='battle' else 286
    margin=430 if mode=='battle' else 292
    width=242+gap*5+margin
    page=Image.new('RGB',(width,235+row*len(ids)),'#f6f8f8')
    d=ImageDraw.Draw(page)
    d.rectangle((0,0,width,114),INK)
    label(d,32,33,'SLIME    /    MOTION STUDY     +     '+number,18,'#79d9cb',True,'lm')
    label(d,32,78,heading,32,'white',True,'lm')
    label(d,width-30,40,'가람 80px 기준   •   그림 2배   /   발 확대 5배',21,'white',True,'rm')
    label(d,width-30,80,'점선  설정 키      실선  앵커 기준선      빨간 점  발 앵커',19,'#c9dedf',False,'rm')
    for x,col in [(111,'인물  /  기준 키')]+[(242+gap*i+gap//2,col) for i,col in enumerate(cols)]+[(width-margin//2,'하단 편차 최대')]:
        label(d,x,147,col,21,INK,True)
    for n,uid in enumerate(ids):
        actor=cast[uid]
        actions=actor['actions']
        y=178+n*row
        ground=y+row-56
        d.rectangle((18,y,width-18,y+row-6),('#e3f2f0' if not n else '#eaf0f3' if n%2 else '#f0f4f5'))
        name=actor['name']
        label(d,113,y+row//2-41,name,22 if len(name)>6 else 28,INK,True)
        label(d,113,y+row//2+2,f"{actor['percent']}%   /   {actor['height']:g}px",21,TEAL,True)
        label(d,113,y+row//2+40,uid,17,GRAY)
        end=242+5*gap
        top=ground-round(actor['height']*2)
        for x in range(242,end,13):
            d.line((x,top,x+7,top),'#749ca4',2)
        d.line((242,ground,end,ground),TEAL,2)
        for i,frame in enumerate(select_frames(actions,mode)):
            x=242+gap*i+gap//2
            if not frame:
                label(d,x,ground-78,'전용 시트 없음',19,GRAY)
                continue
            draw_cell(page,frame,x,ground)
            label(d,x,ground+28,f"#{frame['number']:02}    {frame['bottom']:+.1f}px",18,GRAY)
        keys={'field':['idle','walk'],'battle':['ready','attack','hurt'],'rest':['rest-entry','rest','rest-exit']}[mode]
        pool=[(k,f) for k in keys if k in actions for f in actions[k]]
        k,worst=max(pool,key=lambda p:abs(p[1]['bottom']))
        x=width-margin//2
        mid=y+row//2
        draw_cell(page,worst,x,mid-18,5,True)
        label(d,x,mid+43,f"{LABELS[k]}  #{worst['number']:02}     {worst['bottom']:+.2f}px",19,ORANGE if abs(worst['bottom'])>1 else TEAL,True)
        label(d,x,mid+78,f"원본 앵커  {worst['ax']:.1f}, {worst['ay']:.1f}",16,GRAY)
    label(d,30,page.height-28,'# 클립 순번    /    하단 편차는 불투명 윤곽 끝과 앵커의 거리입니다.  + 값은 선 아래이며 발 외의 의상과 장비도 포함합니다.',18,GRAY,False,'lm')
    return page


def generate():
    roster,cast=roster_data()
    batches=roster['sheets']
    order=['garam']+[uid for batch in batches.values() for uid in batch if uid]
    assert len(set(order))==len(order)==len(cast) and set(order)==set(cast)
    rounds=[int(d.name.split('-r')[-1]) for d in ROOT.glob('motion-v1-r*')
            if d.name.split('-r')[-1].isdigit()]
    revision=f'v1-r{max(rounds,default=0)+1}'
    out=ROOT/f'motion-{revision}'
    out.mkdir()
    pages=[]
    def save(mode,idx,ids):
        page=make_page(cast,ids,mode,f'{mode.upper()}  {idx:02}')
        filename=f'{mode}-{idx:02}-{revision}.png'
        page.save(out/filename)
        pages.append((filename,' · '.join(cast[i]['name'] for i in ids)))
    for idx,ids in batches.items():
        save('field',idx,['garam']+[i for i in ids if i])
    fighters=[i for i in order[1:] if 'attack' in cast[i]['actions']]
    for i in range(0,len(fighters),3):
        save('battle',1+i//3,['garam']+fighters[i:i+3])
    save('rest',1,['garam'])
    records=[]
    for uid in order:
        actor=cast[uid]
        for key in LABELS:
            for frame in actor['actions'].get(key,[]):
                records.append(dict(id=uid,name=actor['name'],action=key,height_px=actor['height'],
                    **{k:round(v,5) if isinstance(v,float) else v for k,v in frame.items() if k!='sprite'}))
    with (out/f'frames-{revision}.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(len(cast),len(records),len(pages))
    write_viewer(out,cast,pages,records,revision)
    return cast,pages,out


def write_viewer(out,cast,pages,records,revision):
    sources=list(dict.fromkeys(row['source'] for row in records))
    files=['data:image/png;base64,'+base64.b64encode((ASSETS/path).read_bytes()).decode() for path in sources]
    actors={}
    for row in records:
        actor=actors.setdefault(row['id'],dict(name=row['name'],height=row['height_px'],clips={}))
        frame={k:row[k] for k in ('x','y','w','h','ax','ay','scale','bottom','duration','cue')}
        frame['image']=sources.index(row['source'])
        actor['clips'].setdefault(row['action'],[]).append(frame)
    template=(ROOT/'motion_viewer.html').read_text().replace('V1-R1',revision.upper())
    data=json.dumps([actors,LABELS,files],ensure_ascii=False,separators=(',',':'))
    (out/f'compare-{revision}.html').write_text(template.replace('/*DATA*/',data))
    report=[f'# 동작별 신체 비율과 발 앵커 · 검수 시안 {revision}','',
            f'{len(cast)}명 · {sum(len(v["actions"]) for v in cast.values())}개 활성 동작 · {len(records):,}프레임 · 가람 중복 제외','',
            f'[동작 중첩 비교 열기](compare-{revision}.html) · [전체 프레임 측정표](frames-{revision}.csv)','',
            '브라우저에서 HTML 파일을 직접 열면 원장에 연결된 모든 동작을 프레임별로 비교할 수 있다. HTML은 외부 연결 없이 단독으로 작동한다.','',
            '| 비교 시트 | 인물 |','|---|---|']
    for filename,names in pages:
        report.append(f'| [{filename}]({filename}) | {names} |')
    report+=['','## 측정 기준','',
             '가람 80px에 각 원장의 키 비율을 적용한다. 사람은 머리 기준 프레임의 앵커 Y에서 headY를 빼고, 머리 기준이 없으면 referenceBodyHeight를 쓴다. 인간형 적은 대기와 걷기의 신체 높이를 각각 쓰고 전투는 대기 기준에 동작별 배율을 곱한다. 모든 셀을 자신의 앵커에 정렬하며 자세마다 크기를 다시 맞추지 않는다.','',
             '걷기는 재생 순서의 0, ¼, ½, ¾ 지점을 제시한다. 가람 베기는 게임의 17번째 셀, 다른 공격은 hit, 피격은 hurtStart를 사용한다. 전용 동작이 없는 인물은 야외 시트에만 나온다. 휴식은 가람 전용이다.','',
             'CSV의 ax, ay는 원본 셀 내부 좌표다. top은 앵커에서 윤곽 상단까지의 높이, bottom은 윤곽 하단에서 앵커 Y를 뺀 값이다. left, right는 앵커 대비 좌우 윤곽이다. 윤곽은 알파 48 이상으로 잡고 거리는 게임 1배 px로 환산했다. 머리카락·검·옷자락도 포함되므로 정수리 실측이나 발 접촉 판정에 그대로 쓰지 않는다. 하단 편차 최대 칸은 해당 분류의 전체 프레임을 검사하며 1px 초과 강조는 검토용이다.','',
             '## 대기와 걷기 하단 비교','',
             '대기 중앙값과 가장 차이 나는 걷기 프레임 순이다. 양수는 대기보다 아래, 음수는 위다.','',
             '| 인물 | 대기 중앙값 | 걷기 최솟값 ~ 최댓값 | 차이가 가장 큰 셀 | 상대 차이 (px) | 등록 동작 |','|---|---:|---:|---:|---:|---|']
    values=[]
    for uid,actor in actors.items():
        clips=actor['clips']
        idle=median(f['bottom'] for f in clips['idle'])
        walk=[f['bottom'] for f in clips['walk']]
        index=max(range(len(walk)),key=lambda i:abs(walk[i]-idle))
        delta=walk[index]-idle
        actions=' · '.join(LABELS[k] for k in clips)
        values.append((abs(delta),f"| {actor['name']} | {idle:.2f} | {min(walk):.2f} ~ {max(walk):.2f} | {index+1} | {delta:+.2f} | {actions} |"))
    report.extend(line for _,line in sorted(values,reverse=True))
    (out/f'index-{revision}.md').write_text('\n'.join(report)+'\n')


if __name__=='__main__':
    generate()
