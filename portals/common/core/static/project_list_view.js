/**
 * 项目列表 — 过滤 / 分页 / 表格与栅格渲染。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var escapeHtml = ctx.escapeHtml;
    var DL = ctx.DL || {};
    var getCache = ctx.getCache || function () { return []; };
    var setCache = ctx.setCache || function () {};
    var getState = ctx.getState || function () { return {}; };
    var renderCard = ctx.renderCard || function () { return ""; };

  function filteredProjects() {
    var q = getState().search.trim().toLowerCase();
    return getCache().filter(function (p) {
      if (getState().owner && String(p.owner || p.created_by || "") !== getState().owner) return false;
      if (getState().health === "archived" && p.status !== "archived") return false;
      if (getState().health && getState().health !== "archived" && String(p.health_state || "") !== getState().health) return false;
      if (!q) return true;
      return (
        String(p.id || "")
          .toLowerCase()
          .indexOf(q) >= 0 ||
        String(p.name || "")
          .toLowerCase()
          .indexOf(q) >= 0 ||
        String(p.name_en || "")
          .toLowerCase()
          .indexOf(q) >= 0 ||
        String(p.owner || p.created_by || "")
          .toLowerCase()
          .indexOf(q) >= 0 ||
        String(p.intro || "")
          .toLowerCase()
          .indexOf(q) >= 0
      );
    });
  }

  function paginatedProjects(list) {
    var total = list.length;
    var pages = Math.max(1, Math.ceil(total / getState().pageSize));
    if (getState().page > pages) getState().page = pages;
    var start = (getState().page - 1) * getState().pageSize;
    return { rows: list.slice(start, start + getState().pageSize), total: total, pages: pages };
  }

  function renderOwnerOptions() {
    var select = el("p01FilterOwner");
    if (!select) return;
    var owners = [];
    getCache().forEach(function (p) {
      var o = String(p.owner || p.created_by || "").trim();
      if (o && owners.indexOf(o) < 0) owners.push(o);
    });
    owners.sort();
    var html = "<option value=''>负责人：全部</option>";
    owners.forEach(function (o) {
      html += "<option value='" + escapeHtml(o) + "'" + (getState().owner === o ? " selected" : "") + ">" + escapeHtml(o) + "</option>";
    });
    select.innerHTML = html;
  }

  function renderFilterRail(list, totalAll) {
    var rail = el("p01RailFilter");
    var chips = el("p01FilterChips");
    var empty = el("p01RailEmpty");
    var hasFilter = getState().search || getState().owner || getState().health || getState().status === "archived";
    if (!rail) return;
    if (!hasFilter) {
      rail.classList.add("is-hidden");
      return;
    }
    rail.classList.remove("is-hidden");
    var chipHtml = "";
    if (getState().status === "archived") chipHtml += "<span class='p01-chip'>状态: 已归档<button type='button' data-clear-filter='status'>×</button></span>";
    if (getState().health) {
      var healthLabel = el("p01FilterHealth").selectedOptions[0] ? el("p01FilterHealth").selectedOptions[0].textContent.replace("健康状态：", "") : getState().health;
      chipHtml += "<span class='p01-chip'>健康状态: " + escapeHtml(healthLabel) + "<button type='button' data-clear-filter='health'>×</button></span>";
    }
    if (getState().owner) chipHtml += "<span class='p01-chip'>负责人: " + escapeHtml(getState().owner) + "<button type='button' data-clear-filter='owner'>×</button></span>";
    if (getState().search) chipHtml += "<span class='p01-chip'>搜索: " + escapeHtml(getState().search) + "<button type='button' data-clear-filter='search'>×</button></span>";
    if (chips) chips.innerHTML = chipHtml;
    if (empty) empty.style.display = list.length === 0 ? "block" : "none";
    if (el("p01TotalCount")) el("p01TotalCount").textContent = String(totalAll);
  }

  function renderTableRow(p) {
    var archived = p.status === "archived";
    var statusInfo = DL.cardStatus
      ? DL.cardStatus(archived ? "archived" : p.card_status || "running", p.card_status_label)
      : { label: p.card_status_label || p.status };
    var actions =
      "<a href='/admin/projects/" +
      encodeURIComponent(p.id) +
      "'>进入</a>";
    if (p.can_edit) {
      actions +=
        "<button type='button' data-edit-project='" +
        escapeHtml(p.id) +
        "'>编辑</button>";
      actions +=
        "<button type='button' class='danger' data-delete-project='" +
        escapeHtml(p.id) +
        "'>删除</button>";
      if (!archived) {
        actions +=
          "<button type='button' data-archive-project='" +
          escapeHtml(p.id) +
          "' data-archive='1'>归档</button>";
      } else {
        actions +=
          "<button type='button' data-archive-project='" +
          escapeHtml(p.id) +
          "' data-archive='0'>取消归档</button>";
      }
    }
    return (
      "<tr><td>" +
      (p.icon ? "<img src='" + escapeHtml(p.icon) + "' alt='' style='width:32px;height:32px;border-radius:8px'>" : "—") +
      "</td><td>" +
      escapeHtml(p.id) +
      "</td><td>" +
      escapeHtml(p.name) +
      "</td><td>" +
      escapeHtml(statusInfo.label || p.card_status_label || p.status) +
      "</td><td>" +
      escapeHtml(p.owner || p.created_by || "—") +
      "</td><td>" +
      (archived || p.env_health_pct == null ? "—" : p.env_health_pct + "%") +
      "</td><td>" +
      escapeHtml(p.prod_version || "—") +
      "</td><td>" +
      (archived ? "—" : p.pending_approval || 0) +
      "</td><td>" +
      (archived ? "—" : p.blocker_count || 0) +
      "</td><td>" +
      (p.task_count || 0) +
      "</td><td class='p01-table-actions'>" +
      actions +
      "</td></tr>"
    );
  }

  function renderPagination(meta) {
    var node = el("p01Pagination");
    if (!node) return;
    var html =
      "<div>共 " +
      meta.total +
      " 条</div><div class='p01-page-size'><span>条/页</span><select id='p01PageSizeSelect'>" +
      [12, 24, 48]
        .map(function (n) {
          return "<option value='" + n + "'" + (getState().pageSize === n ? " selected" : "") + ">" + n + "</option>";
        })
        .join("") +
      "</select></div><div class='p01-pagination-controls'>" +
      "<button type='button' class='p01-page-btn' data-page='prev'" +
      (getState().page <= 1 ? " disabled" : "") +
      ">上一页</button>";
    for (var i = 1; i <= meta.pages; i++) {
      if (meta.pages > 7 && i > 2 && i < meta.pages - 1 && Math.abs(i - getState().page) > 1) continue;
      html +=
        "<button type='button' class='p01-page-btn" +
        (i === getState().page ? " active" : "") +
        "' data-page='" +
        i +
        "'>" +
        i +
        "</button>";
    }
    html +=
      "<button type='button' class='p01-page-btn' data-page='next'" +
      (getState().page >= meta.pages ? " disabled" : "") +
      ">下一页</button></div><div class='p01-page-jump'><span>跳至</span><input type='number' id='p01PageJump' min='1' max='" +
      meta.pages +
      "' value='" +
      getState().page +
      "'><span>页</span></div>";
    node.innerHTML = html;
    var sizeSelect = el("p01PageSizeSelect");
    if (sizeSelect) {
      sizeSelect.onchange = function () {
        getState().pageSize = Number(sizeSelect.value) || 12;
        getState().page = 1;
        renderProjects();
      };
    }
    var jump = el("p01PageJump");
    if (jump) {
      jump.onchange = function () {
        var v = Number(jump.value) || 1;
        getState().page = Math.min(Math.max(1, v), meta.pages);
        renderProjects();
      };
    }
  }

  function renderProjects() {
    var filtered = filteredProjects();
    var meta = paginatedProjects(filtered);
    if (el("p01TotalCount")) el("p01TotalCount").textContent = String(getCache().length);
    renderFilterRail(filtered, getCache().length);
    var grid = el("p01CardGrid");
    var tablePanel = el("p01TablePanel");
    var tableBody = el("p01TableBody");
    if (getState().view === "table") {
      if (grid) grid.innerHTML = "";
      if (tablePanel) tablePanel.classList.remove("is-hidden");
      if (tableBody) {
        tableBody.innerHTML =
          meta.rows.length
            ? meta.rows.map(renderTableRow).join("")
            : "<tr><td colspan='11' class='p01-center'>暂无项目</td></tr>";
      }
    } else {
      if (tablePanel) tablePanel.classList.add("is-hidden");
      if (grid) {
        grid.innerHTML = meta.rows.length
          ? meta.rows.map(renderCard).join("")
          : "<div class='p01-empty-grid'>暂无项目</div>";
      }
    }
    renderPagination(meta);
  }

  function loadProjects() {
    fetch("/admin/projects/list?status=" + encodeURIComponent(getState().status || "active"), { credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok) throw new Error(String(r.status));
        return r.text();
      })
      .then(function (text) {
        var d = JSON.parse(text || "{}");
        setCache(d.projects || []);
        renderOwnerOptions();
        renderProjects();
      })
      .catch(function (e) {
        setCache([]);
        if (el("p01CardGrid")) el("p01CardGrid").innerHTML = "<div class='p01-empty-grid'>加载失败（" + escapeHtml(e.message) + "）</div>";
      });
  }

  function openCardMenu(id, anchor) {
    var menu = el("p01CardMenu");
    if (!menu) return;
    var p = getCache().find(function (x) {
      return x.id === id;
    });
    if (!p) return;
    var html = "<button type='button' data-goto-overview='" + escapeHtml(id) + "'>进入项目</button>";
    if (p.can_edit) {
      html += "<button type='button' data-edit-project='" + escapeHtml(id) + "'>编辑项目</button>";
      html += "<button type='button' data-delete-project='" + escapeHtml(id) + "' class='danger'>删除项目</button>";
      if (p.status !== "archived") {
        html += "<button type='button' data-archive-project='" + escapeHtml(id) + "' data-archive='1'>归档项目</button>";
      } else {
        html += "<button type='button' data-archive-project='" + escapeHtml(id) + "' data-archive='0'>取消归档</button>";
      }
    }
    menu.innerHTML = html;
    menu.classList.remove("is-hidden");
    var rect = anchor.getBoundingClientRect();
    menu.style.top = String(rect.bottom + 4) + "px";
    menu.style.left = String(rect.left - 100) + "px";
  }

  function resetFilters() {
    getState().search = "";
    getState().owner = "";
    getState().health = "";
    getState().status = "active";
    getState().page = 1;
    if (el("p01Search")) el("p01Search").value = "";
    if (el("p01FilterStatus")) el("p01FilterStatus").value = "active";
    if (el("p01FilterOwner")) el("p01FilterOwner").value = "";
    if (el("p01FilterHealth")) el("p01FilterHealth").value = "";
    loadProjects();
  }


    return {
      filteredProjects: filteredProjects,
      paginatedProjects: paginatedProjects,
      renderOwnerOptions: renderOwnerOptions,
      renderFilterRail: renderFilterRail,
      renderTableRow: renderTableRow,
      renderPagination: renderPagination,
      renderProjects: renderProjects,
      loadProjects: loadProjects,
      openCardMenu: openCardMenu,
      resetFilters: resetFilters
    };
  }

  global.ProjectListView = { create: create };
})(window);
