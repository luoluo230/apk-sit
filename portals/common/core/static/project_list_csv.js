window.ProjectListCsv = function (el, reload) {
  "use strict";
  const dialog = el("plCsv"), file = el("plCsvFile"), input = el("plCsvSource");
  const output = el("plCsvReport"), reset = el("plCsvReset");
  const preview = el("plCsvPreview"), commit = el("plCsvCommit");
  let retry, checked, busy = false, done = false;

  function feedback(text, error = false) {
    output.textContent = text;
    output.classList.toggle("is-error", error);
  }
  function sync() {
    for (const button of dialog.querySelectorAll("[data-csv-close]")) button.disabled = busy;
    preview.disabled = busy || done || !input.value.trim();
    commit.disabled = busy || done || !checked?.valid_rows.length;
    preview.textContent = retry ? "预检失败行" : "预检";
    commit.textContent = retry ? "重试失败行" : "确认导入";
    input.readOnly = file.disabled = busy || done;
    reset.hidden = busy || !(retry || done);
  }
  function changed() {
    checked = null;
    feedback(retry ? `请保留原行号，只修改第 ${retry.join("、")} 行后重新预检。` : "请先预检，确认后才会创建项目。");
    sync();
  }
  function report(result) {
    const {valid_rows, failed_rows, errors, created_count} = result;
    const status = result.preview ? `预检通过 ${valid_rows.length} 行` : `已创建 ${created_count} 个项目`;
    const hint = failed_rows.length ? (result.preview ? "确认时仅导入通过的行。" : "请保持行号，修正后仅重试失败行。") : "";
    feedback([`${status}，失败 ${failed_rows.length} 行。${hint}`, ...errors].join("\n"), !!failed_rows.length);
    if (result.preview) checked = result;
    else {
      retry = failed_rows.length ? failed_rows : null;
      done = !retry;
      checked = null;
      if (created_count) reload();
    }
  }
  async function submit(isPreview) {
    if (busy || (!isPreview && !checked?.valid_rows.length)) return;
    const body = {csv: input.value, preview: isPreview, retry_rows: retry};
    busy = true;
    sync();
    feedback(isPreview ? "正在预检…" : "正在导入…");
    try {
      const res = await PortalUI.request("/admin/projects/import-csv", {
        method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
      });
      report(res.data || res);
    } catch (e) {
      checked = null;
      if (e.result?.failed_rows?.length) report(e.result);
      else {
        if (!isPreview && !e.status) reload();
        feedback(e.message, true);
      }
    } finally {
      busy = false;
      sync();
    }
  }
  el("p01QuickImport").onclick = () => { sync(); dialog.showModal(); };
  for (const button of dialog.querySelectorAll("[data-csv-close]")) button.onclick = () => dialog.close();
  dialog.oncancel = e => { if (busy) e.preventDefault(); };
  dialog.onclose = () => el("p01New").focus();
  file.onchange = async () => {
    const source = file.files[0];
    if (!source) return;
    busy = true;
    sync();
    try {
      input.value = await source.text();
      changed();
    } catch {
      feedback("文件读取失败，请重新选择。", true);
    } finally {
      file.value = "";
      busy = false;
      sync();
    }
  };
  input.oninput = changed;
  preview.onclick = () => submit(true);
  commit.onclick = () => submit(false);
  reset.onclick = () => { input.value = ""; retry = undefined; done = false; changed(); input.focus(); };
};
