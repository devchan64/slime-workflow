import assert from 'node:assert/strict';
import test from 'node:test';
import * as renderer from '../../gui/ui/map/vendor/field-renderer/field-renderer.mjs';
import {reviewPlacements} from '../../gui/billboardTerrain.mjs';

const profile = {textureKey:'field-dry-wall-v1', width:384, height:384, left:0, right:384,
  alpha:new Uint8Array(384*384).fill(255)};
const properties = {anchorX:-.27, anchorY:.64, displayHeight:320, groundFootprintColumns:3,
  groundFootprintRows:1, billboardAnchorMode:'tile-intersection', shadowCoordinateVersion:2,
  shadowSizeVersion:2, shadowScaleX:1.01, shadowScaleY:.88, shadowOpacity:.4};
function inspect(changes={}, elevated=false) {
  const elevations = Array.from({length:18},()=>Array(28).fill(0));
  if (elevated) elevations[10][23]=1;
  const placements = [[17,10],[20,10],[23,11],[20,15],[23,14]].map(([column,row],i)=>({id:String(i),column,row}));
  return reviewPlacements(renderer,{...properties,...changes},profile,[{x:125,y:178.5}],
    {town:{kind:'town',id:'potpass',elevations,placements}}).wallReview;
}

test('직선과 양쪽 모서리의 게임 렌더링에서 네 방향 단면과 접지를 검사한다',()=>{
  const {joins,issueCount}=inspect();
  assert.deepEqual(joins.map(j=>j.turn),[0,1,-1]);
  assert.equal(issueCount,0);
  for(const join of joins){
    assert.deepEqual(join.directions.map(d=>d.rotation),[0,1,2,3]);
    for(const d of join.directions){
      assert.ok(d.overlapSamples>0);
      assert.ok(Math.abs(d.seamOpacity-properties.shadowOpacity)<1e-6);
      assert.equal(d.sampleCount,join.turn ? 63 : 61);
      assert.deepEqual(d.lostPoints,[]);
    }
  }
});

test('초안 본체 이격과 그림자 누락 및 고도차를 따로 검출한다',()=>{
  const hidden=inspect({shadowOpacity:0});
  assert.equal(hidden.issueCount,3);
  assert.ok(hidden.joins.every(j=>j.directions.every(d=>d.lostPoints.length===d.sampleCount)));
  const moved=inspect({anchorX:1});
  assert.ok(moved.joins[0].directions.some(d=>!d.overlapSamples && d.seamOpacity>0));
  const raised=inspect({},true);
  assert.ok(raised.joins[1].directions.every(d=>d.lostPoints.length));
  assert.equal(raised.issueCount,1);
});
