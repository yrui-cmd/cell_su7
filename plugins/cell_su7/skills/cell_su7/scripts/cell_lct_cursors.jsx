// Native temporary artwork only. All coordinates are document points; never change the view.
(function (rgb) {
  var palette = [
    [18,103,255], [250,49,92], [88,70,238], [0,182,151], [255,133,16], [161,62,236],
    [2,177,83], [0,172,239], [239,33,172], [0,172,179], [32,124,238], [132,70,232]
  ];
  var shape = [[0,0],[7,28],[12,20],[20,31],[26,26],[18,17],[28,14]];
  var white = [255,255,255];

  function path(group, points, fill, stroke, weight, opacity) {
    var item = group.pathItems.add();
    item.setEntirePath(points);
    item.filled = !!fill;
    item.stroked = !!stroke;
    if (fill) { item.closed = true; item.fillColor = rgb(fill); }
    if (stroke) { item.strokeColor = rgb(stroke); item.strokeWidth = weight; }
    item.opacity = opacity;
    return item;
  }
  function rectangle(x, y, w, h) {
    return [[x,y],[x+w,y],[x+w,y-h],[x,y-h],[x,y]];
  }

  function marker(layer, rank, unit, board, quick) {
    var color = palette[rank], group = layer.groupItems.add(), seen = [], age = 6;
    var origin = [board[0],board[1]], seed = [origin,[origin[0]+unit,origin[1]-unit]];
    var tip = null, badge = null, text = null, box = null, guide = null;
    var tail = path(group, seed, null, color, 1.4*unit, 39);
    var near = path(group, seed, null, color, 2.4*unit, 79);
    var ring = path(group, seed, null, color, 1.6*unit, 80);
    if (quick) {
      box = path(group, seed, null, color, unit, 82);
      guide = path(group, seed, null, color, .8*unit, 40);
      try { guide.strokeDashes = [5*unit,4*unit]; } catch (noDashes) {}
    }
    if (rank < 3) {
      badge = path(group, rectangle(0,0,52*unit,21*unit), color, white, .8*unit, 100);
      text = layer.textFrames.pointText([0,0]);
      text.contents = "AI 0" + (rank+1);
      text.textRange.characterAttributes.size = 12*unit;
      text.textRange.characterAttributes.fillColor = rgb(white);
      text.move(group, ElementPlacement.PLACEATBEGINNING);
    }
    var arrow = path(group, [[0,0],[1,0],[1,1]], color, white, 1.3*unit, 100);

    function hide() {
      seen = []; age = 6;
      if (quick) { box.hidden = true; guide.hidden = true; }
      group.hidden = true;
    }
    function remember(p) {
      var last = seen[seen.length-1];
      if (last && last[0] === p[0] && last[1] === p[1]) return;
      seen.push([p[0],p[1]]);
      if (seen.length > 7) seen.shift();
    }
    function move(point, click, anchor, vertices) {
      group.hidden = false;
      var x=point[0], y=point[1], i, points=[], scale=unit*(click ? .83 : 1);
      if (click) { age = 0; tip = [x,y]; }
      var sx = x+30*unit>board[2] ? -1 : 1, sy = y-33*unit<board[3] ? -1 : 1;
      for (i=0;i<shape.length;i+=1) points.push([x+shape[i][0]*scale*sx,y-shape[i][1]*scale*sy]);
      arrow.setEntirePath(points);
      arrow.closed = true;
      if (text) {
        var left = x+77*unit>board[2] ? x-64*unit : x+18*unit;
        var top = y-54*unit<board[3] ? y+28*unit : y-29*unit;
        badge.setEntirePath(rectangle(left,top,52*unit,21*unit));
        badge.closed = true;
        text.position = [left+11*unit,top-4*unit];
      }
      if (vertices) {
        for (i=Math.max(0,vertices.length-7);i<vertices.length;i+=1) remember(vertices[i]);
      }
      remember(point);
      near.hidden = seen.length < 2;
      tail.hidden = seen.length < 4;
      if (seen.length>1) near.setEntirePath(seen.slice(Math.max(0,seen.length-3)));
      if (seen.length>3) tail.setEntirePath(seen.slice(0,seen.length-2));
      ring.hidden = age>=6;
      if (age<6) {
        var radius = unit*(4+19*(1-Math.pow(1-age/6,3)));
        points = [];
        for (i=0;i<20;i+=1) {
          var theta = Math.PI*i/10;
          points.push([tip[0]+Math.cos(theta)*radius,tip[1]+Math.sin(theta)*radius]);
        }
        ring.setEntirePath(points); ring.closed=true;
        ring.opacity=80*(1-age/6);
        age+=1;
      }
      if (quick) {
        box.hidden = guide.hidden = !anchor;
        if (anchor) {
          box.setEntirePath(rectangle(anchor[0],anchor[1],x-anchor[0],anchor[1]-y));
          guide.setEntirePath([[board[0],y],[x,y],[x,board[1]]]);
        }
      }
    }
    hide();
    return {group:group, move:move, hide:hide, color:color};
  }

  function limits(atom, map) {
    if (atom.kind==="text") {
      var p=map(atom.text.position);
      return [p,p];
    }
    var x=Infinity,y=Infinity,r=-Infinity,b=-Infinity;
    for (var j=0;j<atom.subpaths.length;j+=1) {
      var contour = atom.subpaths[j].points;
      for (var k=0;k<contour.length;k+=1) {
        var a=contour[k].a;
        x=Math.min(x,a[0]);y=Math.min(y,a[1]);r=Math.max(r,a[0]);b=Math.max(b,a[1]);
      }
    }
    return isFinite(x) ? [map([x,y]),map([r,b])] : null;
  }

  function batch(doc, board, map, total, cancelFile) {
    var unit=.83/Math.max(.001,doc.activeView.zoom);
    var previous=doc.activeLayer, layer=doc.layers.add(), pointers=[], last=[];
    var center=[(board[0]+board[2])/2,(board[1]+board[3])/2];
    var dense=total>600, travel=dense ? 3 : (total>100 ? 7 : 14);
    var drag=dense ? 2 : (total>100 ? 5 : 10);
    try { layer.name="SU7_CURSOR_PREVIEW"; }
    catch (error) { close(); throw error; }
    function wave(atoms) {
      var frames=[], i, k;
      for (i=0;i<atoms.length;i+=1) {
        var rect=limits(atoms[i],map);
        if (rect) frames.push(rect);
      }
      if (!frames.length) return true;
      for (i=pointers.length;i<frames.length;i+=1) pointers.push(marker(layer,i,unit,board,true));
      for (i=frames.length;i<pointers.length;i+=1) pointers[i].hide();
      for (k=0;k<=travel+drag;k+=1) {
        if (cancelFile && cancelFile.exists) return false;
        for (i=0;i<frames.length;i+=1) {
          var start=last[i] || center, a=frames[i][0], b=frames[i][1];
          var t=k<=travel ? k/travel : (k-travel)/drag;
          var q=t*t*(3-2*t), p, anchor=null;
          if (k<=travel) {
            var dx=a[0]-start[0],dy=a[1]-start[1];
            var bend=(i%2 ? 1 : -1)*(.15+(i%3)*.054)*4*q*(1-q);
            p=[start[0]+dx*q-dy*bend,start[1]+dy*q+dx*bend];
            if (!last[i]) {
              var angle=2*Math.PI*i/frames.length-Math.PI/2, spread=q*(1-q);
              p[0]+=Math.cos(angle)*(board[2]-board[0])*.52*spread;
              p[1]+=Math.sin(angle)*(board[1]-board[3])*.74*spread;
            }
            p[0]=Math.max(board[0],Math.min(board[2],p[0]));
            p[1]=Math.max(board[3],Math.min(board[1],p[1]));
          } else {
            p=[a[0]+(b[0]-a[0])*q,a[1]+(b[1]-a[1])*q];
            if (b[0]-a[0]>8*unit && a[1]-b[1]>5*unit) anchor=a;
          }
          pointers[i].move(p,k===travel,anchor);
        }
        app.redraw();
        if (!dense) $.sleep(12);
      }
      for (i=0;i<frames.length;i+=1) {
        last[i]=frames[i][1];
        pointers[i].hide();
      }
      return true;
    }
    function close() {
      try { layer.remove(); }
      finally { doc.activeLayer=previous; app.redraw(); }
    }
    return {wave:wave,close:close};
  }
  return {marker:marker,batch:batch,count:palette.length};
});
