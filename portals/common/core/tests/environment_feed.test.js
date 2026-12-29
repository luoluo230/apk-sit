const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

test("late filters are discarded and the page owns one timer", async () => {
  let filter = "first";
  const requests = [], renders = [], errors = [], events = {}, timers = new Set();
  const window = {addEventListener: (event, fn) => { events[event] = fn; }};
  const source = fs.readFileSync(path.join(__dirname, "../static/project_environment_feed.js"), "utf8");
  vm.runInNewContext(source, {window, AbortController, setTimeout, clearTimeout,
    setInterval(fn, ms) { assert.equal(ms, 30000); timers.add(fn); return fn; },
    clearInterval(fn) { timers.delete(fn); },
    fetch(url, {signal}) {
      return new Promise(resolve => requests.push({url, signal, finish() {
        resolve({ok:true, headers:{get: () => "application/json"}, json:async () => ({ok:true, data:url})});
      }}));
    },
  });
  const load = window.createEnvironmentFeed({projectId:"demo", envKey:"testing", query:() => "?q=" + filter,
    render:value => renders.push(value), failed:err => errors.push(err)});
  const first = load();
  await load();
  assert.equal(requests.length, 1);
  filter = "next";
  const next = load();
  assert.ok(requests[0].signal.aborted);
  requests[1].finish();
  await next;
  requests[0].finish();
  await first;
  assert.deepEqual(renders, ["/api/projects/demo/environments/testing/runtime-overview?q=next"]);
  const hidden = load();
  events.pagehide();
  assert.equal(timers.size, 0);
  assert.ok(requests[2].signal.aborted);
  requests[2].finish();
  await hidden;
  assert.equal(renders.length, 1);
  events.pageshow({persisted:true});
  assert.equal(timers.size, 1);
  requests[3].finish();
  events.pagehide();
  assert.deepEqual(errors, []);
});
