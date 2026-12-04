# إشارة — demo shell

A thin Arabic-only viewer. It renders what the engine publishes; it never computes a signal, never
places an order, and never asks for exchange keys.

Status: **demo only.** Every signal in this build is fabricated and labelled `تجريبي`. No real-data
backtest has been run, so no number here comes from a run.

## Screens

- **الإشارات** — status banner, signal cards (entry zone, stop, targets in R, regime, expiry).
- **الورقي** — paper-trading phase state. Starts only after every pre-registered gate passes.
- **الإثبات** — the pre-registered gate table. Every value shows `—` and `لم تُشغّل` until a real run exists.
- **حول** — what the app is, version, mode, gate state.

Manual refresh only (the `تحديث` button). No polling, no background requests.

## Data contract

The app reads two files from `CONFIG.dataBase` (`app/web/app.js`): `status.json` and `signals.json`.
The engine writes the same two files. If the fetch fails, the demo build falls back to the bundled
`demo/demo-data.js` (generated from the two JSONs by `app/tools/bundle-demo.mjs`).

`status.json`

| field | meaning |
|---|---|
| `schema` | contract version, currently `1` |
| `mode` | `demo` \| `paper` \| `live`. Written by the engine. |
| `gates_passed` | boolean. True only after every gate in PREREG section 10 passes on a real run. |
| `live_enabled` | boolean. The engine's own switch for live signals. |
| `engine_version` | code tag, e.g. `prereg-v1.5-code` |
| `generated_at` | ISO-8601 UTC of the last engine write |
| `paper` | `{active, trades, weeks, label}` |
| `proof` | `{backtest_run, label, gates: [{key, name, value, status}]}` |

`signals.json`

| field | meaning |
|---|---|
| `schema` | contract version |
| `mode` | mode of the whole file |
| `signals[]` | list of signals |
| `signals[].mode` | mode of this signal; a signal without one inherits the file mode |
| `signals[].symbol` | e.g. `BTCUSDT` |
| `signals[].side` | `long` \| `short` |
| `signals[].regime` | `TREND_UP` \| `TREND_DOWN` \| `RANGE` \| `NO_TRADE` |
| `signals[].entry_low`, `entry_high` | entry zone |
| `signals[].stop` | stop price |
| `signals[].targets[]` | `{r, price}`; `r` is the multiple of the stop distance |
| `signals[].created_at`, `expires_at` | ISO-8601 UTC |

## The double lock

`app/web/gate.js` decides what reaches the screen, and it fails closed:

- a live signal is rendered only when `mode === "live"` **and** `gates_passed === true` **and**
  `live_enabled === true`, and the signal itself is `mode: "live"`;
- `mode: "live"` with the lock not open shows the `مقفل` banner and **no signals**;
- `mode: "demo"` or `"paper"` shows only signals of that same mode, each badged;
- an unknown or inconsistent status shows nothing.

The engine-side switch and the app-side rule are separate, so one wrong flag on either side is not
enough to publish a live signal. Covered by `app/tests/gate.test.mjs` (8 cases).

## Preview

```
node app/tools/bundle-demo.mjs          # regenerate demo/demo-data.js from the two JSONs
node --test app/tests/gate.test.mjs     # the lock tests
```

Open `app/web/index.html` in a browser, or `?tab=paper|proof|about` to open a tab directly.

## Not here

- No execution, no exchange account, no API keys, no order button.
- No live data: the engine does not run in this build.
- No APK yet. `app/build/android-demo-apk.yml` is a **draft, untested** Capacitor build for GitHub
  Actions; it has never been run and must not be treated as working. Wrapping the shell into an
  installable APK is the next step.
