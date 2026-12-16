import test from 'node:test';
import assert from 'node:assert/strict';
import {filterBuildingGuides} from '../../gui/buildingGuides.mjs';

test('guide search combines words across labels and metadata',()=>{
  const guides=[{id:'building-01',label:'4x4 남쪽 2층',roof:'flat',entrance:'south'}, {id:'building-02',label:'2x2 북쪽 1층',roof:'gable',entrance:'north'}];
  assert.deepEqual(filterBuildingGuides(guides,'4x4 남쪽').map(item=>item.id),['building-01']);
  assert.deepEqual(filterBuildingGuides(guides,'BUILDING flat').map(item=>item.id),['building-01']);
  assert.equal(filterBuildingGuides(guides,'없는 검색어').length,0);
  assert.equal(filterBuildingGuides(guides,'').length,2);
});
