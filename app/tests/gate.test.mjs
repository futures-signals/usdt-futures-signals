// The double lock: live signals may only reach the screen when the engine says mode=live AND the
// pre-registered gates passed AND live is enabled. Anything else shows demo/paper, or nothing.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { decideView } = require("../web/gate.js");

const live = { id: "l1", mode: "live", symbol: "BTCUSDT", side: "long" };
const demo = { id: "d1", mode: "demo", symbol: "BTCUSDT", side: "long" };

test("demo mode never shows a live signal, even if one is in the payload", () => {
  const v = decideView({ mode: "demo", gates_passed: false, live_enabled: false },
                       { mode: "demo", signals: [live, demo] });
  assert.equal(v.liveAllowed, false);
  assert.deepEqual(v.signals.map((s) => s.id), ["d1"]);
  assert.equal(v.hidden.live, 1);
  assert.equal(v.banner.kind, "demo");
  assert.equal(v.banner.badge, "تجريبي");
});

test("live mode with gates not passed hides live signals", () => {
  const v = decideView({ mode: "live", gates_passed: false, live_enabled: true },
                       { mode: "live", signals: [live] });
  assert.equal(v.liveAllowed, false);
  assert.equal(v.signals.length, 0);
  assert.equal(v.hidden.live, 1);
  assert.equal(v.banner.kind, "locked");
  assert.equal(v.banner.badge, "مقفل");
});

test("live mode with gates passed but live_enabled false hides live signals", () => {
  const v = decideView({ mode: "live", gates_passed: true, live_enabled: false },
                       { mode: "live", signals: [live] });
  assert.equal(v.liveAllowed, false);
  assert.equal(v.signals.length, 0);
});

test("only mode=live with gates passed and live enabled shows live signals", () => {
  const v = decideView({ mode: "live", gates_passed: true, live_enabled: true },
                       { mode: "live", signals: [live, demo] });
  assert.equal(v.liveAllowed, true);
  assert.deepEqual(v.signals.map((s) => s.id), ["l1"]);
  assert.equal(v.banner.kind, "live");
  assert.equal(v.hidden.other, 1);
});

test("paper mode shows no live signals", () => {
  const v = decideView({ mode: "paper", gates_passed: false, live_enabled: false },
                       { mode: "paper", signals: [live, { id: "p1", mode: "paper" }] });
  assert.equal(v.liveAllowed, false);
  assert.deepEqual(v.signals.map((s) => s.id), ["p1"]);
  assert.equal(v.banner.kind, "paper");
});

test("unknown mode shows nothing", () => {
  const v = decideView({}, { signals: [live, demo, { id: "x", mode: "weird" }] });
  assert.equal(v.signals.length, 0);
  assert.equal(v.banner.kind, "unknown");
});

test("a signal without its own mode inherits the file mode", () => {
  const v = decideView({ mode: "live", gates_passed: true, live_enabled: true },
                       { mode: "live", signals: [{ id: "l2", symbol: "ETHUSDT" }] });
  assert.deepEqual(v.signals.map((s) => s.id), ["l2"]);
});

test("string 'true' is not accepted as a boolean pass", () => {
  const v = decideView({ mode: "live", gates_passed: "true", live_enabled: true },
                       { mode: "live", signals: [live] });
  assert.equal(v.liveAllowed, false);
  assert.equal(v.signals.length, 0);
});
