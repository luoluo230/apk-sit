"""Assert that a downloaded dashboard file reconciles to the authorized interval."""
import csv
from datetime import date, timedelta

from playwright.sync_api import expect


def check_interval(page, base, out, pid, names, today):
    from data.downloads import download_stats, save_download_events, save_stats

    from data.builds import record_build_version
    record_build_version("test-a", 1, "a", pid, job_name="android")
    record_build_version("test-a", 1, "a", pid, job_name="android")
    record_build_version("test-a", 1, "b", pid, job_name="ios")
    record_build_version("test-b", 1, "c", pid, job_name="android")
    record_build_version("test-a", 2, "d", pid + "_extra", job_name="android")
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    example = dict(filename=names[0], date=today, source="qr", ip="127.0.0.1")
    events = [dict(example, source="=1+2")] + [example] * 5000 + [
        dict(example, source="direct", ip=""), dict(example, date=yesterday, source="site"),
        dict(example, filename=names[1]), dict(example, filename=names[2])]
    save_download_events(events)
    download_stats[names[0]] = 5103
    save_stats()
    query = f"?from={today}&to={today}&project={pid}"
    root = base + "/dashboard"
    api = base + "/api/analytics/"
    page.set_viewport_size(dict(width=1440, height=900))
    assert page.goto(root + query, wait_until="domcontentloaded", timeout=20000).ok
    total = int(page.inner_text(".distribution-ring strong").replace(",", ""))
    assert total == 5002
    expect(page.locator(".insight-metrics strong").first).to_have_text("3")
    assert page.inner_text(".ranking tbody td:last-child").replace(",", "") == "5103"
    with page.expect_download() as exported:
        page.locator("a.export").click()
    with exported.value.path().open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[1][0] == names[0] and rows[1][3] == "5103"
    items = rows[rows.index(["日期", "文件名", "来源", "IP"]) + 1:]
    assert len(items) == total, (len(items), total)
    assert all(row[:2] == [today, names[0]] for row in items)
    assert items[0][2] == "'=1+2" and items[-1][2] == "direct"
    source = page.request.get(api + "source-stats" + query).json()
    assert sum(row["count"] for row in source["items"]) == source["total"] == total, source
    assert page.request.get(api + "downloads-by-date" + query).json()["data"] == [total]
    page.click(".analytics-more summary")
    expect(page.locator("#sourceStats")).to_contain_text("其他 1 次")
    expect(page.locator("#sourceStats")).to_contain_text("站内 0 次")
    expect(page.locator("#retentionStats")).to_contain_text("5001")
    expect(page.locator("#sourceStats")).to_contain_text("其他 1 次 (不足 0.1%)")
    expect(page.locator("#sourceStats")).to_contain_text("扫码 5000 次 (超过 99.9%)")
    if date.fromisoformat(today).weekday() != 0:
        expect(page.locator("#trendsSummary")).to_contain_text("无法计算环比")
    page.evaluate("window.scrollTo(0,0)")
    page.screenshot(path=out / "analytics-interval.png", full_page=True)
    for path in (root, root + "/export", api + "source-stats", api + "retention", api + "downloads-by-date"):
        for extra in ("&from=" + yesterday, "&project=", "&to=" + today):
            assert page.request.get(path + query + extra).status == 400, (path, extra)
    assert page.request.get(api + "source-stats?project=" + pid).json()["total"] == 5003
    print("Selected day 5002 rows, other sources, 5001 known IP events, 5103 cumulative and duplicate filters PASS", flush=True)


def check_analytics_board(page, base, out):
    from data.downloads import download_stats, save_download_events, save_stats
    from report_browser_cases import check_widths

    from data._store import BUILD_VERSION_RECORDS_FILE
    from repositories.admin import shared_documents

    with shared_documents.edit((BUILD_VERSION_RECORDS_FILE, list)) as (records,):
        records.extend(dict(project_id="report" + "abc"[n % 3], instance_id="sample", jenkins_job="android",
                            build_number=n + 1) for n in range(126))
    yesterday = date.today() - timedelta(days=1)
    start = yesterday - timedelta(days=28)
    events = []
    for key, version, total in zip("abcababa", ("2.8.0", "1.6.3", "1.0.4", "2.7.1", "1.6.2", "2.6.8", "1.6.1", "2.6.4"),
                                   (421, 253, 225, 151, 121, 64, 17, 13)):
        filename = f"report{key}_android_{version}.apk"
        download_stats[filename] = total
        # The previous minor release has 17 lifetime downloads outside this interval.
        if version != "1.6.1":
            events.extend(dict(filename=filename, date=(start + timedelta(days=n % 29)).isoformat(),
                               source="qr", ip="127.0.0.1") for n in range(total))
    save_stats()
    save_download_events(events)
    page.set_viewport_size(dict(width=1440, height=900))
    result = page.goto(f"{base}/dashboard?from={start}&to={yesterday}", wait_until="domcontentloaded", timeout=20000)
    assert result.ok
    expect(page.locator(".insight-metrics strong").first).to_have_text("126")
    expect(page.locator(".distribution-ring strong")).to_have_text("1,248")
    expect(page.locator(".distribution-legend span:nth-of-type(2)")).to_have_text(["649", "374", "225"])
    expect(page.locator(".ranking tbody tr")).to_have_count(8)
    expect(page.locator("#retentionStats")).to_contain_text("1248")
    page.evaluate("document.fonts.ready")
    assert page.locator(".insight-metrics i").evaluate_all("""async icons => {
      const loaded = await Promise.all(icons.map(async icon => {
        const url = getComputedStyle(icon, "::before").maskImage.slice(5,-2);
        const image = new Image();
        image.src = url;
        await image.decode();
        return image.naturalWidth > 0;
      }));
      return loaded.length === 4 && loaded.every(Boolean);
    }""")
    page.screenshot(path=out / "analytics-populated.png")
    check_widths(page)
    print("Three real project scopes, 1248 interval downloads and eight cumulative file totals PASS", flush=True)
