# -*- coding: utf-8 -*-
"""Canonical feature keys for ops analytics (P4-06)."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

# feature_key -> catalog entry
# enter/success/fail: event names used as fallback funnel when feature_step absent
FEATURE_CATALOG: Dict[str, Dict[str, Any]] = {
    "pve": {
        "label": "PVE 关卡",
        "heat_key": "heat_pve",
        "enter": "stage_enter",
        "success": "stage_clear",
        "fail": "stage_fail",
        "fallback_steps": [
            ("enter", "进入关卡", "stage_enter"),
            ("clear", "通关", "stage_clear"),
            ("fail", "失败", "stage_fail"),
        ],
    },
    "idle": {
        "label": "挂机",
        "heat_key": "heat_idle",
        "enter": "idle_claim",
        "success": "idle_claim",
        "fail": "",
        "fallback_steps": [("claim", "领取挂机", "idle_claim")],
    },
    "gacha": {
        "label": "抽卡",
        "heat_key": "heat_gacha",
        "enter": "gacha_pull",
        "success": "gacha_pull",
        "fail": "",
        "fallback_steps": [("pull", "抽卡", "gacha_pull")],
    },
    "arena": {
        "label": "竞技场",
        "heat_key": "heat_arena",
        "enter": "arena_battle",
        "success": "arena_battle",
        "fail": "",
        "fallback_steps": [("battle", "竞技对战", "arena_battle")],
    },
    "tower": {
        "label": "爬塔",
        "heat_key": "heat_tower",
        "enter": "tower_clear",
        "success": "tower_clear",
        "fail": "",
        "fallback_steps": [("clear", "爬塔通关", "tower_clear")],
    },
    "task": {
        "label": "周期任务",
        "heat_key": "heat_task",
        "enter": "task_claim",
        "success": "task_claim",
        "fail": "",
        "fallback_steps": [("claim", "任务领取", "task_claim")],
    },
    "battlepass": {
        "label": "战令",
        "heat_key": "heat_battlepass",
        "enter": "battlepass_claim",
        "success": "battlepass_claim",
        "fail": "",
        "fallback_steps": [("claim", "战令领取", "battlepass_claim")],
    },
}

AD_TYPES = ("rewarded", "interstitial", "banner", "native", "other")


def list_features() -> List[Dict[str, str]]:
    return [{"key": k, "label": str(v.get("label") or k), "heat_key": str(v.get("heat_key") or "")} for k, v in FEATURE_CATALOG.items()]


def get_feature(key: str) -> Dict[str, Any]:
    return dict(FEATURE_CATALOG.get(str(key or "").strip()) or {})


def heat_to_feature() -> Dict[str, str]:
    return {str(v["heat_key"]): k for k, v in FEATURE_CATALOG.items() if v.get("heat_key")}


def touch_event_names() -> Tuple[str, ...]:
    names = set()
    for v in FEATURE_CATALOG.values():
        for field in ("enter", "success", "fail"):
            n = str(v.get(field) or "").strip()
            if n:
                names.add(n)
    return tuple(sorted(names))
