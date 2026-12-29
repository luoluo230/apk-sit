"""Brand edits must survive a reload across all portals."""
import pytest


@pytest.fixture
def brand_files(monkeypatch, tmp_path):
    from services import company_profile, portal_content

    monkeypatch.setattr(company_profile, "COMPANY_PROFILE_FILE", str(tmp_path / "company.json"))
    monkeypatch.setattr(portal_content, "PLAYER_PORTAL_FILE", str(tmp_path / "player.json"))
    monkeypatch.setattr(portal_content, "DEV_PORTAL_FILE", str(tmp_path / "dev.json"))
    return company_profile, portal_content


def test_brand_propagation_preserves_custom_player_title(brand_files):
    company, portal = brand_files
    company.save_company_profile({"company_name": "岚屿工作室"})
    assert company.get_company_profile()["company_name"] == "岚屿工作室"
    assert portal.get_player_portal_content()["site_name"] == "岚屿工作室"
    assert portal.get_dev_portal_content()["site_name"] == "岚屿工作室"
    portal.save_player_portal_content({"site_name": "云岬来信"})
    company.save_company_profile({"company_name": "星轨工作室"})
    assert portal.get_player_portal_content()["site_name"] == "云岬来信"
    assert portal.get_dev_portal_content()["site_name"] == "星轨工作室"


def test_damaged_text_keeps_fallback(brand_files):
    for module in brand_files:
        assert module._clean_text("bad\ufffd", "原名") == "原名"
        assert module._clean_text("???", "原名") == "原名"
        assert module._clean_text("工作室 A", "原名") == "工作室 A"
