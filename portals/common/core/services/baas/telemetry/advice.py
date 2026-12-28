# -*- coding: utf-8 -*-
"""Fixed-rule advice for non-ops cockpit (no LLM)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def status_for(value: float, target: float, warn_ratio: float = 0.8) -> str:
    if target <= 0:
        return "green"
    ratio = float(value) / float(target)
    if ratio >= 1.0:
        return "green"
    if ratio >= float(warn_ratio or 0.8):
        return "yellow"
    return "red"


def compare_goals(metrics: Dict[str, float], goals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for g in goals or []:
        key = str(g.get("metric_key") or "")
        if not key:
            continue
        target = float(g.get("target") or 0)
        warn = float(g.get("warn_ratio") or 0.8)
        value = float(metrics.get(key) or 0)
        st = status_for(value, target, warn)
        out.append(
            {
                "metric_key": key,
                "value": value,
                "target": target,
                "warn_ratio": warn,
                "status": st,
            }
        )
    return out


def build_advice(
    *,
    funnel_steps: List[Dict[str, Any]],
    heat_rows: List[Dict[str, Any]],
    goal_rows: List[Dict[str, Any]],
) -> List[str]:
    messages: List[str] = []
    # Max funnel drop
    worst = None
    for step in funnel_steps or []:
        drop = step.get("drop_rate")
        if drop is None:
            continue
        if worst is None or float(drop) > float(worst.get("drop_rate") or 0):
            worst = step
    if worst and float(worst.get("drop_rate") or 0) >= 0.4:
        messages.append(
            f"新手漏斗「{worst.get('label') or worst.get('key')}」跌幅约 "
            f"{int(float(worst['drop_rate']) * 100)}%，流失严重，请检查引导、首关难度或网络/登录。"
        )
    # Lowest heat vs target
    heat_sorted = sorted(
        [h for h in (heat_rows or []) if h.get("status") in ("red", "yellow")],
        key=lambda h: float(h.get("value") or 0),
    )
    if heat_sorted:
        h = heat_sorted[0]
        messages.append(
            f"功能「{h.get('label') or h.get('metric_key')}」参与率偏低"
            f"（{float(h.get('value') or 0):.0%} / 目标 {float(h.get('target') or 0):.0%}），"
            "建议检查入口曝光或奖励吸引力。"
        )
    for g in goal_rows or []:
        if g.get("status") == "red" and g.get("metric_key") == "d1_retention":
            messages.append("次日留存未达标：优先优化首日体验与次日回流奖励，而不是先加新系统。")
            break
    if not messages:
        messages.append("当前核心指标整体平稳；可继续观察漏斗与付费，小步调整奖励与入口。")
    return messages[:5]
