# -*- coding: utf-8 -*-
"""Reusable OpenAPI component schemas and per-route inference rules."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

REF = "#/components/schemas/"

COMPONENT_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "NodeDeploymentHistory": {
        "type": "object", "required": ["ok", "entries"],
        "properties": {
            "ok": {"type": "boolean"},
            "entries": {
                "type": "array", "maxItems": 20,
                "items": {"type": "object", "additionalProperties": False,
                          "required": ["created_at", "status", "version", "release_id"],
                          "properties": {name: {"type": "string"} for name in
                                         ("created_at", "status", "version", "release_id")}},
            },
        },
    },
    "ApiError": {
        "type": "object",
        "required": ["ok", "error"],
        "properties": {
            "ok": {"type": "boolean", "enum": [False]},
            "error": {"type": "string"},
        },
    },
    "ApiOkEmpty": {
        "type": "object",
        "required": ["ok"],
        "properties": {"ok": {"type": "boolean", "enum": [True]}},
    },
    "JsonObject": {
        "type": "object",
        "additionalProperties": True,
    },
    "JsonArray": {
        "type": "array",
        "items": {"$ref": f"{REF}JsonObject"},
    },
    "ApiOkDataObject": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}JsonObject"},
        },
    },
    "ApiOkDataArray": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}JsonArray"},
        },
    },
    "MutationRequest": {
        "type": "object",
        "additionalProperties": True,
        "description": "JSON request body for create/update/action endpoints.",
    },
    "HtmlPageResponse": {
        "type": "string",
        "description": "Rendered HTML page.",
    },
    "BinaryResponse": {
        "type": "string",
        "format": "binary",
    },
    "UserFavorites": {
        "type": "object",
        "properties": {
            "page_favorites": {
                "type": "object",
                "additionalProperties": {"type": "boolean"},
            },
            "project_favorites": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
    },
    "ReleaseOrder": {
        "type": "object",
        "properties": {
            "release_order_id": {"type": "string"},
            "project_id": {"type": "string"},
            "env_key": {"type": "string"},
            "channel_id": {"type": "string"},
            "platform": {"type": "string"},
            "version_id": {"type": "string"},
            "version_name": {"type": "string"},
            "version_code": {"type": "string"},
            "status": {"type": "string"},
            "payload": {"$ref": f"{REF}JsonObject"},
            "bundle_id": {"type": "string"},
        },
    },
    "ReleaseOrderList": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"type": "array", "items": {"$ref": f"{REF}ReleaseOrder"}},
        },
    },
    "ReleaseOrderResponse": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}ReleaseOrder"},
        },
    },
    "ReleaseJourney": {
        "type": "object",
        "properties": {
            "project_id": {"type": "string"},
            "env_key": {"type": "string"},
            "channel_id": {"type": "string"},
            "platform": {"type": "string"},
            "current_step": {"type": "integer"},
            "per_platform": {"$ref": f"{REF}JsonObject"},
            "release_strategy": {"type": "string"},
            "gray_ratio": {"type": "string"},
            "rollout_percentage": {"type": "integer"},
            "is_gray_active": {"type": "boolean"},
        },
    },
    "ReleaseJourneyResponse": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}ReleaseJourney"},
        },
    },
    "ProjectSummary": {
        "type": "object",
        "properties": {
            "project_id": {"type": "string"},
            "project_name": {"type": "string"},
            "status": {"type": "string"},
        },
    },
    "ProjectListResponse": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"type": "array", "items": {"$ref": f"{REF}ProjectSummary"}},
        },
    },
    "VersionRow": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "version_name": {"type": "string"},
            "version_code": {"type": "string"},
            "platform": {"type": "string"},
            "rollout_percentage": {"type": "integer"},
        },
    },
    "VersionResponse": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}VersionRow"},
        },
    },
    "BootstrapPayload": {
        "type": "object",
        "properties": {
            "version_name": {"type": "string"},
            "version_code": {"type": "string"},
            "rollout_percentage": {"type": "integer"},
            "force_update": {"type": "boolean"},
            "network_profile": {"$ref": f"{REF}JsonObject"},
            "active_bundle_id": {"type": "string"},
        },
    },
    "BootstrapResponse": {
        "type": "object",
        "required": ["ok"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}BootstrapPayload"},
        },
    },
    "TopologyRow": {
        "type": "object",
        "properties": {
            "topology_id": {"type": "string"},
            "project_id": {"type": "string"},
            "env_key": {"type": "string"},
            "name": {"type": "string"},
            "status": {"type": "string"},
        },
    },
    "TopologyListResponse": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"type": "array", "items": {"$ref": f"{REF}TopologyRow"}},
        },
    },
    "UserFavoritesResponse": {
        "type": "object",
        "required": ["ok", "data"],
        "properties": {
            "ok": {"type": "boolean", "enum": [True]},
            "data": {"$ref": f"{REF}UserFavorites"},
        },
    },
    "ToggleFavoriteRequest": {
        "type": "object",
        "properties": {
            "key": {"type": "string"},
            "project_id": {"type": "string"},
            "active": {"type": "boolean"},
        },
    },
    "ExpandGrayRequest": {
        "type": "object",
        "oneOf": [{"required": ["target_ratio"]}, {"required": ["rollout_percentage"]}],
        "properties": {
            "target_ratio": {"type": "integer", "minimum": 1, "maximum": 100},
            "rollout_percentage": {"type": "integer", "minimum": 1, "maximum": 100},
        },
    },
    "VerifyReleaseRequest": {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}},
    },
    "ApproveReleaseRequest": {
        "type": "object",
        "properties": {"note": {"type": "string"}},
    },
    "QuickPublishRequest": {
        "type": "object",
        "properties": {
            "env_key": {"type": "string"},
            "channel_id": {"type": "string"},
            "platform": {"type": "string"},
            "version_id": {"type": "string"},
            "skip_build": {"type": "boolean"},
            "force_build": {"type": "boolean"},
            "auto_verify": {"type": "boolean"},
        },
    },
}

EXACT_ROUTE_SCHEMAS: Dict[Tuple[str, str], Dict[str, str]] = {
    ("/api/ops-platform/topology/node/deployments", "get"): {"response": "NodeDeploymentHistory"},
    ("/api/user/favorites", "get"): {"response": "UserFavoritesResponse"},
    ("/api/user/favorites", "put"): {"request": "UserFavorites", "response": "UserFavoritesResponse"},
    ("/api/user/favorites/toggle-page", "post"): {"request": "ToggleFavoriteRequest", "response": "UserFavoritesResponse"},
    ("/api/user/favorites/toggle-project", "post"): {"request": "ToggleFavoriteRequest", "response": "UserFavoritesResponse"},
    ("/api/projects/context-catalog", "get"): {"response": "ProjectListResponse"},
    ("/api/projects/{project_id}/release-orders", "get"): {"response": "ReleaseOrderList"},
    ("/api/projects/{project_id}/release-orders", "post"): {"request": "MutationRequest", "response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/release-orders/{order_id}", "get"): {"response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/release-orders/{order_id}", "patch"): {"request": "MutationRequest", "response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/release-orders/{order_id}/publish", "post"): {"request": "MutationRequest", "response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/release-orders/{order_id}/expand-gray", "post"): {"request": "ExpandGrayRequest", "response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/release-orders/{order_id}/verify", "post"): {"request": "VerifyReleaseRequest", "response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/release-orders/{order_id}/approve", "post"): {"request": "ApproveReleaseRequest", "response": "ReleaseOrderResponse"},
    ("/api/projects/{project_id}/environments/{env_key}/channels/{channel_id}/release-journey", "get"): {"response": "ReleaseJourneyResponse"},
    ("/api/projects/{project_id}/environments/{env_key}/channels/{channel_id}/build-journey", "get"): {"response": "ApiOkDataObject"},
    ("/api/projects/{project_id}/delivery-attempts/quick-publish", "post"): {"request": "QuickPublishRequest", "response": "ApiOkDataObject"},
    ("/api/public/runtime-bootstrap", "get"): {"response": "BootstrapResponse"},
    ("/openapi.json", "get"): {"response": "JsonObject"},
}

COMMON_QUERY_PARAMS: Dict[str, Dict[str, Any]] = {
    "platform": {"name": "platform", "in": "query", "schema": {"type": "string"}},
    "version_id": {"name": "version_id", "in": "query", "schema": {"type": "string"}},
    "bundle_id": {"name": "bundle_id", "in": "query", "schema": {"type": "string"}},
    "env_key": {"name": "env_key", "in": "query", "schema": {"type": "string"}},
    "channel_id": {"name": "channel_id", "in": "query", "schema": {"type": "string"}},
    "project_id": {"name": "project_id", "in": "query", "schema": {"type": "string"}},
    "q": {"name": "q", "in": "query", "schema": {"type": "string"}},
    "page": {"name": "page", "in": "query", "schema": {"type": "integer", "minimum": 1}},
    "page_size": {"name": "page_size", "in": "query", "schema": {"type": "integer", "minimum": 1}},
}


def _infer_query_params(path: str, endpoint: str) -> List[Dict[str, Any]]:
    params: List[Dict[str, Any]] = []
    if path == "/api/ops-platform/topology/node/deployments":
        return [{"name": key, "in": "query", "required": True, "schema": {"type": "string", "minLength": 1}}
                for key in ("project_id", "env_key", "topology_id", "node_id")]
    if "/release-journey" in path or "/build-journey" in path:
        params.extend([dict(COMMON_QUERY_PARAMS[k]) for k in ("platform", "version_id", "bundle_id")])
    if "/admin/search" in path:
        params.append(dict(COMMON_QUERY_PARAMS["q"]))
    if endpoint.endswith("_list") or "list_" in endpoint:
        for key in ("env_key", "channel_id", "platform", "project_id", "page", "page_size"):
            if key in path or key.replace("_", "") in endpoint:
                params.append(dict(COMMON_QUERY_PARAMS[key]))
    if "/runtime-bootstrap" in path:
        for key in ("project_id", "env_key", "channel_id", "platform"):
            params.append(dict(COMMON_QUERY_PARAMS[key]))
    return params


def _infer_schemas(path: str, method: str, endpoint: str) -> Dict[str, str]:
    exact = EXACT_ROUTE_SCHEMAS.get((path, method.lower()))
    if exact:
        return exact
    if path.startswith("/api/public/"):
        if "bootstrap" in path:
            return {"response": "BootstrapResponse"}
        return {"response": "ApiOkDataObject"}
    if path.startswith("/api/"):
        if method.lower() in {"post", "put", "patch"}:
            req = "MutationRequest"
            if "verify" in path:
                req = "VerifyReleaseRequest"
            elif "approve" in path:
                req = "ApproveReleaseRequest"
            elif "expand-gray" in path:
                req = "ExpandGrayRequest"
            elif "quick-publish" in path:
                req = "QuickPublishRequest"
            elif "toggle-page" in path or "toggle-project" in path:
                req = "ToggleFavoriteRequest"
            elif "favorites" in path:
                req = "UserFavorites"
            resp = "ReleaseOrderResponse" if "release-orders" in path else "ApiOkDataObject"
            return {"request": req, "response": resp}
        if method.lower() == "get":
            if "release-orders" in path and "{" not in path.split("release-orders")[-1]:
                return {"response": "ReleaseOrderList"}
            if "release-orders" in path:
                return {"response": "ReleaseOrderResponse"}
            if "topology" in path:
                return {"response": "TopologyListResponse"}
            if "projects" in path and path.endswith("/projects") or "context-catalog" in path:
                return {"response": "ProjectListResponse"}
            if "versions" in path and "{version_id}" in path:
                return {"response": "VersionResponse"}
            return {"response": "ApiOkDataObject"}
        if method.lower() == "delete":
            return {"response": "ApiOkEmpty"}
    if path.endswith(".json") or path.endswith(".xml") or "/download" in path:
        return {"response": "BinaryResponse"}
    return {"response": "HtmlPageResponse"}


def _json_response(schema_name: str, description: str = "OK") -> Dict[str, Any]:
    if schema_name == "HtmlPageResponse":
        return {
            "description": description,
            "content": {"text/html": {"schema": {"$ref": f"{REF}HtmlPageResponse"}}},
        }
    if schema_name == "BinaryResponse":
        return {
            "description": description,
            "content": {"application/octet-stream": {"schema": {"$ref": f"{REF}BinaryResponse"}}},
        }
    return {
        "description": description,
        "content": {"application/json": {"schema": {"$ref": f"{REF}{schema_name}"}}},
    }


def _preview_media(op):
    media = ("image/png", "image/jpeg", "image/gif", "image/webp", "video/mp4", "video/webm", "video/quicktime")
    content = {name: {"schema": {"$ref": REF + "BinaryResponse"}} for name in media}
    op["parameters"].append({"name": "Range", "in": "header", "schema": {"type": "string"},
                             "example": "bytes=0-1023"})
    op["responses"] = {
        "200": {"description": "Product image or video", "content": content},
        "206": {"description": "Partial media", "content": content,
                "headers": {"Content-Range": {"schema": {"type": "string"}}}},
        "304": {"description": "Media unchanged"},
        "403": _json_response("ApiError", "Forbidden"),
        "404": _json_response("ApiError", "Media not found"),
        "416": {"description": "Range not satisfiable"},
    }


def _admin_submission(op, path, method):
    op["responses"].pop("201", None)
    op["responses"]["200"] = _json_response("JsonObject")
    op["responses"]["409"] = _json_response("ApiError", "Submission conflict or stale task")
    if method == "DELETE":
        op.setdefault("parameters", []).append({
            "name": "X-Task-Revision", "in": "header", "required": True, "schema": {"type": "string"},
            "description": "deletion_revision from the task list.",
        })
        return
    if path == "/admin/approval/create":
        properties = {field: {"type": "string"} for field in ("type", "target_type", "target_id", "reason", "project_id")}
        properties["submission_id"] = {"type": "string", "pattern": "^[0-9a-f]{32}$",
                                       "description": "Reuse only when retrying the same submission."}
    elif path.endswith("/batch-delete"):
        properties = {"task_ids": {"type": "array", "items": {"type": "string"}},
                      "expected_revisions": {"type": "object", "additionalProperties": {"type": "string"},
                                             "description": "Task ID to deletion_revision."}}
    else:
        properties = {"expected_revision": {"type": "string", "description": "revision from the task list."}}
        if path.endswith("/handoff"):
            properties["passed_to_user"] = {"type": "string"}
        elif path.endswith("/update-status"):
            properties["status"] = {"type": "string"}
    op["requestBody"] = {"required": True, "content": {"application/json": {
        "schema": {"type": "object", "properties": properties, "additionalProperties": True}}}}
    required = ["submission_id", "target_id"] if path == "/admin/approval/create" else list(properties)
    op["requestBody"]["content"]["application/json"]["schema"]["required"] = required


def _product_submission(op, method):
    op["responses"].pop("201", None)
    op["responses"]["200"] = _json_response("JsonObject")
    op["responses"]["409"] = _json_response("ApiError", "Draft conflict or stale product version")
    if method == "DELETE":
        op.setdefault("parameters", []).append({
            "name": "X-Product-Version", "in": "header", "required": True,
            "schema": {"type": "string"}, "description": "Version from the displayed product.",
        })
        return
    schema = {"type": "object", "required": ["id", "draft_id", "name"] if method == "POST" else ["version"],
              "properties": {key: {"type": "string"} for key in ("name", "intro", "description", "project_id")}}
    if method == "POST":
        schema["properties"].update(id={"type": "string"}, draft_id={
            "type": "string", "description": "Must match id. Reuse the pair only for a retry of the same draft."})
    else:
        schema["properties"]["version"] = {"type": "string", "description": "data-version from the product form."}
    op["requestBody"] = {"required": True, "content": {
        media: {"schema": schema} for media in ("multipart/form-data", "application/x-www-form-urlencoded")
    }}


_TOPOLOGY_EDITS = {"/api/ops-platform/node/add-from-preset"} | {
    "/api/ops-platform/topology/" + suffix for suffix in (
        "apply-blueprint", "auto-bind-agents", "edge/delete", "edge/upsert", "node/bind-agent",
        "node/bind-service", "node/clone", "node/delete", "node/disable", "node/update",
        "structured/add-existing-target", "structured/add-new-target", "structured/delete-edge",
        "structured/delete-node", "save",
    )
}
_DEVICES = "/api/admin/projects/{project_id}/test-devices"


def _revision_write(op, path, method):
    op["responses"].pop("201", None)
    op["responses"]["409"] = _json_response("ApiError", "Revision missing or stale. Refresh before retrying.")
    if method == "DELETE":
        op.setdefault("parameters", []).append({
            "name": "expected_updated_at", "in": "query", "required": True,
            "schema": {"type": "string"}, "description": "updated_at from the device list.",
        })
        return
    if path == _DEVICES:
        schema = {"type": "object", "required": ["device_id"], "properties": {
            "device_id": {"type": "string"}, "id": {"type": "string"},
            "expected_updated_at": {"type": "string", "description": "Required on edit. Copy updated_at from the device list."},
        }, "anyOf": [{"not": {"required": ["id"]}}, {"properties": {"id": {"enum": [""]}}},
                     {"required": ["expected_updated_at"]}]}
    else:
        schema = {"type": "object", "properties": {
            "expected_revision": {"type": "string", "description": "Use topology.meta.updated_at from the loaded graph."},
        }}
        if path.endswith("/save"):
            schema.update(required=["topology"], anyOf=[
                {"required": ["expected_revision"]},
                {"properties": {"topology": {"type": "object", "required": ["meta"], "properties": {
                    "meta": {"type": "object", "required": ["updated_at"], "properties": {"updated_at": {"type": "string"}}}
                }}}},
            ])
        else:
            schema["required"] = ["expected_revision"]
    op["requestBody"] = {"required": True, "content": {"application/json": {"schema": schema}}}


def enrich_operation(method: str, endpoint: str, rule: str, op: Dict[str, Any]) -> Dict[str, Any]:
    path = _flask_path_to_openapi(rule)
    schemas = _infer_schemas(path, method, endpoint)
    params = list(op.get("parameters") or [])
    for qp in _infer_query_params(path, endpoint):
        if not any(p.get("name") == qp.get("name") and p.get("in") == "query" for p in params):
            params.append(qp)
    if params:
        op["parameters"] = params
    if method in ("POST", "PUT", "PATCH") and "request" in schemas:
        op["requestBody"] = {
            "required": method in ("POST", "PUT"),
            "content": {
                "application/json": {"schema": {"$ref": f"{REF}{schemas['request']}"}},
            },
        }
    response_schema = schemas.get("response", "ApiOkDataObject")
    op["responses"] = {
        "200": _json_response(response_schema, "OK"),
        "201": _json_response(response_schema, "Created"),
        "400": _json_response("ApiError", "Bad request"),
        "401": _json_response("ApiError", "Unauthorized"),
        "403": _json_response("ApiError", "Forbidden"),
        "404": _json_response("ApiError", "Not found"),
    }
    if not path.startswith("/api/"):
        op["responses"]["200"] = _json_response("HtmlPageResponse", "OK")
    task_item = "/admin/projects/{project_id}/tasks/{task_id}"
    if path == "/api/admin/products/media/{product_id}/{filename}" and method == "GET":
        _preview_media(op)
    elif ((method == "POST" and path == "/admin/products") or
          (method in ("PUT", "DELETE") and path == "/admin/products/{product_id}")):
        _product_submission(op, method)
    elif ((path == task_item and method in ("PUT", "DELETE")) or
          (method == "POST" and path in ("/admin/approval/create", task_item + "/handoff",
                                         task_item + "/update-status", "/admin/projects/{project_id}/tasks/batch-delete"))):
        _admin_submission(op, path, method)
    elif ((method == "POST" and (path in _TOPOLOGY_EDITS or path == _DEVICES))
          or (method == "DELETE" and path == _DEVICES + "/{record_id}")):
        _revision_write(op, path, method)
    elif path == "/ops-assets/workbench.js":
        op["responses"] = {
            "200": {"description": "Topology workbench script", "content": {"application/javascript": {"schema": {"type": "string"}}}},
            "304": {"description": "Unchanged workbench script"},
        }
    elif path == "/api/ops-platform/topology/node/deployments":
        op["responses"]["409"] = _json_response("ApiError", "Topology no longer available in this scope")
    if path == "/docs/client_bootstrap_contract":
        op["responses"]["200"] = {"description": "Bootstrap contract",
                                  "content": {"text/markdown": {"schema": {"type": "string"}}}}
    elif path.startswith("/docs/") and "/attachment/" in path:
        op["responses"]["200"] = _json_response("BinaryResponse")
    elif (path == "/docs" or path.startswith("/docs/")) and method != "GET":
        op["responses"]["200"] = _json_response("ApiOkEmpty")
        op["responses"]["409"] = _json_response("ApiError", "Document changed")
        if path == "/docs/upload":
            op["requestBody"] = {"required": True, "content": {"multipart/form-data": {"schema": {
                "type": "object", "required": ["file"],
                "properties": {"file": {"type": "string", "format": "binary"}, "doc_id": {"type": "string"}}
            }}}}
    tags = op.setdefault("tags", [])
    if path.startswith("/api/public/"):
        tags.append("public")
    elif path.startswith("/api/projects/"):
        tags.append("projects")
    elif path.startswith("/api/user/"):
        tags.append("user")
    elif path.startswith("/api/gm-ops/"):
        tags.append("gm-ops")
    elif path.startswith("/admin/ops"):
        tags.append("ops")
    elif path.startswith("/admin/"):
        tags.append("admin")
    elif path.startswith("/api/"):
        tags.append("api")
    else:
        tags.append("portal")
    op["tags"] = sorted(set(tags))
    return op


def _flask_path_to_openapi(rule: str) -> str:
    return re.sub(r"<(?:[^:>]+:)?([^>]+)>", r"{\1}", rule)


def build_components() -> Dict[str, Any]:
    return {"schemas": COMPONENT_SCHEMAS}
