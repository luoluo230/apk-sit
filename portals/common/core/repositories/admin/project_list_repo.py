"""Read release environments without polling or changing build state."""

from models.db import get_cursor


def production_orders() -> set[str]:
    with get_cursor() as cur:
        rows = cur.execute(
            "SELECT release_order_id FROM release_orders WHERE env_key = 'production' "
            "AND status IN ('verified', 'published')"
        ).fetchall()
    return {row[0] for row in rows}
