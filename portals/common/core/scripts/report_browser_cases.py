"""Isolated project report and analytics browser checks."""
from datetime import datetime

from platform_admin_cases import post


def check_widths(page):
    for width in (1920, 1440, 1280, 768, 390, 375):
        page.set_viewport_size(dict(width=width, height=900))
        page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (page.url, width, page.evaluate(
            """[...document.querySelectorAll('.pm-page *')].filter(el => el.getBoundingClientRect().right > innerWidth)
                .map(el => [el.className,el.getBoundingClientRect().right]).slice(0, 8)"""))
    page.set_viewport_size(dict(width=1280, height=720))


def check_reports(page, peer, base, out, username):
    from data.downloads import download_stats, save_stats, save_download_events
    from repositories.admin.projects_repo import upsert_project

    pid, other = "rep_qa", "rep_qa_extra"
    owner = {"created_by": "林遥", "name": "隔离报表"}
    upsert_project(pid, dict(owner, viewers=[username]))
    upsert_project(other, dict(owner, name="另一报表"))
    today = datetime.now().strftime("%Y-%m-%d")
    names = [f"{key}_android_1.2.3.apk" for key in (pid, other, "rep_qax")]
    download_stats.update(dict(zip(names, (8, 13, 21))))
    save_stats()
    save_download_events([dict(filename=name, date=today, source="qr", ip="127.0.0.1") for name in names])
    path = "/admin/reports"
    project_url = base + path + "?project_id=" + pid
    assert peer.request.get(project_url + "x").status == 404
    assert peer.request.get(project_url + "_extra").status == 403
    assert peer.goto(project_url).ok
    assert "暂无模板" in peer.locator("#templates_page").inner_text()
    create = path + "/templates"
    for i in range(21):
        template = post(page, create, dict(project_id=pid, name=f"报表编号{i:02}"))
        if i == 0:
            oldest = template["id"]
    post(page, create, dict(name="不允许混合", project_id=pid, config={"project_id": other}), 400)
    post(page, create, dict(name="不可见报表", project_id=other))
    peer.reload()
    assert "不可见报表" not in peer.locator("body").inner_text()
    assert peer.locator("#templates_page tbody tr").count() == 6
    nav = peer.get_by_role("navigation", name="报表模板分页")
    nav.get_by_label("下一页").click()
    assert "templates_page=2" in peer.url
    nav.get_by_label("第 4 页").click()
    assert "templates_page=4" in peer.url and "project_id=" + pid in peer.url
    run = path + "/run/" + oldest
    with peer.expect_download() as report:
        peer.locator(f'a[href="{run}"]').click()
    csv = report.value.path().read_text(encoding="utf-8-sig")
    assert names[0] in csv and all(name not in csv for name in names[1:]), csv[:230]
    peer.locator("#exports_page").get_by_text("报表编号00", exact=True).wait_for()
    assert "templates_page=4" in peer.url
    for _ in range(20):
        assert peer.request.get(base + run).ok
    peer.reload()
    nav = peer.get_by_role("navigation", name="导出记录分页")
    nav.get_by_label("第 4 页").click()
    assert "exports_page=4" in peer.url and "templates_page=4" in peer.url
    assert nav.locator('[aria-current="page"]').inner_text() == "4"
    assert peer.locator("#exports_page tbody tr").count() == 3, peer.locator("#exports_page").inner_text()[:260]
    peer.screenshot(path=out / "reports-page4.png")
    with peer.expect_download():
        peer.locator(f'a[href="{run}"]').click()
    # refreshHistory replaces the DOM and calls history.replaceState without a navigation.
    peer.locator("#reportResult").filter(has_text="已发起 CSV 下载，导出记录已刷新").wait_for()
    assert "exports_page=" not in peer.url and "templates_page=4" in peer.url, peer.url
    assert nav.locator('[aria-current="page"]').inner_text() == "1"
    assert peer.locator("#exports_page tbody tr").count() == 6
    with peer.expect_navigation(wait_until="domcontentloaded"):
        nav.get_by_label("第 4 页").click()
    assert nav.locator('[aria-current="page"]').inner_text() == "4"
    assert "exports_page=4" in peer.url and "section=" not in peer.url and "templates_page=4" in peer.url
    assert peer.locator("#exports_page tbody tr").count() == 4
    check_widths(peer)
    peer.fill("#tplName", "项目视图回读")
    peer.route("**/admin/reports/templates", lambda route: route.abort(), times=1)
    peer.locator("#reportTemplateForm button").click()
    peer.locator("#reportFeedback").get_by_text("操作结果未知", exact=False).wait_for()
    assert peer.input_value("#tplName") == "项目视图回读"
    peer.locator("#reportTemplateForm button").click()
    peer.locator("#templates_page").get_by_text("项目视图回读", exact=True).wait_for()
    assert "templates_page=" not in peer.url and "exports_page=" not in peer.url
    assert peer.locator('.report-page .record-heading a').get_attribute("href") == "/dashboard?project=" + pid
    assert peer.locator('a[href^="/dashboard/export"]').get_attribute("href").endswith("project=" + pid)
    cards = peer.request.get(base + path + "/dashboard").json()["cards"]
    assert cards[0]["series"][0]["value"] == 8 and cards[1]["series"][0]["value"] is None
    print("Reports project isolation, exact filename, independent pagination, retry and CSV PASS", flush=True)

    api = base + "/api/analytics/"
    queries = {"trends": "this_week", "source-stats": "total", "retention": "total_downloads",
               "version-stats": "total_downloads", "region-stats": "items", "downloads-by-date": "data"}
    for route, field in queries.items():
        response = peer.request.get(api + route, params={"project": pid})
        assert response.ok, (route, response.status)
        actual = response.json()[field]
        if field == "items":
            actual = sum(row["count"] for row in actual)
        if field == "data":
            actual = sum(actual)
        assert actual == (8 if field == "total_downloads" and route == "version-stats" else 1), (route, actual)
        assert peer.request.get(api + route, params={"project": other}).status == 403
    requests = []
    peer.on("request", lambda req: requests.append(req.url) if req.url.startswith(api) else None)
    assert peer.goto(base + "/dashboard?project=" + pid, wait_until="domcontentloaded", timeout=17000).ok
    peer.locator(".analytics-more summary").click()
    peer.locator("#versionStats").get_by_text("1.2.3", exact=False).first.wait_for()
    from urllib.parse import parse_qs, urlsplit
    assert len(requests) == 5
    for url in requests:
        endpoint = urlsplit(url)
        expected = {"project": [pid]}
        if endpoint.path.endswith(("/source-stats", "/retention")):
            expected.update({key: [peer.input_value(f".analytics-filter [name={key}]")] for key in ("from", "to")})
        assert parse_qs(endpoint.query) == expected, url
    assert names[1] not in peer.locator("body").inner_text()
    assert peer.locator(".distribution-legend a span").all_text_contents() == ["隔离报表", "1"]
    assert peer.locator("#projectChart a").count() == 1
    assert peer.locator("#projectChart a").get_attribute("href").endswith("project=" + pid)
    assert peer.locator("#projectChart circle").get_attribute("stroke-dasharray") == "100.0 100"
    peer.locator("#trendsChart b").first.wait_for(state="attached")
    assert peer.locator("#trendsChart b").count() == 8
    assert peer.locator("#trendsChart b").last.evaluate("node => node.offsetHeight") == 100
    assert peer.request.get(base + "/dashboard/export?from=invalid").status == 400
    import subprocess
    for script in peer.locator('script:not([src]):not([type="application/json"])').all_text_contents():
        subprocess.run(["node", "--check", "-"], input=script, encoding="utf-8", check=True)
    peer.evaluate("window.scrollTo(0,0)")
    peer.set_viewport_size(dict(width=1440, height=900))
    peer.screenshot(path=out / "analytics.png")
    check_widths(peer)
    chart = peer.locator("#projectChart")
    chart.scroll_into_view_if_needed()
    point = {"x": 107, "y": 201}
    with peer.expect_navigation(wait_until="domcontentloaded") as nav:
        chart.click(position=point)
    assert nav.value.ok and "project=" + pid in peer.url and "from=" in peer.url
    print("Dashboard and report six widths, chart drilldown PASS", flush=True)
    with peer.expect_download() as exported:
        peer.locator('a[href^="/dashboard/export"]').click()
    assert exported.value.path().read_text(encoding="utf-8-sig").count(names[0]) == 2
    page.goto(base + "/dashboard?from=" + today + "&to=" + today)
    assert page.locator("#projectChart circle").count() == 3
    assert page.locator(".distribution-legend a").count() == 2
    assert page.locator(".distribution-legend>div span").all_text_contents() == ["未归属", "1"]
    assert page.locator(".distribution-ring strong").inner_text() == "3"
    page.screenshot(path=out / "analytics-three.png")
    with page.expect_navigation():
        page.locator(".distribution-legend a").filter(has_text="另一报表").press("Enter")
    assert page.input_value("[name=project]") == other
    assert page.input_value("[name=from]") == page.input_value("[name=to]") == today
    assert page.locator(".distribution-ring strong").inner_text() == "1"
    page.route("**/api/analytics/trends?*", lambda route: route.abort(), times=1)
    page.fill(".analytics-filter [name=from]", "2000-01-01")
    page.fill(".analytics-filter [name=to]", "2000-01-01")
    with page.expect_navigation():
        page.click(".analytics-filter button")
    page.locator("#dashboardTip").wait_for()
    assert "趋势加载失败" in page.inner_text("#trendsSummary")
    assert "仅保留" in page.inner_text(".analytics-history-note")
    assert page.locator("#projectChart").count() == 0 and "暂无下载数据" in page.inner_text(".distribution")
    assert names[1] in page.inner_text(".ranking") and names[0] not in page.inner_text(".ranking")
    print("Analytics three slices, keyboard, exact dates, empty interval, trend failure PASS", flush=True)
    from analytics_scope_cases import check_interval
    check_interval(peer, base, out, pid, names, today)
    upsert_project(pid, owner)
    for url in (project_url, project_url + "&section=exports", base + run, base + "/dashboard/export?project=" + pid, api + "trends?project=" + pid):
        assert peer.request.get(url).status == 403, url
    peer.goto(base + path)
    assert "报表编号" not in peer.locator("body").inner_text()
    assert "项目视图回读" not in peer.locator("body").inner_text()
    print("Six scoped analytics APIs, five browser requests, CSV and revocation PASS", flush=True)
