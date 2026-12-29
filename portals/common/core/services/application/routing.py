"""Portal-specific blueprints and public entry points."""
import logging

from flask import redirect, session
from services.portal import current_portal_mode

logger = logging.getLogger(__name__)


def register_routes(app, csrf):
    """Register only required modules for each deployment target."""
    mode = current_portal_mode()

    from services.authz import admin_required, is_admin, login_required

    app.login_required = login_required
    app.admin_required = admin_required
    app.is_admin = is_admin

    if mode == "player":
        from routes.player_community import bp as player_community_bp
        from routes.products_public import bp as products_public_bp

        app.register_blueprint(products_public_bp)
        app.register_blueprint(player_community_bp)

    if mode == "forum":
        from routes.player_community import bp as player_community_bp

        app.register_blueprint(player_community_bp)

    if mode in ("all", "admin"):
        from routes.admin_products import bp as admin_products_bp
        from routes.admin_routes import bp as admin_routes_bp
        from routes.api import bp as api_bp
        from routes.auth import bp as auth_bp
        from routes.build_routes import bp as build_routes_bp
        from routes.dashboard_routes import bp as dashboard_routes_bp
        from routes.docs_routes import bp as docs_bp
        from routes.download import bp as download_bp
        from routes.home import bp as home_bp
        from routes.jenkins_manage_routes import bp as jenkins_manage_bp
        from routes.versions_routes import bp as versions_routes_bp
        from routes.workspace_routes import bp as workspace_bp
        from routes.commercial_release_routes import bp as commercial_release_bp
        from routes.gm_ops_release import bp as gm_ops_release_bp
        from routes.internal_jenkins import bp as internal_jenkins_bp
        from routes.internal_build_nodes import bp as internal_build_nodes_bp
        from routes.internal_metrics import bp as internal_metrics_bp
        from routes.project_delivery import bp as project_delivery_bp
        from routes.release import bp as release_scopes_bp
        from server_frameworks.registry import register_server_frameworks
        if mode == "all":
            from routes.player_community import bp as player_community_bp
            from routes.products_public import bp as products_public_bp

            app.register_blueprint(products_public_bp)
            app.register_blueprint(player_community_bp)
        elif mode == "admin":
            from routes.player_community import bp as player_community_bp

            app.register_blueprint(player_community_bp)
        app.register_blueprint(auth_bp)
        app.register_blueprint(home_bp)
        app.register_blueprint(download_bp)
        app.register_blueprint(api_bp)
        app.register_blueprint(workspace_bp)
        app.register_blueprint(docs_bp)
        app.register_blueprint(admin_routes_bp)
        app.register_blueprint(admin_products_bp)
        app.register_blueprint(build_routes_bp)
        app.register_blueprint(dashboard_routes_bp)
        app.register_blueprint(versions_routes_bp)
        app.register_blueprint(jenkins_manage_bp)
        app.register_blueprint(commercial_release_bp)
        app.register_blueprint(gm_ops_release_bp)
        app.register_blueprint(internal_jenkins_bp)
        app.register_blueprint(internal_build_nodes_bp)
        app.register_blueprint(internal_metrics_bp)
        app.register_blueprint(project_delivery_bp)
        register_server_frameworks(app, csrf=csrf)
        app.register_blueprint(release_scopes_bp)
        if csrf is not None:
            # Internal routes authenticate via HMAC + IP allowlist (services/security/webhook_auth.py).
            csrf.exempt(internal_jenkins_bp)
            csrf.exempt(internal_build_nodes_bp)
            try:
                from routes.approval_webhooks import approval_webhook_view

                if approval_webhook_view is not None:
                    csrf.exempt(approval_webhook_view)
            except Exception:
                logger.warning("approval webhook CSRF exempt not applied", exc_info=True)

    from services.ops.shell_nav import register_shell_nav

    register_shell_nav(app)

    from routes.telemetry import bp as _telemetry_bp

    app.register_blueprint(_telemetry_bp)
    if csrf is not None:
        csrf.exempt(_telemetry_bp)


    if current_portal_mode() in ("admin", "forum"):

        @app.route("/")
        def portal_index():
            if current_portal_mode() == "forum":
                return redirect("/forum")
            if session.get("user"):
                return redirect("/admin")
            return redirect("/login")
