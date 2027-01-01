"""맵 검수가 렌더링 프로필을 사용하는지 검증한다."""
import json
import hashlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from workflow.build_block_map_review import build_block_map_review, build_registered_map_review
from workflow.common.map_asset_sources import load_registered_map_review, read_registered_map_data
from workflow.common.map_tile_assets import registry_read_scope, load_registered_tiles
from workflow.common.game_render_metrics import load_game_render_metrics
from workflow.build_map_review import load_map_render_profiles


WORKFLOW_ROOT = Path(__file__).resolve().parents[2]


def load_exported_game_map(city_identifier):
    return load_registered_map_review(city_identifier)


class MapRenderProfileTests(unittest.TestCase):
    @registry_read_scope()
    def test_town_billboards_resolve_registered_originals(self):
        from workflow.build_block_map_review import load_current_texture_records
        current_texture_catalog = load_current_texture_records()
        self.assertEqual(current_texture_catalog['waypoint-guide-v1']['source'], 'assets/sprites/effects/waypoint/waypoint-guide-v1.png')
        for current_city_identifier in ('iseulon', 'reedhaven', 'stonewarm', 'grainstead', 'saltford'):
            current_map_record = load_registered_map_review(current_city_identifier)
            self.assertTrue(current_map_record['objects'])
            for current_object_record in current_map_record['objects']:
                current_texture_record = current_texture_catalog[current_object_record['textureKey']]
                self.assertTrue(current_texture_record['source'].startswith('assets/billboards/'))
                self.assertEqual(current_texture_record['repository'], 'slime-assets')


    def test_selected_texture_aliases_use_loaded_images(self):
        source = (WORKFLOW_ROOT / 'gui/ui/map/field-map-view.js').read_text()
        alias_source = source.split(' if(currentTextureRecords){', 1)[1].split('  if(!currentFieldMapMode)createTerrainAtlas', 1)[0]
        script = r"""
const assert = require('node:assert/strict');
const image = {}, currentTextureImages = {catalog: image}, currentSelectedGameKeys = {alias: 'catalog'};
const store = new Map();
const currentFieldScene = {textures: {exists: key => store.has(key), addImage: (key, value) => store.set(key, value)}};
function register() { ALIAS_SOURCE }
register(); assert.equal(store.get('alias'), image);
register(); assert.equal(store.size, 1);
currentSelectedGameKeys.missing = 'missing';
assert.throws(register, /선택 맵 이미지가 없습니다/);
""".replace('ALIAS_SOURCE', alias_source)
        result = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    @classmethod
    def review_output(cls):
        (WORKFLOW_ROOT / '.tmp').mkdir(exist_ok=True)
        if not hasattr(cls, '_review_output'):
            directory = TemporaryDirectory(dir=WORKFLOW_ROOT / '.tmp')
            cls.addClassCleanup(directory.cleanup)
            cls._review_output = build_block_map_review(Path(directory.name))
            cls.addClassCleanup(delattr, cls, '_review_output')
        return cls._review_output

    def test_guild_sprite_uses_asset_repository_original(self):
        current_output_directory = self.review_output()
        self.assertFalse((current_output_directory / 'block-building-tiles.json').exists())
        exported_texture_records = json.loads((current_output_directory / 'block-textures.json').read_text())
        guild_record = next(item for item in load_registered_map_review('stonewarm')['buildings'] if item['id'] == 'stonewarm-guild')
        guild_texture_identifier = guild_record['sprite']['textureKey']
        guild_texture_record = exported_texture_records[guild_texture_identifier]
        self.assertEqual(guild_texture_record['repository'], 'slime-assets')
        _, current_registered_tiles = load_registered_tiles()
        current_original_record = current_registered_tiles[guild_texture_record['source']]
        self.assertEqual(guild_texture_record['version'], current_original_record['version'])
        self.assertEqual(guild_texture_record['source'], f'assets/buildings/{guild_texture_identifier}.png')
        self.assertEqual(guild_texture_record['sha256'], current_original_record['sha256'])
        # 게시된 결계 사본과 공용 렌더러가 실제 manifest의 해시와 일치해야 한다.
        current_safe_records=json.loads((current_output_directory/'field-safe-visuals.json').read_text())
        self.assertTrue({'tower','aura'} <= set(current_safe_records))
        for current_safe_record in current_safe_records.values():
            current_image_path=current_output_directory/current_safe_record['image'].split('?')[0]
            self.assertEqual(hashlib.sha256(current_image_path.read_bytes()).hexdigest(),current_safe_record['provenance']['sha256'])
        import yaml
        current_vendor_manifest=yaml.safe_load((WORKFLOW_ROOT/'gui/ui/map/vendor/field-renderer/manifest.yaml').read_text())
        current_library_directory=current_output_directory/'vendor/field-renderer'/current_vendor_manifest['version']
        current_library_manifest=yaml.safe_load((current_library_directory/'manifest.yaml').read_text())
        for current_file_name,current_file_hash in current_library_manifest['files'].items():
            self.assertEqual(hashlib.sha256((current_library_directory/current_file_name).read_bytes()).hexdigest(),current_file_hash)
        self.assertTrue((current_output_directory/'field-map-view.js').is_file())

    @registry_read_scope()
    def test_all_town_reviews_use_the_game_export_as_the_only_layout_snapshot(self):
        self.assertFalse((WORKFLOW_ROOT / 'assets' / 'world').exists())
        for current_map_identifier in ('iseulon','reedhaven','stonewarm','dry-creek'):
            current_map_record = load_registered_map_review(current_map_identifier)
            self.assertTrue(current_map_record['provenance'])
            self.assertTrue(all(record['repository']=='slime-assets' for record in current_map_record['provenance']))

    def test_game_render_metrics_match_shared_constants_and_record_source_hash(self):
        source=WORKFLOW_ROOT/'gui/ui/map/vendor/field-renderer/manifest.yaml'
        metrics=load_game_render_metrics()
        script=f"import * as profile from '{(source.parent/'game-render-profile.mjs').as_uri()}'; console.log(profile.BUILDING_RENDER_BLOCK_HEIGHT)"
        height=float(subprocess.check_output(['node','--input-type=module','-e',script]))
        self.assertEqual(metrics['wallHeight'],height)
        self.assertEqual(metrics['canopyHeight'],height)
        self.assertIn({'path':source.relative_to(WORKFLOW_ROOT).as_posix(),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()},metrics['sources'])

    def test_building_review_templates_use_shared_profile_values(self):
        render_profile_values = load_map_render_profiles()
        self.assertEqual(render_profile_values['wall_height'], 80)
        self.assertEqual(render_profile_values['block_height'], 80)

        with self.assertRaisesRegex(ValueError, '로컬 맵 사본'):
            from workflow.build_map_review import build_map_review
            build_map_review(map_path='old-map.yaml')

    def run_map_probe(self, case, payload=''):
        probe = Path(__file__).with_name('map_review_probe.mjs')
        result = subprocess.run(['node', str(probe), case], input=payload, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_block_map_review_uses_shared_render_height(self):
        self.run_map_probe('height', (self.review_output() / 'block-render-profile.json').read_text())

    def test_game_backdrop_is_published_and_supported_by_all_review_maps(self):
        output = self.review_output()
        profile = json.loads((output / 'block-render-profile.json').read_text())
        original = WORKFLOW_ROOT.parent / 'slime-assets/assets/backgrounds/meadow-backdrop-v1.webp'
        self.assertEqual((output / profile['backdrop']).read_bytes(), original.read_bytes())
        menu = json.loads((output / 'block-map-index.json').read_text())
        maps = [entry['id'] for entry in menu if entry['kind'] in ('town', 'field')]
        self.assertTrue(maps)
        self.run_town_resolver("""
          const {createBackdrop,fitMapBackdrop,MAP_BACKGROUND_COLOR}=town.namespace;
          assert.equal(MAP_BACKGROUND_COLOR,'#0d1d28');
          const camera={width:800,height:600,zoom:1,setBounds(){}};
          const image={width:800,height:600,displayWidth:800,displayHeight:600,
            setDepth(){return this},setPosition(){return this},setScale(){return this},
            setTint(value){this.tint=value},setAlpha(value){this.alpha=value}};
          const scene={textures:{exists:()=>true},add:{image:()=>image}};
          for(const id of """ + json.dumps(maps) + """){
            fitMapBackdrop(createBackdrop(scene),camera,{columns:32,rows:32},
              {width:80,height:40},()=>({x:0,y:0}),id);
            assert.ok(Number.isInteger(image.tint),id);
            assert.equal(image.alpha,0.5);
          }
        """)

    def test_map_review_uses_game_character_effect_rules(self):
        template = (WORKFLOW_ROOT / 'gui/ui/map/block-map-review.html').read_text()
        self.assertNotIn('캐릭터 외곽 강조', template)
        self.assertIn('캐릭터 시인성 검수', template)
        self.run_map_probe('actor')

    def run_town_resolver(self, script):
        module = WORKFLOW_ROOT / 'gui/ui/map/vendor/field-renderer/town-renderer.mjs'
        # 압축된 내부 함수명에 의존하지 않고 실제 공개 모듈을 실행한다.
        setup = """
        import vm from 'node:vm';
        import {readFileSync} from 'node:fs';
        import assert from 'node:assert/strict';
        const context = vm.createContext({localStorage:{getItem:()=>null},document:{documentElement:{}}});
        const town = new vm.SourceTextModule(readFileSync(process.argv[1],'utf8'),{context});
        await town.link(specifier=>{
          assert.equal(specifier,'./phaser.mjs');
          return new vm.SourceTextModule('export class Scene {}',{context});
        });
        await town.evaluate();
        const {resolvePavingFrameForMap,resolveTownGroundFrame}=town.namespace;
        """
        return subprocess.run(['node','--experimental-vm-modules','--input-type=module','-e',setup+script,str(module)],
                              capture_output=True,text=True,check=True,timeout=10).stdout

    def test_town_adapter_replaces_only_planted_ground_and_connected_wall_ends(self):
        self.run_town_resolver("""
          const {drawGardenTile,drawCourtyardBend}=town.namespace;
          const image={once(){},setDisplaySize(){return this},setDepth(value){this.depth=value;return this}};
          const scene={textures:{exists:()=>true},add:{image:()=>image}};
          const point={x:0,y:0},size={width:80,height:40};
          const garden=(column)=>drawGardenTile(scene,{id:'waterknot'},{column,row:24},
            'dry-soil-branches',point,size,0,12);
          assert.equal(garden(5).depth,12);
          assert.equal(garden(6),undefined);
          assert.equal(garden(7).depth,12);
          const wall=(column,row)=>({textureKey:'field-dry-wall-v1',position:{column,row}});
          // 캐시가 빈 첫 화면에서도 직선 담의 원본으로 양쪽 모서리를 합성해야 한다.
          const source={width:384};
          const samples=new Set();
          const wallContext=new Proxy({
            createLinearGradient:()=>({addColorStop(){}}),
            drawImage(image,x,y){assert.equal(image,source);samples.add(y)},
          },{get:(target,key)=>target[key]??(()=>{})});
          scene.textures={
            exists:()=>false,
            get(key){
              assert.equal(key,'field-dry-wall-v1');
              return {getSourceImage:()=>source};
            },
            createCanvas:()=>({context:wallContext,refresh(){}}),
          };
          for(const [row,neighbor] of [[11,10],[14,15]]){
            samples.clear();
            const end=wall(23,row);
            const bend=objects=>drawCourtyardBend(scene,{id:'potpass'},end,objects,point,size,0,34);
            assert.equal(bend([end]),undefined);
            assert.equal(samples.size,0);
            assert.equal(bend([end,wall(20,neighbor)]).depth,34);
            assert.ok(Math.min(...samples)<160 && Math.max(...samples)>200);
            assert.equal(samples.has(156),row===11);
            assert.equal(samples.has(146),row===11);
          }
        """)

    def test_town_water_blends_depths_without_touching_land(self):
        self.run_town_resolver("""
          const {createTownWaterBlend}=town.namespace;
          const scene={textures:{exists:()=>true}};
          const map={columns:3,rows:3,terrainRows:['www','wqw','ggg'],
            terrainCodes:{q:'deep-water',w:'water',g:'grass'}};
          for(const id of ['waterknot','saltford','potpass','new-town']){
            const blend=createTownWaterBlend(scene,{...map,id},0);
            const center=blend({column:1,row:1},'deep-water');
            assert.ok(center.ground && center.blends(1,0));
            assert.equal(center.blends(0,1),false);
            assert.equal(blend({column:1,row:2},'grass'),undefined);
          }
          assert.equal(createTownWaterBlend(scene,{...map,terrainCodes:{w:'water'}},0),undefined);
        """)

    def test_town_renderer_draws_potpass_stairs_on_both_slopes(self):
        self.run_town_resolver("""
          const {drawCityDetails}=town.namespace;
          const map={id:'potpass',elevations:[[2,0,0],[1,1,2],[0,2,2]]};
          const image={setDepth(d){this.depth=d;return this},fillStyle(){return this},fillPoints(){}};
          const scene={add:{graphics:()=>image}};
          const draw=(column,kind)=>drawCityDetails(scene,map,{column,row:1},kind,
            {x:40,y:20},{width:80,height:40},0,100);
          assert.equal(draw(0,'stone').depth,101);
          assert.equal(draw(1,'paving').depth,101);
          assert.equal(draw(2,'stone'),undefined);
          assert.equal(draw(0,'grass'),undefined);
        """)

    def test_waterknot_garden_display(self):
        self.run_town_resolver("""
          const {gardenDecorationDisplay,gardenHouseDisplay}=town.namespace;
          const map={id:'waterknot',terrainRows:Array(26).fill('ddddddddddd'),terrainCodes:{d:'dry-soil-branches'}};
          const screen={x:0,y:0},size={width:80,height:40};
          for(const [row,textureKey,height,direction] of [
            [24,'town-herb-planter-v1',66,1],[25,'town-reedhaven-water-mint-bush-v1',56,-1],
          ]){
            const object={position:{column:4,row},textureKey,displayHeight:100};
            const {visual,anchor}=gardenDecorationDisplay(map,object,0,size,screen);
            assert.equal(Math.round(visual.displayHeight),height);
            assert.equal(anchor.x,direction*15.2);
            assert.equal(anchor.y,-direction*7.6);
            assert.equal(object.displayHeight,100);
            assert.equal(visual.position,object.position);
          }
          const house={id:'waterknot-house-14',sprite:{anchorY:.91}};
          const {sprite}=gardenHouseDisplay(map,house,0,size.width);
          assert.ok(Math.abs(sprite.displayWidthAdjustment+54.4)<1e-6);
          assert.equal(sprite.displayHeightAdjustment,sprite.displayWidthAdjustment);
          assert.equal(sprite.anchorY,house.sprite.anchorY);
          assert.equal(gardenHouseDisplay(map,house,1,size.width),house);
        """)

    def compare_game_frames(self, checks):
        """상수와 분기를 함께 실행한다. 프레임 이름 비교에는 YAML의 이미지 경로를 사용하지 않는다."""
        terrain = WORKFLOW_ROOT.parent / 'slime-frontend/src/game/terrain'
        with TemporaryDirectory() as output:
            bundle = Path(output) / 'game-ground.mjs'
            subprocess.run([
                str(WORKFLOW_ROOT / 'gui/node_modules/.bin/esbuild'),
                '--bundle', '--platform=node', '--format=esm', '--loader:.yaml=text',
                '--log-level=error', f'--outfile={bundle}',
            ], input="""
                export {resolvePavingFrameForMap, resolveTownGroundFrame} from './textures';
                export {TERRAIN_MAP_ID} from './terrainContract';
            """, cwd=terrain, text=True, check=True, timeout=15)
            self.run_town_resolver(f'import * as game from {json.dumps(bundle.as_uri())};' + checks)

    def test_city_roads_match_current_game_paving_sources(self):
        self.compare_game_frames("""
          const maps = new Set([...Object.values(game.TERRAIN_MAP_ID), 'unknown']);
          for (const id of ['stonewarm', 'saltford', 'reedhaven', 'grainstead']) assert.ok(maps.has(id));
          for (const id of maps)
            assert.equal(resolvePavingFrameForMap(id), game.resolvePavingFrameForMap(id), id);
        """)
        self.assertIn("resolveCityTileTextures(null,currentTerrainName,currentMapRecord.id,0).ground",(WORKFLOW_ROOT/'gui/ui/map/block-map-review.js').read_text())

    def test_town_ground_frames_match_game_resolver(self):
        self.compare_game_frames("""
          for (const map of Object.values(game.TERRAIN_MAP_ID))
            for (const terrain of ['gravel','stone','water','dry-soil-branches','grass'])
              assert.equal(resolveTownGroundFrame(map, terrain), game.resolveTownGroundFrame(map, terrain), map + terrain);
        """)

    def test_reedhaven_and_grainstead_use_registered_ground_textures(self):
        import yaml
        tiles=yaml.safe_load((WORKFLOW_ROOT/'gui/ui/map/config/tile-catalog.yaml').read_text())['tiles']
        assets={row['id']:row['asset'] for row in tiles}
        self.assertEqual(assets['stonewarm-granite-paving'],'assets/tiles/terrain/road/granite-slab-road-v1.png')
        self.assertEqual(assets['pebble-sand-base-v1'],'assets/tiles/terrain/non-road/pebble-sand-base-v1.png')
        self.run_town_resolver("""
          assert.equal(resolvePavingFrameForMap('reedhaven'),'stonewarm-granite-paving');
          assert.equal(resolvePavingFrameForMap('grainstead'),'pebble-sand-base-v1');
        """)

    def test_reedhaven_uses_registered_building_sprites(self):
        from workflow.build_block_map_review import load_current_texture_records
        current_review_record = build_registered_map_review('reedhaven')
        textures = load_current_texture_records()
        self.assertNotIn('buildingTileOverrides', current_review_record)
        self.assertEqual(len(current_review_record['buildings']), 13)
        self.assertTrue(any(current_building_record['facilityKind'] == 'residence' for current_building_record in current_review_record['buildings']))
        for current_building_record in current_review_record['buildings']:
            texture = textures[current_building_record['sprite']['textureKey']]
            self.assertEqual(texture['repository'], 'slime-assets')
            self.assertTrue(texture['source'].startswith('assets/buildings/'))
            self.assertNotIn('blocks', current_building_record)

    def test_reedhaven_guild_has_sprite_collision_footprint(self):
        current_map_record = load_exported_game_map('reedhaven')
        current_building_record = next(item for item in current_map_record['buildings'] if item['id'] == 'reedhaven-guild')
        self.assertEqual((current_building_record['width'], current_building_record['height']), (4, 4))
        self.assertEqual(current_building_record['entrance'], {'column': 12, 'row': 12})

    def test_reedhaven_inn_has_sprite_collision_footprint(self):
        current_map_record = load_exported_game_map('reedhaven')
        current_building_record = next(item for item in current_map_record['buildings'] if item['id'] == 'reedhaven-inn')
        self.assertEqual((current_building_record['width'], current_building_record['height']), (4, 4))
        self.assertEqual(current_building_record['origin'], {'column': 5, 'row': 17})
        self.assertEqual(current_building_record['facing'], 'east')
        self.assertEqual(current_building_record['entrance'], {'column': 9, 'row': 19})

    def test_reedhaven_buildings_have_one_wall_floor(self):
        reedhaven_map_record = load_exported_game_map('reedhaven')

        for building_record in reedhaven_map_record['buildings']:
            self.assertEqual(building_record['floors'], 1, building_record['id'])

    def test_reedhaven_entrances_touch_paved_or_dirt_roads(self):
        reedhaven_map_record = load_exported_game_map('reedhaven')

        for building_record in reedhaven_map_record['buildings']:
            entrance_record = building_record['entrance']
            self.assertIn(reedhaven_map_record['terrainRows'][entrance_record['row']][entrance_record['column']], ('p','d'), building_record['id'])
            column_minimum = building_record['origin']['column']
            column_maximum = column_minimum + building_record['width'] - 1
            row_minimum = building_record['origin']['row']
            row_maximum = row_minimum + building_record['height'] - 1
            entrance_distance = min(abs(entrance_record['column'] - current_column) + abs(entrance_record['row'] - current_row) for current_column in range(column_minimum, column_maximum + 1) for current_row in range(row_minimum, row_maximum + 1))
            self.assertEqual(entrance_distance, 1, building_record['id'])

    def test_stonewarm_uses_registered_building_sprites(self):
        current_review_record = build_registered_map_review('stonewarm')
        self.assertNotIn('buildingTileOverrides', current_review_record)
        for current_building_record in current_review_record['buildings']:
            self.assertTrue(current_building_record['sprite']['textureKey'].startswith('town-stonewarm-'))
            self.assertNotIn('faces', current_building_record)

    def test_stonewarm_review_preserves_registered_terrain_layout(self):
        current_source_provenance = []
        current_source_record = read_registered_map_data('city_layouts/stonewarm.yaml', current_source_provenance)
        current_review_record = build_registered_map_review('stonewarm')
        self.assertEqual(current_review_record['terrainRows'], current_source_record['terrainRows'])
        self.assertEqual(current_review_record['columns'], current_source_record['columns'])
        self.assertEqual(current_review_record['rows'], current_source_record['rows'])
        self.assertTrue(current_source_provenance)
        self.assertIn(current_source_provenance[0], current_review_record['provenance'])

    def test_stonewarm_guild_and_inn_use_the_approved_footprints(self):
        current_map_record = load_exported_game_map('stonewarm')
        current_building_records = {item['id']: item for item in current_map_record['buildings']}
        self.assertEqual(current_building_records['stonewarm-guild']['entrance'], {'column': 12, 'row': 15})
        self.assertEqual(current_building_records['stonewarm-inn']['entrance'], {'column': 11, 'row': 19})

    @registry_read_scope()
    def test_city_game_and_review_share_flat_sprite_buildings(self):
        for current_city_identifier in ('iseulon', 'reedhaven', 'stonewarm', 'grainstead', 'saltford'):
            current_source_record = load_exported_game_map(current_city_identifier)
            current_review_record = build_registered_map_review(current_city_identifier)
            self.assertEqual(current_source_record['buildings'], current_review_record['buildings'])
            self.assertEqual(current_review_record.get('ramps', []) , [])
            for current_building_record in current_review_record['buildings']:
                self.assertNotIn('blocks', current_building_record)
                self.assertNotIn('faces', current_building_record)
                self.assertGreater(current_building_record['sprite']['contentWidth'], 0)
                self.assertLessEqual(current_building_record['sprite']['contentWidth'], 1)

    def test_map_review_lists_applied_sources_and_normalization_warnings(self):
        map_review_template = (WORKFLOW_ROOT / 'gui/ui/map/block-map-review.html').read_text(encoding='utf-8')
        textures = json.loads((self.review_output() / 'block-textures.json').read_text())
        tiles = [item for item in textures.values() if '/tiles/' in item['source']]
        self.assertTrue(tiles)
        for tile in tiles:
            self.assertEqual(bool(tile['normalization_warning']),
                             tile['source_size'] != tile['expected_source_size'], tile['source'])
        self.run_map_probe('sources')

        self.assertIn('지형 타일 원본', map_review_template)
        self.assertIn('<details class="applied-tile-sources">', map_review_template)
        self.assertIn('tile-source-warning', map_review_template)
        self.assertIn('applied-tile-sources img', map_review_template)

    def test_only_the_matching_exit_uses_guard_bounds(self):
        self.run_map_probe('guardLabels')

    def test_guard_center_draws_above_all_four_tiles_after_rotation(self):
        self.run_map_probe('guardDepth')

    def test_camera_keeps_visible_ground_inside_world_view(self):
        self.run_map_probe('cameraBounds')

    def test_map_review_groups_controls_and_supports_keyboard_navigation(self):
        map_review_template = (WORKFLOW_ROOT / 'gui/ui/map/block-map-review.html').read_text(encoding='utf-8')

        self.assertIn('map-toolbar-group', map_review_template)
        self.assertIn('시점 도구', map_review_template)
        self.assertIn('검수 대상', map_review_template)
        self.assertIn('표시 옵션', map_review_template)
        self.assertIn('role="status"', map_review_template)
        self.assertIn('tabindex="0"', map_review_template)
        self.run_map_probe('keyboard')

    def test_shared_renderer_draws_tile_boundaries(self):
        adapter=(WORKFLOW_ROOT/'gui/ui/map/field-map-view.js').read_text(encoding='utf-8')
        tile='function drawReviewTileBoundary('+adapter.split('function drawReviewTileBoundary(',1)[1].split('\n}',1)[0]+'\n}'
        script=r"""
const assert=require('node:assert/strict');let edges=false,strokes=0,points=[];
const TILE_BOUNDARY_LINE_COLOR=1,FIELD_TILE_BOUNDARY_ALPHA=.5;
const graphic={setDepth(){return this},lineStyle(){},beginPath(){},moveTo(x,y){points.push([x,y])},lineTo(x,y){points.push([x,y])},closePath(){},strokePath(){}};
__TILE_FUNCTION__
drawReviewTileBoundary({add:{graphics:()=>graphic}},{x:10,y:20},80,40,1);
assert.deepEqual(points,[[10,0],[50,20],[10,40],[-30,20]]);
""".replace('__TILE_FUNCTION__',tile)
        result=subprocess.run(['node','-e',script],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertGreaterEqual(adapter.count('drawReviewTileBoundary(currentFieldScene,'),2)


    def test_map_selector_allows_only_same_kind_navigation(self):
        self.run_map_probe('selection')
