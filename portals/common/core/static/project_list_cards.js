/**
 * 项目列表 — 卡片填充 / 发布摘要 HTML。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var escapeHtml = ctx.escapeHtml;
    var DL = ctx.DL || {};
    var isFavorite = ctx.isFavorite || function () { return false; };
    var formatTime = ctx.formatTime || function (v) { return String(v || ""); };
    var releaseTagClass = ctx.releaseTagClass || function () { return ""; };
    var healthMetricClass = ctx.healthMetricClass || function () { return "muted"; };

    function projectCardLinks(id) {
      var enc = encodeURIComponent(id);
      var base = "/admin/projects/" + enc;
      return {
        health: base + "/overview?tab=environments",
        version: base + "/versions",
        pending: "/admin/approval?project_id=" + enc,
        blockers: base + "/overview?tab=channels",
        releaseHub: base + "/versions",
      };
    }

    function casualServicesLink(p, archived) {
      if (archived || p.server_mode !== "casual_baas") return "";
      var sid = p.baas_service_id || "";
      var base = "/admin/projects/" + encodeURIComponent(p.id) + "/casual-services";
      return sid ? base + "/" + encodeURIComponent(sid) : base;
    }

    function releaseLink(p, archived) {
      if (archived) return "";
      return projectCardLinks(p.id).releaseHub;
    }

    function setMetricHref(node, key, href, archived) {
      var metric = node.querySelector('[data-metric="' + key + '"]');
      if (!metric) return;
      if (!archived && href) {
        metric.setAttribute("href", href);
        metric.classList.remove("is-disabled");
      } else {
        metric.removeAttribute("href");
        metric.classList.add("is-disabled");
      }
    }

    function fillProjectCard(node, p) {
      var archived = p.status === "archived" || p.card_status === "archived";
      var statusKey = archived ? "archived" : p.card_status || "running";
      var statusInfo = DL.cardStatus
        ? DL.cardStatus(statusKey, p.card_status_label)
        : { label: p.card_status_label || (archived ? "已归档" : "运行中"), tone: statusKey };

      node.setAttribute("data-project-id", p.id);
      node.classList.toggle("is-archived", archived);

      var iconImg = node.querySelector(".pm-project-card__icon img");
      if (iconImg) {
        iconImg.src = p.icon || "/static/project_ui/svg/nav_project_overview.svg";
        iconImg.alt = "";
      }
      var title = node.querySelector(".pm-project-card__title-row h3") || node.querySelector(".pm-project-card__title h3");
      if (title) title.textContent = p.name || p.id || "—";

      var statusEl = node.querySelector(".pm-project-card__status");
      if (statusEl) {
        statusEl.className = "pm-project-card__status " + (statusInfo.tone || statusKey);
        var statusLabel = node.querySelector(".pm-project-card__status-label");
        if (statusLabel) statusLabel.textContent = statusInfo.label || "运行中";
      }

      var starBtn = node.querySelector(".pm-project-card__star");
      if (starBtn) starBtn.classList.toggle("is-favorite", isFavorite(p.id));

      node.querySelectorAll("[data-card-menu]").forEach(function (btn) {
        btn.setAttribute("data-card-menu", p.id);
      });

      var ownerName = node.querySelector(".pm-project-card__owner-name");
      if (ownerName) ownerName.textContent = p.owner || p.created_by || "—";
      var updated = node.querySelector(".pm-project-card__updated");
      if (updated) updated.textContent = "最后更新: " + formatTime(p.updated_at || p.created_at);

      var healthTone = healthMetricClass(p.env_health_pct, archived);
      var healthText = archived || p.env_health_pct == null ? "—" : p.env_health_pct + "%";
      var healthSub = DL.healthSublabel ? DL.healthSublabel(p.env_health_pct, archived) : "";
      setMetric(node, "health", healthText, healthTone, healthSub);

      var prodText = archived || !p.prod_version ? "—" : String(p.prod_version);
      setMetric(node, "version", prodText, archived ? "muted" : "", "");

      var pendingNum = archived ? "—" : String(p.pending_approval || 0);
      setMetric(node, "pending", pendingNum, archived ? "muted" : Number(pendingNum) > 0 ? "warn" : "", "");

      var blockerNum = archived ? "—" : String(p.blocker_count || 0);
      setMetric(node, "blockers", blockerNum, archived ? "muted" : Number(blockerNum) > 0 ? "bad" : "", "");

      var links = projectCardLinks(p.id);
      setMetricHref(node, "health", links.health, archived);
      setMetricHref(node, "version", links.version, archived);
      setMetricHref(node, "pending", links.pending, archived);
      setMetricHref(node, "blockers", links.blockers, archived);

      var releaseHost = node.querySelector(".pm-project-card__release");
      if (releaseHost) {
        releaseHost.innerHTML = buildReleaseHtml(p, archived);
        var releaseHref = releaseLink(p, archived);
        if (releaseHref) {
          releaseHost.setAttribute("href", releaseHref);
          releaseHost.classList.remove("is-disabled");
        } else {
          releaseHost.removeAttribute("href");
          releaseHost.classList.add("is-disabled");
        }
      }

      var casualHost = node.querySelector(".pm-project-card__casual");
      if (casualHost) {
        var casualHref = casualServicesLink(p, archived);
        if (casualHref) {
          casualHost.setAttribute("href", casualHref);
          casualHost.classList.remove("is-hidden");
        } else {
          casualHost.removeAttribute("href");
          casualHost.classList.add("is-hidden");
        }
      }

      var overview = node.querySelector(".pm-project-card__overview");
      if (overview) overview.href = "/admin/projects/" + encodeURIComponent(p.id);
    }

    function setMetric(node, key, value, tone, sub) {
      var metric = node.querySelector('[data-metric="' + key + '"]');
      if (!metric) return;
      var strong = metric.querySelector("strong");
      if (strong) {
        strong.textContent = value;
        strong.className = tone || "";
      }
      var em = metric.querySelector("em");
      if (em) em.textContent = sub || "";
    }

    function buildReleaseHtml(p, archived) {
      if (archived) {
        return "<span>最新发布</span><span class='p01-hint'>—</span>";
      }
      var rel = p.latest_release || null;
      if (!rel || !rel.version_name) {
        return "<span>版本与管线</span><span class='p01-hint'>进入版本与管线</span>";
      }
      var relInfo = DL.releaseStatus
        ? DL.releaseStatus(rel.status, rel.status_label)
        : { label: rel.status_label || "--", tone: "muted" };
      var when = DL.formatReleaseDateTime
        ? DL.formatReleaseDateTime(rel.updated_at)
        : String(rel.updated_at || "").slice(0, 16);
      return (
        "<span>版本与管线</span><b>" +
        escapeHtml(rel.version_name) +
        "</b><time>" +
        escapeHtml(when) +
        "</time><span class='pm-project-card__release-tag " +
        releaseTagClass(relInfo.tone) +
        "'>" +
        escapeHtml(relInfo.label) +
        "</span>"
      );
    }

    function renderCard(p) {
      var tpl = el("pmProjectCardTemplate");
      if (!tpl || !tpl.content) return "";
      var node = tpl.content.querySelector(".pm-project-card").cloneNode(true);
      fillProjectCard(node, p);
      var wrap = document.createElement("div");
      wrap.appendChild(node);
      return wrap.innerHTML;
    }


    return {
      projectCardLinks: projectCardLinks,
      casualServicesLink: casualServicesLink,
      releaseLink: releaseLink,
      fillProjectCard: fillProjectCard,
      renderCard: renderCard,
      buildReleaseHtml: buildReleaseHtml
    };
  }

  global.ProjectListCards = { create: create };
})(window);
