  function bindNodeDragging(shell) {
    let drag = null;
    shell.addEventListener("pointerdown", (ev) => {
      if (drag || !isEditMode() || state.spaceDown || ev.button !== 0 || !ev.isPrimary) return;
      if (ev.target.closest("button, input, a, .port-dot")) return;
      const card = ev.target.closest("[data-graph-node]");
      if (!card) return;
      const node = getNode(card.dataset.graphNode);
      if (!node) return;
      state.draggingNode = true;
      drag = { id: ev.pointerId, card, node, clientX: ev.clientX, clientY: ev.clientY,
        x: node.ui.x, y: node.ui.y, zoom: view().zoom || 1, moved: false };
      card.setPointerCapture(ev.pointerId);
    });
    shell.addEventListener("pointermove", (ev) => {
      if (!drag || drag.id !== ev.pointerId || !isEditMode()) return;
      const dx = ev.clientX - drag.clientX;
      const dy = ev.clientY - drag.clientY;
      if (!drag.moved && Math.hypot(dx, dy) < 4) return;
      drag.moved = true;
      const {node, card, zoom} = drag;
      node.ui.x = Math.round(drag.x + dx / zoom);
      node.ui.y = Math.round(drag.y + dy / zoom);
      card.style.left = node.ui.x + "px";
      card.style.top = node.ui.y + "px";
      drawEdgePaths();
      drawEdgeLabels();
      renderMiniMap();
    });
    function finish(ev) {
      if (!drag || drag.id !== ev.pointerId) return;
      const {node, x, y, moved} = drag;
      drag = null;
      state.draggingNode = false;
      if (!moved) return;
      if (ev.type !== "pointerup" || !isEditMode()) {
        Object.assign(node.ui, {x, y});
      } else {
        node.x = node.ui.x;
        node.y = node.ui.y;
        state.topology.meta.layout_locked = true;
        pushHistory();
      }
      redrawGraph();
      renderMiniMap();
    }
    for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
      shell.addEventListener(event, finish);
    }
  }
