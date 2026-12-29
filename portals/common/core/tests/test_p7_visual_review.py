"""Visual comparison is exact even for a single channel and cannot accept missing inputs."""
from pathlib import Path

from scripts import p7_visual_review as review


def test_approved_inventory():
    pairs = list(review.pairs())
    assert len(pairs) == len(set(pairs)) == 21
    assert len({name for _, name, _ in pairs}) == 15
    assert len({(mode, capture) for mode, _, capture in pairs}) == 21


def test_comparison(tmp_path):
    sample = Path(__file__).parent / "fixtures/mobile"
    icon = sample / "icon.png"
    assert "error" in review.compare(icon, tmp_path / "missing.png")
    assert "error" in review.compare(icon, sample / "cover.png")
    same = review.compare(icon, icon)
    assert same["changed"] == same["max_channel_delta"] == 0
    assert same["bbox"] is None
    assert same["capture_sha256"] == same["reference_sha256"]
    day, night = sample / "day.png", sample / "night.png"
    different = review.compare(day, night)
    assert different["changed"] == sum(different["regions"].values()) > 0
    assert different["max_channel_delta"] > 0 and different["bbox"]


def test_tolerate_faint_edges_but_reject_missing_actions_and_wrong_state():
    from PIL import Image

    blank = Image.new("RGB", (1440, 900), "white")
    expected = blank.copy()
    expected.paste("#2059d3", (1176, 752, 1376, 792))
    near = expected.copy()
    near.paste("#f6f6f6", (1176, 751, 1376, 752))
    assert review._layout_checks(expected, near, False, False)[0]["passed"]
    wrong = expected.copy()
    wrong.paste("#c9323f", (1176, 752, 1376, 792))
    for page in (blank, wrong):
        assert not review._layout_checks(expected, page, False, False)[0]["passed"]
    assert not review._layout_checks(expected, Image.new("RGB", blank.size, "#e5e5e5"), False, False)[0]["passed"]
