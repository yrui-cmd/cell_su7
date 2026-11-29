(function (config, runtime) {
  var FRAME_MS = 50;
  var WORKER_COUNT = 12;
  var COLORS = [
    [34, 168, 209], [128, 99, 220], [219, 83, 125], [40, 183, 135],
    [223, 163, 38], [200, 76, 157], [38, 189, 206], [100, 99, 220],
    [232, 135, 56], [131, 186, 48], [175, 97, 206], [27, 184, 173]
  ];
  var ARROW = [[0, 0], [0, 16], [4, 12], [7.5, 20], [11, 18], [8, 11], [15, 11]];

  var speed = config.maxCursorCmPerSecond;
  if (!(speed > 0 && speed <= 3)) throw new Error("TRACE_SPEED_OUT_OF_RANGE");
  var cache = runtime.readJson(config.cachePath);
  var trace = runtime.readJson(config.traceGeometryPath);
  if (trace.sourceSha256 !== cache.source_sha256 || trace.contours.length !== cache.atoms.length) {
    throw new Error("TRACE_GEOMETRY_MISMATCH");
  }
  var document = app.activeDocument;
  if (document.name !== config.targetDocumentName) throw new Error("TRACE_TARGET_NOT_ACTIVE");
  var targetLayer = runtime.findTargetLayer(document);
  var previousLayer = document.activeLayer;
  var placement = bindPlacement();
  var view = document.activeView;
  var viewBounds = view.bounds;
  var board = placement.artboard;
  view.centerPoint = [(board[0] + board[2]) / 2, (board[1] + board[3]) / 2];
  view.zoom *= Math.min((viewBounds[2] - viewBounds[0]) / ((board[2] - board[0]) * 1.08),
                        (viewBounds[1] - viewBounds[3]) / ((board[1] - board[3]) * 1.08));
  app.redraw();
  viewBounds = view.bounds;
  // The visible art pane fits inside this calibrated window or display extent.
  // Using the larger ratio makes the per-cursor physical limit conservative.
  var mmPerPoint = Math.max(trace.display.widthMm / (viewBounds[2] - viewBounds[0]),
                            trace.display.heightMm / (viewBounds[1] - viewBounds[3]));
  if (!(mmPerPoint > 0 && isFinite(mmPerPoint))) throw new Error("TRACE_VIEW_SCALE_UNAVAILABLE");
  var speedMm = speed * 10;
  var strokeStep = speedMm * FRAME_MS / (1000 * mmPerPoint * placement.scale);
  var cursorScale = 5 / (20 * mmPerPoint);
  var root = runtime.ensureRootGroup(document, targetLayer, config.rootGroupName);
  var entries = [];
  var skipped = 0;
  var created = 0;
  var traced = 0;
  var maximumActive = 0;
  var peakSpeed = 0;
  var frameCount = 0;
  var stopFile = new File(config.cancelFile);

  function bindPlacement() {
    var file = new File(config.tracePlacementPath);
    if (file.exists) {
      var saved = runtime.readJson(config.tracePlacementPath);
      var artboard = document.artboards[saved.index];
      if (saved.sourceSha256 !== cache.source_sha256 || !artboard ||
          artboard.artboardRect.join(",") !== saved.artboard.join(",")) {
        throw new Error("TRACE_ORIGINAL_ARTBOARD_CHANGED");
      }
      document.artboards.setActiveArtboardIndex(saved.index);
      return saved;
    }
    var current = runtime.targetPlacement(document, cache.view_box);
    file.encoding = "UTF-8";
    if (!file.open("w")) throw new Error("TRACE_PLACEMENT_WRITE_FAILED");
    var stored = '{"sourceSha256":"' + cache.source_sha256 + '","index":' +
      document.artboards.getActiveArtboardIndex() + ',"artboard":[' + current.artboard.join(",") +
      '],"origin":[' + current.origin.join(",") + '],"scale":' + current.scale + '}';
    var written = file.write(stored);
    file.close();
    if (!written) throw new Error("TRACE_PLACEMENT_WRITE_FAILED");
    return current;
  }

  function map(point) {
    return runtime.mapPoint(point, cache.view_box, placement.scale, placement.origin[0], placement.origin[1]);
  }

  function distance(a, b) {
    var x = a[0] - b[0], y = a[1] - b[1];
    return Math.sqrt(x * x + y * y);
  }

  function traceClock() {
    var elapsed = 0;
    $.hiresTimer; // Reset the interval counter before accumulating milliseconds.
    return function () {
      elapsed += Math.max(0, $.hiresTimer) / 1000;
      return elapsed;
    };
  }

  function collectEntries() {
    for (var bi = 0; bi < cache.batches.length; bi += 1) {
      var batch = cache.batches[bi];
      var group = runtime.findNamedGroup(root, batch.group_name);
      if (group === null) {
        group = root.groupItems.add();
        group.name = batch.group_name;
      }
      group.zOrder(ZOrderMethod.BRINGTOFRONT);
      for (var ai = 0; ai < batch.atom_indices.length; ai += 1) {
        var index = batch.atom_indices[ai];
        var atom = cache.atoms[index];
        var items = [];
        var total = atom.kind === "text" ? 1 : atom.paintParts.length;
        var complete = true;
        for (var pi = 0; pi < total; pi += 1) {
          var item = runtime.findNamedArtwork(group, runtime.paintItemName(atom, pi));
          items.push(item);
          if (item === null) complete = false;
        }
        if (complete) skipped += 1;
        entries.push({index: entries.length, group: group, atom: atom, items: items,
                      outlines: trace.contours[index], complete: complete});
      }
    }
  }

  function nextAbove(entry, paint) {
    for (var pi = paint + 1; pi < entry.items.length; pi += 1) {
      if (entry.items[pi] !== null) return entry.items[pi];
    }
    for (var i = entry.index + 1; i < entries.length && entries[i].group === entry.group; i += 1) {
      var items = entries[i].items;
      for (var j = 0; j < items.length; j += 1) {
        if (items[j] !== null) return items[j];
      }
    }
    return null;
  }

  function finishArtwork(entry) {
    var atom = entry.atom;
    var added = [];
    try {
      for (var i = 0; i < entry.items.length; i += 1) {
        if (entry.items[i] !== null) continue;
        var item = atom.kind === "text" ?
          runtime.createText(atom, entry.group, targetLayer, cache.view_box, placement.scale,
                            placement.origin[0], placement.origin[1]) :
          runtime.createPaint(atom, atom.paintParts[i], entry.group, targetLayer, cache.view_box, placement.scale,
                             placement.origin[0], placement.origin[1]);
        added.push(i);
        entry.items[i] = item;
        var higher = nextAbove(entry, i);
        if (higher !== null) item.move(higher, ElementPlacement.PLACEAFTER);
        item.name = runtime.paintItemName(atom, i);
      }
    } catch (error) {
      for (var ai = added.length - 1; ai >= 0; ai -= 1) {
        var index = added[ai];
        entry.items[index].remove();
        entry.items[index] = null;
      }
      throw error;
    }
    entry.complete = true;
    created += 1;
    if (entry.outlines.length) traced += 1;
    if (created % 16 === 0) $.gc();
  }

  function setupCursor(layer, index) {
    var marker = layer.groupItems.add();
    var arrow = layer.pathItems.add();
    var startingShape = [];
    for (var i = 0; i < ARROW.length; i += 1) {
      startingShape.push([board[0] + ARROW[i][0] * cursorScale, board[1] - ARROW[i][1] * cursorScale]);
    }
    arrow.setEntirePath(startingShape);
    arrow.closed = true;
    arrow.filled = true;
    arrow.fillColor = runtime.rgbColor(COLORS[index]);
    arrow.stroked = true;
    arrow.strokeColor = runtime.rgbColor([255, 255, 255]);
    arrow.strokeWidth = 0.85 * cursorScale;
    arrow.move(marker, ElementPlacement.PLACEATEND);
    var label = layer.textFrames.pointText([0, 0]);
    label.contents = "DRAW " + (index + 1 < 10 ? "0" : "") + (index + 1);
    label.textRange.characterAttributes.size = 10.5 * cursorScale;
    label.textRange.characterAttributes.fillColor = runtime.rgbColor(COLORS[index]);
    label.move(marker, ElementPlacement.PLACEATEND);
    marker.hidden = true;
    return {marker: marker, arrow: arrow, label: label, color: COLORS[index],
            next: Math.floor(entries.length * index / WORKER_COUNT),
            end: Math.floor(entries.length * (index + 1) / WORKER_COUNT),
            entry: null, point: null, lastTip: null, done: false};
  }

  function hide(worker) {
    worker.marker.hidden = true;
    worker.point = null;
  }

  function cursorAt(worker, point) {
    var vertices = [];
    for (var i = 0; i < ARROW.length; i += 1) {
      vertices.push([point[0] + ARROW[i][0] * cursorScale, point[1] - ARROW[i][1] * cursorScale]);
    }
    worker.arrow.setEntirePath(vertices);
    worker.arrow.closed = true;
    worker.label.position = [point[0] + 14 * cursorScale, point[1] - 13 * cursorScale];
    worker.marker.hidden = false;
    worker.point = point;
  }

  function startPiece(worker) {
    var outline = worker.entry.outlines[worker.part];
    var start = map(outline ? outline.points[0] : worker.entry.atom.text.position);
    worker.startPoint = start;
    worker.readyAt = worker.lastTip === null ? 0 :
      worker.lastShown + distance(worker.lastTip, start) * mmPerPoint * 1000 / speedMm;
    worker.distance = 0;
    worker.pointIndex = 0;
    worker.stroke = null;
    worker.phase = "waiting";
    hide(worker);
  }

  function extendStroke(worker, preview) {
    var outline = worker.entry.outlines[worker.part];
    var offsets = outline.distances;
    var total = offsets[offsets.length - 1];
    worker.distance = Math.min(total, worker.distance + strokeStep);
    while (worker.pointIndex + 1 < offsets.length && offsets[worker.pointIndex + 1] <= worker.distance) {
      worker.pointIndex += 1;
    }
    var points = [], i;
    for (i = 0; i <= worker.pointIndex; i += 1) points.push(map(outline.points[i]));
    if (worker.pointIndex + 1 < offsets.length && offsets[worker.pointIndex] < worker.distance) {
      var fraction = (worker.distance - offsets[worker.pointIndex]) /
                     (offsets[worker.pointIndex + 1] - offsets[worker.pointIndex]);
      var a = outline.points[worker.pointIndex], b = outline.points[worker.pointIndex + 1];
      points.push(map([a[0] + (b[0] - a[0]) * fraction, a[1] + (b[1] - a[1]) * fraction]));
    }
    if (worker.stroke === null) {
      var path = preview.pathItems.add();
      path.setEntirePath(points);
      path.filled = false;
      path.stroked = true;
      path.strokeColor = runtime.rgbColor(worker.color);
      path.strokeWidth = 2.1 * cursorScale;
      path.move(worker.ink, ElementPlacement.PLACEATEND);
      worker.stroke = path;
    } else {
      worker.stroke.setEntirePath(points);
    }
    cursorAt(worker, points[points.length - 1]);
    if (worker.distance >= total) worker.phase = "complete-piece";
  }

  function nextCharacter(contents, position) {
    var first = contents.charCodeAt(position);
    var second = contents.charCodeAt(position + 1);
    return position + (first >= 0xd800 && first <= 0xdbff && second >= 0xdc00 && second <= 0xdfff ? 2 : 1);
  }

  function step(worker, preview, now) {
    if (worker.done) return;
    if (worker.entry === null) {
      while (worker.next < worker.end && entries[worker.next].complete) worker.next += 1;
      if (worker.next === worker.end) {
        worker.done = true;
        hide(worker);
        return;
      }
      worker.entry = entries[worker.next++];
      if (worker.entry.atom.kind !== "text" && !worker.entry.outlines.length) {
        finishArtwork(worker.entry);
        worker.entry = null;
        return;
      }
      worker.part = 0;
      worker.characters = 0;
      worker.ink = preview.groupItems.add();
      worker.marker.zOrder(ZOrderMethod.BRINGTOFRONT);
      startPiece(worker);
      if (worker.lastTip !== null) return;
    }
    if (worker.phase === "waiting") {
      if (now < worker.readyAt) return;
      cursorAt(worker, worker.startPoint);
      worker.phase = "drawing";
      return;
    }
    if (worker.phase === "complete-piece") {
      worker.part += 1;
      if (worker.part < worker.entry.outlines.length) {
        startPiece(worker);
        return;
      }
      finishArtwork(worker.entry);
      worker.ink.remove();
      hide(worker);
      worker.entry = null;
      return;
    }
    var atom = worker.entry.atom;
    if (atom.kind === "text") {
      var full = atom.text.contents;
      worker.characters = nextCharacter(full, worker.characters);
      if (worker.characters === nextCharacter(full, 0)) {
        worker.text = runtime.createText(atom, worker.ink, preview, cache.view_box, placement.scale,
                                        placement.origin[0], placement.origin[1]);
      }
      worker.text.contents = full.substring(0, worker.characters);
      if (worker.characters >= full.length) worker.phase = "complete-piece";
    } else {
      extendStroke(worker, preview);
    }
  }

  var preview = null;
  try {
    collectEntries();
    preview = document.layers.add();
    preview.name = config.rootGroupName + "_TRACE_PREVIEW";
    document.activeLayer = preview;
    var workers = [];
    for (var i = 0; i < WORKER_COUNT; i += 1) {
      if (Math.floor(entries.length * (i + 1) / WORKER_COUNT) > Math.floor(entries.length * i / WORKER_COUNT)) {
        workers.push(setupCursor(preview, i));
      }
    }
    var clock = traceClock();
    var publishedAt = -FRAME_MS;
    var running = workers.length > 0;
    while (running) {
      if (stopFile.exists) throw new Error("TRACE_CANCELLED");
      var remaining = publishedAt + FRAME_MS - clock();
      while (remaining > 0) {
        $.sleep(Math.ceil(remaining));
        remaining = publishedAt + FRAME_MS - clock();
      }
      var frameTime = clock();
      running = false;
      var active = 0;
      for (var w = 0; w < workers.length; w += 1) {
        step(workers[w], preview, frameTime);
        if (!workers[w].done) running = true;
        if (workers[w].point !== null) active += 1;
      }
      maximumActive = Math.max(maximumActive, active);
      app.redraw();
      publishedAt = clock();
      frameCount += 1;
      for (var p = 0; p < workers.length; p += 1) {
        var moving = workers[p];
        if (moving.point === null) continue;
        if (moving.lastTip !== null && publishedAt > moving.lastShown) {
          peakSpeed = Math.max(peakSpeed, distance(moving.lastTip, moving.point) * mmPerPoint *
                               100 / (publishedAt - moving.lastShown));
        }
        moving.lastTip = moving.point;
        moving.lastShown = publishedAt;
      }
    }
    if (created + skipped !== entries.length || root.placedItems.length || root.rasterItems.length) {
      throw new Error("TRACE_NATIVE_QA_FAILED");
    }
    return ["OK", "mode=trace", "created=" + created, "skipped=" + skipped, "traced=" + traced,
            "workers=" + maximumActive, "limit_cm_s=" + speed, "peak_cm_s=" + peakSpeed.toFixed(5),
            "scale=" + trace.display.basis, "frames=" + frameCount].join("|");
  } finally {
    if (preview !== null) preview.remove();
    document.activeLayer = previousLayer;
    app.redraw();
  }
});
