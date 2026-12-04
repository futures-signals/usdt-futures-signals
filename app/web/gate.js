(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.SignalGate = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  function norm(v) {
    return String(v == null ? "" : v).trim().toLowerCase();
  }

  // The double lock: the engine writes mode, and the app refuses to show any live signal
  // unless status says mode=live AND gates_passed=true AND live_enabled=true.
  function decideView(status, signals) {
    var st = status || {};
    var mode = norm(st.mode) || "unknown";
    var gatesPassed = st.gates_passed === true;
    var liveEnabled = st.live_enabled === true;
    var liveAllowed = mode === "live" && gatesPassed && liveEnabled;
    var list = signals && Array.isArray(signals.signals) ? signals.signals : [];
    var listMode = norm(signals && signals.mode);
    var shown = [];
    var hidden = { live: 0, other: 0 };
    var i, s, m;
    for (i = 0; i < list.length; i++) {
      s = list[i] || {};
      m = norm(s.mode) || listMode || mode;
      if (m === "live") {
        if (liveAllowed) shown.push(s);
        else hidden.live++;
      } else if (m === mode && (mode === "demo" || mode === "paper")) {
        // demo and paper signals are shown only while the engine itself is in that mode;
        // an unknown or inconsistent status fails closed and shows nothing.
        if (liveAllowed) hidden.other++;
        else shown.push(s);
      } else {
        hidden.other++;
      }
    }
    var banner;
    if (liveAllowed) {
      banner = { kind: "live", badge: "حقيقي", text: "إشارات حقيقية بعد اجتياز البوابات" };
    } else if (mode === "demo") {
      banner = { kind: "demo", badge: "تجريبي", text: "نسخة تجريبية: كل الإشارات وهمية وليست توصيات" };
    } else if (mode === "live") {
      // the engine says live, but the lock is not open: show nothing, and say why
      banner = { kind: "locked", badge: "مقفل", text: "الإشارات الحقيقية مقفلة: البوابات لم تُجتز بعد" };
    } else if (mode === "paper") {
      banner = { kind: "paper", badge: "ورقي", text: "تداول ورقي: لا إشارات حقيقية قبل اجتياز البوابات" };
    } else {
      banner = { kind: "unknown", badge: "غير معروف", text: "لا توجد بيانات تشغيل صالحة" };
    }
    return {
      mode: mode,
      liveAllowed: liveAllowed,
      gatesPassed: gatesPassed,
      liveEnabled: liveEnabled,
      banner: banner,
      signals: shown,
      hidden: hidden,
      isDemo: mode === "demo"
    };
  }

  return { decideView: decideView };
});
