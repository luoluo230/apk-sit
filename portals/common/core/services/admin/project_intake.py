"""Shared project inputs and row-level CSV validation."""
import csv
import io

from repositories.admin import projects_repo
from services.admin.envelope import attach_legacy_error, fail, ok
from services.baas.scale_profiles import normalize_tier, require_tier
from services.release.env_registry import require_environment


def normalize_creation(data: dict) -> dict:
    pid = str(data.get("id") or data.get("project_id") or "").strip()
    name = str(data.get("name") or "").strip()
    mode = str(data.get("server_mode") or "").strip().lower()
    if not pid or not name:
        raise ValueError("项目ID和名称不能为空")
    if mode not in ("topology", "casual_baas"):
        raise ValueError("请选择服务器类型：独立游戏服务器或托管游戏服务")
    tier = require_tier if mode == "casual_baas" else normalize_tier
    return {
        **data, "id": pid, "name": name, "server_mode": mode,
        "capacity_tier": tier(data.get("capacity_tier")),
        "default_env": require_environment(data.get("default_env") or "development"),
    }


def _csv_payload(row: dict) -> dict:
    pid = (row.get("project_id") or row.get("id") or "").strip()
    channels = (row.get("channels") or "").replace("，", ",")
    return normalize_creation({
        "id": pid, "name": row.get("name") or pid, "intro": row.get("intro") or "",
        "channels": [v.strip() for v in channels.split(",") if v.strip()],
        "server_mode": row.get("server_mode"), "capacity_tier": row.get("capacity_tier"),
        "default_env": row.get("default_env"),
    })


def import_projects_csv(csv_text: str, created_by: str, tenant_id: str = "default",
                        *, preview: bool = False, retry_rows: list | None = None):
    from services.admin.project_service import create_project

    if retry_rows is not None and (not isinstance(retry_rows, list) or not retry_rows
                                   or any(type(i) is not int or i < 2 for i in retry_rows)):
        return attach_legacy_error(fail("请指定需要重试的数据行", code="validation_error")), 400
    reader = csv.DictReader(io.StringIO(str(csv_text or "").lstrip("\ufeff")), strict=True)
    try:
        rows = list(reader)
    except csv.Error:
        return attach_legacy_error(fail("CSV 格式错误，请检查引号和列数")), 400
    if not rows or (retry_rows and max(retry_rows) > len(rows) + 1):
        return attach_legacy_error(fail("CSV 缺少数据或重试行不存在")), 400

    created, valid, errors, failed = [], [], [], []
    seen = set(projects_repo.list_projects())
    for line, row in enumerate(rows, start=2):
        if retry_rows is not None and line not in retry_rows:
            continue
        try:
            if None in row:
                raise ValueError("列数超出表头，多渠道请使用双引号包裹")
            data = _csv_payload(row)
            pid = data["id"]
            if pid in seen:
                raise ValueError(f"项目 {pid} 已存在或重复")
            seen.add(pid)
            if not preview:
                result, status = create_project(data, created_by, tenant_id)
                if status != 200:
                    raise ValueError(result.get("error_message") or "创建失败")
                created.append(pid)
            valid.append(line)
        except ValueError as exc:
            errors.append(f"行 {line}: {exc}")
            failed.append(line)

    report = dict(preview=preview, created=created, created_count=len(created),
                  valid_rows=valid, failed_rows=failed, errors=errors)
    if not valid and not preview:
        return fail("导入失败", code="import_failed", legacy={"error": "; ".join(errors), **report}), 400
    return ok(report, legacy=report), 200
