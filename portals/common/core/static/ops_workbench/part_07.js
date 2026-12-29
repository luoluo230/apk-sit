  function firstEntryNodeId() {
    const nodes = state.topology.nodes || [];
    const entry = nodes.find((n) => String(n.kind || "").toLowerCase() === "entry");
    if (entry) return entry.id;
    const gateway = nodes.find((n) => ["gateway", "edge"].includes(String(n.role || "").toLowerCase()));
    return gateway ? gateway.id : ((nodes[0] || {}).id || "");
  }

  function linkOffset(edge) {
    const siblings = (state.topology.edges || [])
      .filter((e) => String(e.from) === String(edge.from) && String(e.to) === String(edge.to))
      .sort((a, b) => String(a.id || "").localeCompare(String(b.id || "")));
    const idx = Math.max(0, siblings.findIndex((e) => String(e.id) === String(edge.id)));
    return (idx - (siblings.length - 1) / 2) * 18;
  }

  function isDesignReferenceTopology() {
    const meta = (state.topology && state.topology.meta) || {};
    if (meta.runtime_topology || meta.cluster_source) return false;
    return String(meta.design_reference || "") === "v4";
  }

  function isRuntimeTopologyProject() {
    const meta = (state.topology && state.topology.meta) || {};
    if (meta.runtime_topology || meta.cluster_source) return true;
    return (state.topology.nodes || []).some((n) => String((n && n.id) || "").endsWith("-cn-1"));
  }

  function effectiveAgents() {
    return Array.isArray(state.agents) ? state.agents : [];
  }

  function applyDesignStructuredLayout() {
    if (!isDesignReferenceTopology() || !state.topology || !state.topology.meta) return;
    if (shouldPreserveTopologyLayoutOnLoad()) return;
    state.topology.meta.layout_locked = false;
    layoutStructuredGraph();
  }

  function fitGraphToViewport() {
    if (state.zoomLocked) return;
    const nodes = (state.topology.nodes || []).filter((n) => !(n.ui || {}).list_only);
    if (!nodes.length) return;
    let minX = Infinity; let minY = Infinity; let maxX = -Infinity; let maxY = -Infinity;
    nodes.forEach((n) => {
      const ui = n.ui || {};
      minX = Math.min(minX, Number(ui.x || 0));
      minY = Math.min(minY, Number(ui.y || 0));
      maxX = Math.max(maxX, Number(ui.x || 0) + Number(ui.w || 240));
      maxY = Math.max(maxY, Number(ui.y || 0) + nodeRenderHeight(n));
    });
    const shell = $("canvasShell");
    if (!shell || !Number.isFinite(minX)) return;
    const cw = shell.clientWidth || 960;
    const ch = shell.clientHeight || 520;
    const tools = shell.querySelector(".topology-canvas-float-left");
    const mini = shell.querySelector(".topology-mini-map-card");
    const zoomBar = shell.querySelector(".topology-canvas-zoombar");
    // Cache geometry before considering either side of the zoom controls.
    const toolsRight = tools ? tools.offsetLeft + tools.offsetWidth + 12 : 0;
    const toolsBottom = tools ? tools.offsetTop + tools.offsetHeight + 12 : 0;
    const miniRight = mini ? mini.offsetLeft + mini.offsetWidth + 12 : 0;
    const miniTop = mini ? mini.offsetTop - 12 : ch;
    const zoomLeft = zoomBar ? zoomBar.offsetLeft - 12 : cw;
    const zoomBottom = zoomBar ? zoomBar.offsetTop + zoomBar.offsetHeight + 12 : 0;
    const gw = Math.max(1, maxX - minX);
    const gh = Math.max(1, maxY - minY);
    function place(gutter, zoom, preferCenter = false) {
      const x = Math.round((cw - gutter + 16 - gw * zoom) / 2 - minX * zoom);
      let top = 16 - minY * zoom;
      let bottom = ch - 16 - maxY * zoom;
      for (const n of nodes) {
        const left = x + Number(n.ui.x || 0) * zoom;
        const right = left + Number(n.ui.w || 240) * zoom;
        const nodeY = Number(n.ui.y || 0);
        if (left < toolsRight) top = Math.max(top, toolsBottom - nodeY * zoom);
        if (right > zoomLeft) top = Math.max(top, zoomBottom - nodeY * zoom);
        if (left < miniRight) bottom = Math.min(bottom, miniTop - (nodeY + nodeRenderHeight(n)) * zoom);
      }
      if (top > bottom) return null;
      const center = (ch - gh * zoom) / 2 - minY * zoom;
      const y = Math.round(Math.max(top, Math.min(bottom, center)));
      // Keep useful margins above and below the graph when the toolbar is tall.
      if (preferCenter && Math.abs(y - center) > ch * .09) return null;
      return { x, y, zoom };
    }
    // Use the space below the zoom bar when possible. Keep a full gutter if a tall
    // right-hand column would otherwise force cards underneath the controls.
    const safeGutter = Math.max(16, cw - zoomLeft + 4);
    const fullZoom = Math.min(1.1, Math.max(1, cw - 32) / gw, Math.max(1, ch - 32) / gh);
    let viewport = place(16, fullZoom, true);
    let zoom = Math.min(fullZoom, Math.max(1, cw - safeGutter - 16) / gw);
    for (let pass = 0; !viewport && pass < 24; pass++, zoom *= .92) {
      viewport = place(safeGutter, zoom);
    }
    if (!viewport) return;
    if (!state.topology.meta || typeof state.topology.meta !== "object") state.topology.meta = {};
    state.topology.meta.viewport = viewport;
    renderScene();
  }

  function scheduleFitGraphToViewport() {
    requestAnimationFrame(() => {
      requestAnimationFrame(() => fitGraphToViewport());
    });
  }

  function layoutStructuredGraph(options) {
    if (!state.topology || !Array.isArray(state.topology.nodes)) return;
    if (!state.topology.meta || typeof state.topology.meta !== "object") state.topology.meta = {};
    if (state.topology.meta.layout_locked && !(options && options.force)) return;
    state.topology.meta.layout_mode = "structured";
    const spacing = layoutSpacing();
    const nodes = state.topology.nodes || [];
    // Only compact legacy default widths while arranging an unlocked diagram.
    const automatic = !state.topology.meta.layout_spacing_customized;
    const width = n => {
      const w = Number(n.ui?.w || 240);
      return w === 220 || w === 240 ? 160 : w;
    };
    if (automatic && spacing.row_gap === 128) {
      spacing.row_gap = 240;
      state.topology.meta.layout_spacing = spacing;
    }
    const rankGap = nodes.reduce((gap, n) => Math.max(gap, width(n) + 84), spacing.rank_gap);
    const rowGap = nodes.reduce((gap, n) => Math.max(gap, nodeRenderHeight(n) + 24), spacing.row_gap);
    const out = graphOut();
    const entryId = firstEntryNodeId();
    const rank = Object.create(null);
    // 一次发现一个层级。回边和自环不能反复提升已经排好的节点。
    if (entryId) {
      rank[entryId] = 0;
      const queue = [entryId];
      for (let i = 0; i < queue.length; i++) {
        const cur = queue[i];
        for (const next of out[cur] || []) {
          if (rank[next] != null) continue;
          rank[next] = rank[cur] + 1;
          queue.push(next);
        }
      }
    }
    let maxRank = Object.keys(rank).reduce((m, k) => Math.max(m, rank[k] || 0), 0);
    nodes.forEach((n) => {
      if (rank[n.id] != null) return;
      const role = String(n.role || "").toLowerCase();
      const biz = nodes.find((x) => String(x.role || "").toLowerCase() === "business" && rank[x.id] != null);
      if (["database", "cache", "search", "mq"].includes(role) && biz) {
        rank[n.id] = (rank[biz.id] || 0) + 1;
        return;
      }
      maxRank += 1;
      rank[n.id] = maxRank;
    });
    const ranks = {};
    nodes.forEach((n) => {
      const r = rank[n.id] || 0;
      if (!ranks[r]) ranks[r] = [];
      ranks[r].push(n);
    });
    const roleOrder = ["gateway", "edge", "auth", "admin", "business", "scheduler", "pressure", "mq", "cache", "database", "search", "analytics"];
    const roleIndex = (role) => {
      const idx = roleOrder.indexOf(String(role || "").toLowerCase());
      return idx < 0 ? 99 : idx;
    };
    const startX = 96;
    const startY = 96;
    Object.keys(ranks).map(Number).sort((a, b) => a - b).forEach((r) => {
      const rows = ranks[r].sort((a, b) => {
        const rr = roleIndex(a.role) - roleIndex(b.role);
        if (rr !== 0) return rr;
        return String(a.id).localeCompare(String(b.id));
      });
      const totalH = Math.max(0, (rows.length - 1) * rowGap);
      const y0 = startY + Math.max(0, (360 - totalH) / 2);
      rows.forEach((n, i) => {
        if (!n.ui || typeof n.ui !== "object") n.ui = {};
        n.ui.w = width(n);
        n.ui.h = nodeRenderHeight(n);
        n.ui.x = startX + r * rankGap;
        n.ui.y = y0 + i * rowGap;
        n.ui.rank = r;
        n.ui.order = i;
      });
    });
  }

  function structuredAnchor(node, side) {
    if (!node || !node.ui) return { x: 0, y: 0 };
    const w = Number(node.ui.w || 240);
    const h = nodeRenderHeight(node);
    const x0 = Number(node.ui.x || 0);
    const y0 = Number(node.ui.y || 0);
    const x = side === "out" ? x0 + w + 4 : x0 - 4;
    const y = y0 + h / 2;
    return { x, y };
  }

  // A pair of converging arrows should not share a final stroke and hide one another.
  function verticalEntry(edge, target, ax, ay, bx) {
    if (bx - ax < 90) return null;
    const incoming = state.topology.edges.filter(other => other.to === edge.to);
    if (incoming.length !== 2) return null;
    const other = getNode(incoming.find(item => item !== edge)?.from);
    if (!other?.ui || other.id === edge.from) return null;
    const top = Number(target.ui.y);
    const bottom = top + nodeRenderHeight(target);
    const otherY = structuredAnchor(other, "out").y;
    const fromAbove = ay < top && otherY > bottom;
    if (!fromAbove && !(ay > bottom && otherY < top)) return null;
    const x = Math.round(bx + 4 + Number(target.ui.w || 240) * (fromAbove ? .3 : .2));
    const y = Math.round(fromAbove ? top - 4 : bottom + 4);
    const lane = fromAbove ? Math.min(ay, top - 36) : Math.max(ay, bottom + 36);
    const turn = Math.round((ax + bx) / 2);
    const path = lane === ay ? [{x, y:ay}, {x, y}]
      : [{x:turn, y:ay}, {x:turn, y:lane}, {x, y:lane}, {x, y}];
    const points = [{x:ax, y:ay}, ...path];
    for (const n of state.topology.nodes) {
      if (!n.ui || n.ui.list_only || n.id === edge.from || n.id === edge.to) continue;
      const left = Number(n.ui.x) - 12, right = left + Number(n.ui.w || 240) + 24;
      const upper = Number(n.ui.y) - 12, lower = upper + nodeRenderHeight(n) + 24;
      for (let i = 1; i < points.length; i++) {
        const a = points[i-1], b = points[i];
        if (left < Math.max(a.x, b.x) && right > Math.min(a.x, b.x)
            && upper < Math.max(a.y, b.y) && lower > Math.min(a.y, b.y)) return null;
      }
    }
    return path;
  }

  function roundedRoute(points) {
    let d = "M " + points[0].x + " " + points[0].y;
    for (let i = 1; i < points.length - 1; i++) {
      const a = points[i - 1], b = points[i], c = points[i + 1];
      const radius = Math.min(8, Math.hypot(b.x-a.x, b.y-a.y)/2, Math.hypot(c.x-b.x, c.y-b.y)/2);
      const near = p => (b.x + Math.sign(p.x-b.x)*radius) + " " + (b.y + Math.sign(p.y-b.y)*radius);
      d += " L " + near(a) + " Q " + b.x + " " + b.y + " " + near(c);
    }
    const end = points[points.length - 1];
    return d + " L " + end.x + " " + end.y;
  }

  function edgePath(edge) {
    const aNode = getNode(edge.from);
    const bNode = getNode(edge.to);
    if (!aNode || !bNode) return "";
    const a = structuredMode() ? structuredAnchor(aNode, "out") : portAnchor(aNode, "out", edge.from_port);
    const b = structuredMode() ? structuredAnchor(bNode, "in") : portAnchor(bNode, "in", edge.to_port);
    const offset = linkOffset(edge);
    const minGap = 96;
    const ax = Math.round(a.x);
    const ay = Math.round(a.y + offset);
    const bx = Math.round(b.x);
    const by = Math.round(b.y + offset);
    const midX = Math.round((ax + bx) / 2);
    const turnX = bx > ax ? Math.max(ax + minGap, midX) : ax + minGap;
    if (structuredMode()) {
      const entry = verticalEntry(edge, bNode, ax, ay, bx);
      const route = [{x:ax, y:ay}];
      if (entry) {
        route.push(...entry);
      } else {
        if (Math.abs(by - ay) > 2) {
          const vx = bx > ax ? midX : turnX;
          route.push({x:vx, y:ay}, {x:vx, y:by});
        }
        route.push({x:bx, y:by});
      }
      edge.ui = Object.assign({}, edge.ui, {route});
      return roundedRoute(route);
    }
    return "M " + ax + " " + ay
      + " H " + turnX
      + " V " + by
      + " H " + bx;
  }

  function edgeMid(edge) {
    const aNode = getNode(edge.from);
    const bNode = getNode(edge.to);
    if (!aNode || !bNode) return null;
    const a = structuredMode() ? structuredAnchor(aNode, "out") : portAnchor(aNode, "out", edge.from_port);
    const b = structuredMode() ? structuredAnchor(bNode, "in") : portAnchor(bNode, "in", edge.to_port);
    const offset = linkOffset(edge);
    const ax = Math.round(a.x);
    const ay = Math.round(a.y + offset);
    const bx = Math.round(b.x);
    const by = Math.round(b.y + offset);
    const minGap = 96;
    const midX = Math.round((ax + bx) / 2);
    const turnX = bx > ax ? Math.max(ax + minGap, midX) : ax + minGap;
    if (structuredMode()) {
      const entryX = bx - 24;
      if (Math.abs(by - ay) <= 2) return { x: Math.round((ax + bx) / 2), y: ay, horizontal: true };
      return { x: Math.round((entryX + bx) / 2), y: by, horizontal: true };
    }
    const vertical = Math.abs(by - ay) > Math.abs(bx - ax);
    return { x: turnX, y: Math.round((ay + by) / 2), horizontal: !vertical };
  }

  function edgeDecorSlots(edge) {
    const gap = 14;
    const deleteR = 9;
    const labelH = 18;
    const route = (((edge || {}).ui || {}).route || []);
    if (structuredMode() && route.length >= 2) {
      const first = route[0];
      const last = route[route.length - 1];
      const bend = route[route.length - 2];
      if (route.length >= 3 && bend.x === last.x) {
        const x = Math.round((first.x + last.x) / 2);
        const above = bend.y < last.y;
        return {
          delete: {x: Math.round((first.x + last.x - 44) / 2), y:bend.y + (above ? 1 : -1) * (gap + deleteR)},
          label: {x, y:bend.y - labelH - 4, h:labelH},
        };
      }
      if (last.x > first.x && Math.abs(last.y - first.y) >= 50) {
        const x = Math.round((first.x + last.x) / 2);
        const y = Math.round((first.y + last.y) / 2);
        return {
          delete: { x, y: y - gap - deleteR - 4 },
          label: { x, y: y - Math.round(labelH / 2), h: labelH },
        };
      }
      let best = null;
      let bestLen = 0;
      for (let i = 0; i < route.length - 1; i += 1) {
        const a = route[i];
        const b = route[i + 1];
        if (!a || !b || Math.abs(Number(a.y) - Number(b.y)) > 2) continue;
        const len = Math.abs(Number(b.x) - Number(a.x));
        if (len > bestLen) {
          bestLen = len;
          best = { x: Math.round((Number(a.x) + Number(b.x)) / 2), y: Math.round(Number(a.y)), horizontal: true };
        }
      }
      if (best && bestLen >= 48) {
        return {
          delete: { x: best.x, y: best.y - gap - deleteR },
          label: { x: best.x, y: best.y + gap, h: labelH },
        };
      }
    }
    const m = edgeMid(edge);
    if (!m) return null;
    if (m.horizontal !== false) {
      return {
        delete: { x: m.x, y: m.y - gap - deleteR },
        label: { x: m.x, y: m.y + gap, h: labelH },
      };
    }
    return {
      delete: { x: m.x - gap - deleteR, y: m.y },
      label: { x: m.x + gap, y: m.y, h: labelH },
    };
  }

  function normalizeTopology() {
    const rawById = {};
    (state.nodesRaw || []).forEach((n) => {
      const id = String((n && n.id) || "");
      if (id) rawById[id] = n || {};
    });
    const ids = [];
    const seen = new Set();
    (state.topology.nodes || []).forEach((n) => {
      const id = String((n && n.id) || "");
      if (id && !seen.has(id)) {
        ids.push(id);
        seen.add(id);
      }
    });
    if (!ids.length) {
      (state.nodesRaw || []).forEach((n) => {
        const id = String((n && n.id) || "");
        if (id && !seen.has(id)) {
          ids.push(id);
          seen.add(id);
        }
      });
    }
    const old = {};
    (state.topology.nodes || []).forEach((n) => { if (n && n.id) old[String(n.id)] = n; });
    state.topology.nodes = ids.map((id, i) => {
      const raw = rawById[id] || {};
      const prev = old[id] || {};
      const role = String(prev.role || raw.role || "business");
      const kind = inferKind(role, prev.kind || raw.kind);
      const ui = prev.ui || {};
      const coords = nodeCoords(prev);
      return {
        id,
        name: String(prev.name || raw.name || id),
        role,
        kind,
        desc: String(prev.desc ?? raw.description ?? raw.desc ?? ""),
        bizStatus: String(prev.bizStatus || "normal"),
        owner: String(prev.owner || raw.owner || ""),
        group: String(prev.group ?? raw.group ?? ""),
        tags: Array.isArray(prev.tags) ? prev.tags : [],
        notes: String(prev.notes ?? ui.notes ?? ""),
        ui: {
          x: Number.isFinite(coords.x) ? coords.x : (90 + (i % 5) * 280),
          y: Number.isFinite(coords.y) ? coords.y : (100 + Math.floor(i / 5) * 170),
          w: Number(ui.w || 240),
          h: Number(ui.h || 96),
          color: String(ui.color || "#0f172a"),
          ports: normalizePorts(kind, ui.ports),
          list_only: (id === "db-01" && String(((state.topology && state.topology.meta) || {}).design_reference || "") === "v4")
            ? false
            : !!(ui.list_only || raw.list_only || (raw.ui && raw.ui.list_only)),
          locked: !!ui.locked,
          disabled: !!ui.disabled,
          remote: (ui.remote && typeof ui.remote === "object") ? ui.remote : {},
          network: (ui.network && typeof ui.network === "object") ? ui.network : {},
        },
      };
    });

    const valid = new Set(ids);
    state.topology.edges = (state.topology.edges || [])
      .filter((e) => e && valid.has(e.from) && valid.has(e.to) && e.from !== e.to)
      .map((e) => ({
        id: String(e.id || ("edge-" + Math.random().toString(16).slice(2, 10))),
        from: String(e.from),
        to: String(e.to),
        from_port: String(e.from_port || "out-1"),
        to_port: String(e.to_port || "in-1"),
        type: String(e.type || "depends_on"),
        note: String(e.note || ""),
        ui: (e.ui && typeof e.ui === "object") ? e.ui : {},
      }));
  }

  function zoomAroundCenter(zoom) {
    const shell = $("canvasShell");
    if (!shell || state.zoomLocked || !Number.isFinite(zoom) || zoom <= 0) return;
    const v = view();
    const cx = shell.clientWidth / 2;
    const cy = shell.clientHeight / 2;
    const scale = zoom / v.zoom;
    state.topology.meta.viewport = {x: cx - (cx - v.x) * scale, y: cy - (cy - v.y) * scale, zoom};
    renderScene();
  }

  function syncCanvasView(v) {
    const percent = String(Math.round(v.zoom * 100));
    const label = $("zoomLabel");
    if (label && label.textContent !== percent + "%") label.textContent = percent + "%";
    const picker = $("canvasZoomSelect");
    if (picker && picker.dataset.zoom !== String(v.zoom)) {
      picker.dataset.zoom = String(v.zoom);
      const custom = picker.querySelector('[value="current"]');
      custom.textContent = percent + "%";
      const preset = Number(percent) / 100 === v.zoom && picker.querySelector('[value="' + percent + '"]');
      picker.value = preset ? percent : "current";
    }
    const shell = $("canvasShell");
    if (!shell) return;
    shell.classList.toggle("grid-hidden", !state.showGrid);
    const step = CANVAS_GRID * v.zoom;
    const origin = value => ((value % step + step) % step - step) + "px";
    shell.style.setProperty("--step", step + "px");
    shell.style.setProperty("--grid-x", origin(v.x));
    shell.style.setProperty("--grid-y", origin(v.y));
  }

  function renderScene() {
    const v = view();
    $("scene").style.transform = "translate(" + v.x + "px," + v.y + "px) scale(" + v.zoom + ")";
    syncCanvasView(v);
    renderMiniMap();
  }

