from services.ui_assets import PLATFORM_ASSET_VERSION as DELIVERY_ASSET_VER


def delivery_js_bundle(*extra: str) -> str:
    parts = [
        f'<script src="/static/delivery_common.js?v={DELIVERY_ASSET_VER}"></script>',
        f'<script src="/static/delivery_scope.js?v={DELIVERY_ASSET_VER}"></script>',
    ]
    for name in extra:
        parts.append(f'<script src="/static/{name}?v={DELIVERY_ASSET_VER}-scope2"></script>')
    parts.append(f'<script src="/static/project_delivery_env.js?v={DELIVERY_ASSET_VER}"></script>')
    parts.append(f'<script src="/static/project_delivery.js?v={DELIVERY_ASSET_VER}-scope2"></script>')
    return "".join(parts)


def delivery_page_assets(template_name: str) -> tuple[str, str]:
    js = delivery_js_bundle("project_overview.js")
    if template_name == "project_overview.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-filter-bar.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_ui/pm-kpi.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_ui/pm-right-rail.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_overview.css?v={DELIVERY_ASSET_VER}">'
        )
    elif template_name == "project_activities.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-filter-bar.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_overview.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/delivery_common.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/project_activities.js?v={DELIVERY_ASSET_VER}"></script>'
        )
    elif template_name == "project_environment_runtime.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-shell.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_ui/pm-filter-bar.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_ui/pm-kpi.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_ui/pm-table.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_ui/pm-right-rail.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_environment_runtime.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/project_environment_feed.js?v={DELIVERY_ASSET_VER}-feed1"></script>'
            f'<script src="/static/project_environment_runtime.js?v={DELIVERY_ASSET_VER}-feed1"></script>'
        )
    elif template_name == "project_test_devices.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_test_devices.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/delivery_common.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/project_test_devices.js?v={DELIVERY_ASSET_VER}-list1"></script>'
        )
    elif template_name == "project_docs_embed.html":
        css = f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
        js = delivery_js_bundle()
    elif template_name == "release_order_form.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-stepper.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/release_order_form.css?v={DELIVERY_ASSET_VER}">'
        )
        js = delivery_js_bundle("delivery_order_form.js")
    elif template_name in ("project_channel_build_journey.html", "project_channel_release_journey.html"):
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-stepper.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_channel_journey.css?v={DELIVERY_ASSET_VER}">'
        )
        js_name = (
            "project_channel_build_journey.js"
            if template_name == "project_channel_build_journey.html"
            else "project_channel_release_journey.js"
        )
        journey_version = DELIVERY_ASSET_VER + ("-steps3" if js_name == "project_channel_build_journey.js" else "-scope3")
        js = (
            f'<script src="/static/journey_common.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/{js_name}?v={journey_version}"></script>'
        )
    elif template_name == "project_release_console.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-shell.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_release_hub.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_release_console.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/delivery_common.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/delivery_scope.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/project_release_batch_actions.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/project_release_console.js?v={DELIVERY_ASSET_VER}"></script>'
        )
    elif template_name == "project_release_hub.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_ui/pm-shell.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_release_hub.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/project_release_hub.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/release_alignment_banner.js?v=20261110-p6"></script>'
        )
        css += (
            '<style>.p6-align-banner{margin:0 0 12px;padding:10px 12px;border:1px solid #d0d7de;border-radius:8px;font-size:13px;}'
            '.p6-align-banner--warn{border-color:#d4a72c;background:#fff8c5}'
            '.p6-align-banner--ok{border-color:#4ac26b;background:#dafbe1}'
            '.p6-align-banner--info{background:#f6f8fa}</style>'
        )
    elif template_name == "project_environment_detail.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/project_environment_detail.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/release_focus.css?v={DELIVERY_ASSET_VER}">'
        )
        js = delivery_js_bundle("topology_binding_drawer.js")
    elif template_name == "release_order_detail.html":
        css = (
            f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/release_order_detail.css?v={DELIVERY_ASSET_VER}">'
            f'<link rel="stylesheet" href="/static/release_order_form.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            f'<script src="/static/delivery_common.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/delivery_scope.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/journey_common.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/delivery_client_health.js?v={DELIVERY_ASSET_VER}"></script>'
            f'<script src="/static/delivery_order_actions.js?v={{DELIVERY_ASSET_VER}}"></script>'
            f'<script src="/static/delivery_order_detail.js?v={DELIVERY_ASSET_VER}"></script>'
        )
    elif template_name == "casual_services_console.html":
        json_css, json_js = (
            f'<link rel="stylesheet" href="/static/baas_json_field.css?v={DELIVERY_ASSET_VER}">',
            f'<script src="/static/baas_json_field.js?v={DELIVERY_ASSET_VER}"></script>',
        )
        css = json_css + f'<link rel="stylesheet" href="/static/casual_services_console.css?v={DELIVERY_ASSET_VER}">'
        js = (
            json_js
            + f'<script src="/static/casual_services_config_forms.js?v={DELIVERY_ASSET_VER}"></script>'
            + f'<script src="/static/casual_services_console.js?v={DELIVERY_ASSET_VER}"></script>'
        )
    elif template_name == "baas_gm_console.html":
        json_css, json_js = (
            f'<link rel="stylesheet" href="/static/baas_json_field.css?v={DELIVERY_ASSET_VER}">',
            f'<script src="/static/baas_json_field.js?v={DELIVERY_ASSET_VER}"></script>',
        )
        css = (
            json_css
            + f'<link rel="stylesheet" href="/static/casual_services_console.css?v={DELIVERY_ASSET_VER}">'
            + f'<link rel="stylesheet" href="/static/baas_gm_console.css?v={DELIVERY_ASSET_VER}">'
        )
        js = (
            json_js
            + f'<script src="/static/baas_gm_ops_charts.js?v={DELIVERY_ASSET_VER}"></script>'
            + f'<script src="/static/baas_gm_ops_infra.js?v={DELIVERY_ASSET_VER}-life1"></script>'
            + f'<script src="/static/baas_gm_ops_analytics.js?v={DELIVERY_ASSET_VER}"></script>'
            + f'<script src="/static/baas_gm_runtime.js?v={DELIVERY_ASSET_VER}"></script>'
            + f'<script src="/static/baas_gm_afk_retention.js?v={DELIVERY_ASSET_VER}"></script>'
            + f'<script src="/static/baas_gm_catalog.js?v={DELIVERY_ASSET_VER}-catalog1"></script>'
            + f'<script src="/static/baas_gm_console.js?v={DELIVERY_ASSET_VER}-roles3"></script>'
        )
    else:
        css = f'<link rel="stylesheet" href="/static/project_delivery.css?v={DELIVERY_ASSET_VER}">'
        if template_name in ("release_orders.html", "project_download_center.html"):
            css += '<link rel="stylesheet" href="/static/project_release_hub.css?v=20261029-steps">'
        js = delivery_js_bundle()
    return css, js
