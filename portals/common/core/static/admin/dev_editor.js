function devEditorControls(state, onMove) {
    const up = document.getElementById("moveEarlier");
    const down = document.getElementById("moveLater");
    const toggle = document.getElementById("toggleModuleBtn");
    const selected = () => state.modules.findIndex(item => item.id === state.selectedId);
    function move(delta) {
        const index = selected();
        const next = index + delta;
        if (index < 0 || next < 0 || next >= state.modules.length) return;
        const [item] = state.modules.splice(index, 1);
        state.modules.splice(next, 0, item);
        onMove();
    }
    up.onclick = () => move(-1);
    down.onclick = () => move(1);
    function refresh() {
        const index = selected();
        const item = state.modules[index];
        up.disabled = index <= 0;
        down.disabled = index < 0 || index === state.modules.length - 1;
        toggle.textContent = item?.enabled ? "隐藏模块" : "启用模块";
        document.getElementById("deleteModuleBtn").disabled = state.modules.length < 2;
        document.getElementById("bringForwardBtn").disabled = item?.layout.z >= 20;
        document.getElementById("sendBackwardBtn").disabled = item?.layout.z <= 0;
    }
    return {refresh, flow: () => document.getElementById("layoutMode").value === "flow"};
}
