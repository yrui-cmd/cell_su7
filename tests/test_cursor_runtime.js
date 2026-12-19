// Run with node. Exercise the actual JSX in an in-memory Illustrator DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const scripts = fs.existsSync(path.join(root, 'scripts/cell_lct_trace.jsx')) ?
  path.join(root, 'scripts') : path.join(root, 'plugins/cell_su7/skills/cell_su7/scripts');
const read = name => fs.readFileSync(path.join(scripts, name), 'utf8');

function collection(make) {
  const list = [];
  list.add = () => {
    const item = make();
    item.zOrder = () => {};
    item.parentList = list;
    item.remove = () => {
      const at = item.parentList.indexOf(item);
      if (at !== -1) item.parentList.splice(at, 1);
    };
    item.move = (target) => {
      if (!target.pathItems) return; // Relative stacking among siblings keeps the parent.
      item.remove();
      item.parentList = item.textRange ? target.textFrames : target.pathItems;
      item.parentList.push(item);
    };
    list.push(item);
    return item;
  };
  return list;
}

function container() {
  const textFrames = collection(() => ({textRange: {characterAttributes: {}, paragraphAttributes: {}}}));
  textFrames.pointText = textFrames.add;
  const pathItems = collection(() => ({
    setEntirePath(p) {
      assert(p.length > 1 && p.every(point => point.every(Number.isFinite)));
      this.coords = JSON.parse(JSON.stringify(p));
      this.pathPoints = p.map(() => ({}));
    },
    pathPoints: collection(() => ({}))
  }));
  return {textFrames, pathItems, groupItems: collection(container), rasterItems: [],
          placedItems: [], compoundPathItems: []};
}

function fixture(mode, count = 14, cancelAt = Infinity) {
  const layers = collection(container);
  const base = layers.add();
  base.name = 'native';
  const artboards = [{artboardRect: [0, 500, 750, 0]}];
  artboards.getActiveArtboardIndex = () => 0;
  const view = new Proxy({zoom: 1.27, bounds: [-5, 510, 810, -4]}, {
    set() { throw Error('changed Illustrator view'); }
  });
  const doc = {layers, artboards, name:'source.ai', activeLayer:base, activeView:view,
               groupItems:base.groupItems};
  const atoms = Array.from({length:count}, (_, i) => {
    const x = 10 + i%6*100, y = 30 + Math.floor(i/6)*115;
    const anchor = a => ({a, l:a, r:a});
    const objectName = 'object' + i;
    if (i === 1) return {kind:'text', objectName, text:{position:[x,y], contents:'A中🦋',
       fillColor:[5,15,25], fontSize:12, opacity:100}};
    return {kind:'path', objectName, paintParts:[{filled:true, fillColor:[5,15,25], opacity:100}],
      subpaths:[{closed:true, points:[[x,y],[x+22,y],[x+22,y+12]].map(anchor)}]};
  });
  const contours = atoms.map(atom => {
    if (atom.kind === 'text') return [];
    const [x,y] = atom.subpaths[0].points[0].a;
    return [{points:[[x,y],[x+22,y],[x+22,y+12]],distances:[0,22,34]},
            {points:[[x+33,y+30],[x+34,y+30]],distances:[0,1]}];
  });
  const data = {cache:{atoms, view_box:[0,0,700,440], source_sha256:'sample',
    batches:[{group_name:'work',atom_indices:atoms.map((a,i)=>i)}]},
    geometry:{sourceSha256:'sample', contours, display:{widthMm:300, heightMm:190, basis:'test'}},
    batch:{atoms, viewBox:[0,0,700,440]}};
  const frames = [], labels = new Set();
  let clock = 0, mark = 0;
  class File {
    constructor(key) {this.key = key;}
    get exists() {return this.key === 'stop' ? frames.length >= cancelAt : !!data[this.key];}
    open() {return true;}
    write(s) {data[this.key] = JSON.parse(s); return true;}
    read() {return JSON.stringify(data[this.key]);}
    close() {}
  }
  const env = vm.createContext({
    File, RGBColor:function(){}, PointType:{CORNER:1}, Justification:{LEFT:0},
    ElementPlacement:{}, ZOrderMethod:{}, $:{
      evalFile(file) {return vm.runInContext(read(file.key), env);},
      gc(){}, sleep(ms){clock += ms;},
      get hiresTimer(){const elapsed = clock - mark; mark = clock; return elapsed * 1000;}
    },
    app:{documents:[doc],activeDocument:doc, textFonts:[], redraw(){
      clock += 1;
      const markers = layers.slice(1).flatMap(l => l.groupItems.filter(g => !g.hidden &&
        g.pathItems.length >= 4));
      for (const m of markers) for (const t of m.textFrames) labels.add(t.contents);
      frames.push(markers.map(m => m.pathItems.at(-1).coords[0]));
    }},
    CELL_LCT_CACHED_CONFIG:{operation:mode, targetDocumentName:doc.name, targetLayerName:base.name,
      maxWidthFraction:.72, maxHeightFraction:.78, placement:'center', maxCursorCmPerSecond:3,
      cachePath:'cache', traceGeometryPath:'geometry', tracePlacementPath:'placement',
      cursorRuntimePath:'cell_lct_cursors.jsx', traceRuntimePath:'cell_lct_trace.jsx',
      cancelFile:'stop', rootGroupName:'test', batchGroupName:'work', batchJsonPath:'batch'}
  });
  function run() {
    const status = vm.runInContext(read('cell_lct_cached_runtime.jsx'), env, {timeout:5000});
    assert.equal(layers.length, 1, 'leftover presentation layer');
    assert.equal(doc.activeLayer, base);
    return status;
  }
  return {run, doc, frames, labels, env};
}

for (const mode of ['draw','trace']) {
  const f = fixture(mode);
  const result = f.run();
  assert.match(result, /^OK\|.*created=14\|skipped=0/);
  assert.equal(Math.max(...f.frames.map(frame=>frame.length)), 12);
  assert.deepEqual([...f.labels].sort(), ['AI 01','AI 02','AI 03']);
  assert.equal(f.frames.at(-1).length, 0);
  if (mode === 'trace') {
    assert(+result.match(/peak_cm_s=([\d.]+)/)[1] <= 3.00001);
    assert(new Set(f.frames[0].map(p=>p.join(','))).size > 1);
  } else {
    assert(f.frames[0].every(p=>p[0] === 375 && p[1] === 250));
    assert(f.frames.some(frame => frame.length === 2));
  }
  const group = f.doc.groupItems[0].groupItems[0];
  assert.equal(group.pathItems.length, 13);
  assert.equal(group.textFrames[0].contents, 'A中🦋');
  f.frames.length = 0;
  assert.match(f.run(), /^OK\|.*created=0\|skipped=14/);
  assert(f.frames.every(frame => !frame.length));
  assert.equal(group.pathItems.length, 13);
  const stop = fixture(mode, 14, 4);
  assert.match(stop.run(), /Presentation stopped|TRACE_CANCELLED/);
  assert.equal(stop.frames.at(-1).length, 0);
  const sparse = fixture(mode, 1);
  assert.match(sparse.run(), /^OK\|.*created=1/);
  assert.deepEqual([...sparse.labels], ['AI 01']);
}
console.log('Illustrator cursor runtime passed for quick, trace, sparse, resume and cancel.');
