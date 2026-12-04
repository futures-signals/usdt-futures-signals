(function () {
  "use strict";

  // Where the engine publishes status.json and signals.json. In the demo build it is the bundled folder;
  // in the app build it is the public repo (raw) or the GitHub Release asset URL.
  var CONFIG = { dataBase: "./demo/" };

  var state = { status: null, signals: null, view: null };

  function el(id) { return document.getElementById(id); }

  function fmtNum(v, digits) {
    if (v === null || v === undefined || v === "") return "—";
    var n = Number(v);
    if (!isFinite(n)) return "—";
    return n.toLocaleString("en-US", { minimumFractionDigits: digits || 0, maximumFractionDigits: digits || 0 });
  }

  function fmtTime(iso) {
    if (!iso) return "—";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "—";
    var pad = function (x) { return String(x).padStart(2, "0"); };
    return pad(d.getDate()) + "/" + pad(d.getMonth() + 1) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }

  function labelTime(node, label, iso) {
    node.textContent = "";
    node.appendChild(document.createTextNode(label + " "));
    var t = document.createElement("span");
    t.className = "ltr";
    t.textContent = fmtTime(iso);
    node.appendChild(t);
  }

  function sideLabel(side) {
    return String(side).toLowerCase() === "short" ? "بيع" : "شراء";
  }

  function regimeLabel(r) {
    var m = { TREND_UP: "اتجاه صاعد", TREND_DOWN: "اتجاه هابط", RANGE: "عرضي", NO_TRADE: "لا تداول" };
    return m[String(r || "").toUpperCase()] || String(r || "—");
  }

  function signalCard(s) {
    var card = document.createElement("div");
    card.className = "card";

    var head = document.createElement("div");
    head.className = "card-head";
    var left = document.createElement("div");
    var sym = document.createElement("span");
    sym.className = "sym";
    sym.textContent = s.symbol || "—";
    var small = document.createElement("small");
    small.className = "ltr";
    small.textContent = fmtTime(s.created_at);
    sym.appendChild(small);
    left.appendChild(sym);
    head.appendChild(left);

    var right = document.createElement("div");
    right.style.display = "flex";
    right.style.gap = "8px";
    right.style.alignItems = "center";
    if (s.mode === "demo") {
      var b = document.createElement("span");
      b.className = "demo-badge";
      b.textContent = "تجريبي";
      right.appendChild(b);
    }
    var sd = document.createElement("span");
    sd.className = "side " + (String(s.side).toLowerCase() === "short" ? "short" : "long");
    sd.textContent = sideLabel(s.side);
    right.appendChild(sd);
    head.appendChild(right);
    card.appendChild(head);

    var grid = document.createElement("div");
    grid.className = "grid";
    var cells = [
      ["منطقة الدخول", fmtNum(s.entry_low, 1) + " – " + fmtNum(s.entry_high, 1), ""],
      ["وقف الخسارة", fmtNum(s.stop, 1), "stop"]
    ];
    (s.targets || []).slice(0, 2).forEach(function (t, i) {
      cells.push(["الهدف " + (i + 1) + " (" + fmtNum(t.r, 1) + "R)", fmtNum(t.price, 1), i === 0 ? "t1" : "t2"]);
    });
    cells.forEach(function (c) {
      var cell = document.createElement("div");
      cell.className = "cell " + c[2];
      var k = document.createElement("span");
      k.className = "k";
      k.textContent = c[0];
      var v = document.createElement("span");
      v.className = "v";
      v.textContent = c[1];
      cell.appendChild(k);
      cell.appendChild(v);
      grid.appendChild(cell);
    });
    card.appendChild(grid);

    var row = document.createElement("div");
    row.className = "row";
    var rg = document.createElement("span");
    rg.className = "regime";
    rg.textContent = regimeLabel(s.regime);
    var exp = document.createElement("span");
    exp.appendChild(document.createTextNode("صالح حتى "));
    var expT = document.createElement("span");
    expT.className = "ltr";
    expT.textContent = fmtTime(s.expires_at);
    exp.appendChild(expT);
    row.appendChild(rg);
    row.appendChild(exp);
    card.appendChild(row);
    return card;
  }

  function render() {
    var v = state.view;
    if (!v) return;

    el("modePill").textContent = v.banner.badge;
    var banner = el("banner");
    banner.className = "banner " + v.banner.kind;
    el("bannerBadge").textContent = v.banner.badge;
    el("bannerText").textContent = v.banner.text;

    var st = state.status || {};
    labelTime(el("updatedAt"), "آخر تحديث:", st.generated_at);
    el("engineVersion").textContent = st.engine_version || "—";

    var list = el("signalsList");
    list.innerHTML = "";
    if (!v.signals.length) {
      var empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = v.liveAllowed ? "لا توجد إشارات الآن" : "لا توجد إشارات للعرض في هذا الوضع";
      list.appendChild(empty);
    } else {
      v.signals.forEach(function (s) { list.appendChild(signalCard(s)); });
    }

    var paper = st.paper || {};
    var pc = el("paperCard");
    pc.innerHTML = "";
    var rows = [
      ["الحالة", paper.label || (paper.active ? "نشط" : "لم يبدأ")],
      ["الصفقات الورقية", fmtNum(paper.trades || 0)],
      ["الأسابيع", fmtNum(paper.weeks || 0)],
      ["إشارات حقيقية", v.liveAllowed ? "مسموحة" : "ممنوعة قبل البوابات"]
    ];
    rows.forEach(function (r) {
      var d = document.createElement("div");
      d.className = "row";
      d.style.marginTop = "6px";
      var a = document.createElement("span");
      a.textContent = r[0];
      var b = document.createElement("span");
      b.style.color = "var(--text)";
      b.textContent = r[1];
      d.appendChild(a);
      d.appendChild(b);
      pc.appendChild(d);
    });

    var tb = el("gatesBody");
    tb.innerHTML = "";
    var proof = st.proof || {};
    (proof.gates || []).forEach(function (g) {
      var tr = document.createElement("tr");
      var td1 = document.createElement("td");
      td1.textContent = g.name;
      var td2 = document.createElement("td");
      td2.className = "v";
      td2.textContent = g.value === null || g.value === undefined ? "—" : String(g.value);
      var td3 = document.createElement("td");
      td3.style.textAlign = "end";
      var badge = document.createElement("span");
      badge.className = "badge-notrun";
      badge.textContent = g.status === "not_run" ? "لم تُشغّل" : String(g.status);
      td3.appendChild(badge);
      tr.appendChild(td1);
      tr.appendChild(td2);
      tr.appendChild(td3);
      tb.appendChild(tr);
    });
    el("proofNote").textContent = proof.label || "—";

    el("aboutVersion").textContent = st.engine_version || "—";
    el("aboutMode").textContent = v.banner.badge;
    el("aboutGates").textContent = v.gatesPassed ? "مجتازة" : "غير مجتازة";
  }

  function apply(status, signals) {
    state.status = status || {};
    state.signals = signals || {};
    state.view = window.SignalGate.decideView(state.status, state.signals);
    render();
  }

  function fallback() {
    if (window.DEMO_DATA && window.DEMO_DATA.status) return window.DEMO_DATA;
    return { status: { mode: "unknown" }, signals: { mode: "unknown", signals: [] } };
  }

  function getJSON(url) {
    return fetch(url, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    });
  }

  function load() {
    var base = CONFIG.dataBase;
    return Promise.all([getJSON(base + "status.json"), getJSON(base + "signals.json")])
      .then(function (res) { apply(res[0], res[1]); })
      .catch(function () { var d = fallback(); apply(d.status, d.signals); });
  }

  function selectTab(name) {
    ["signals", "paper", "proof", "about"].forEach(function (t) {
      var sec = el("tab-" + t);
      if (sec) sec.hidden = t !== name;
    });
    var buttons = document.querySelectorAll("nav.tabs button");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute("aria-selected", buttons[i].getAttribute("data-tab") === name ? "true" : "false");
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var buttons = document.querySelectorAll("nav.tabs button");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].addEventListener("click", function (e) { selectTab(e.currentTarget.getAttribute("data-tab")); });
    }
    el("refreshBtn").addEventListener("click", function () {
      el("updatedAt").textContent = "جارٍ التحديث…";
      load();
    });
    // ?tab=proof etc. opens a tab directly (used by the screenshot check and by deep links)
    var q = (location.search.match(/[?&]tab=([a-z]+)/) || [])[1];
    if (q && ["signals", "paper", "proof", "about"].indexOf(q) >= 0) selectTab(q);
    load();
  });
})();
