---
name: dm-realtime-quote-monitor
description: Build, run, customize, or troubleshoot a local DM Quant API bond realtime quote dashboard for China fixed-income trading screens. Use when Codex needs to create a browser-based monitor from an Excel bond universe, call DM `/bond/market-data/realtime-quote`, show broker bid/offer yields, net prices, volumes, quote coverage, grouped bond tabs such as government bonds/CDB/local government bonds, or manage the existing `bond_realtime_quote_monitor` app.
---

# DM Realtime Quote Monitor

Use this skill to generate or operate a local browser monitor for DM bond realtime broker quotes. The user supplies their own bond codes and chooses a refresh frequency such as manual, 1 minute, 5 minutes, or 10 minutes. The bundled app template reads an Excel bond universe, calls DM's realtime quote endpoint, and serves a static dashboard on localhost.

## Quick Start

Copy the bundled template to the user's target folder, then run it:

```bash
cp -R assets/bond_realtime_quote_monitor ./bond_realtime_quote_monitor
cd ./bond_realtime_quote_monitor
python server.py --workbook "/path/to/新债券代码.xlsx"
```

Open:

```text
http://127.0.0.1:8810
```

If the monitor already exists, prefer editing that existing app in place instead of regenerating it. Preserve `credentials.local.json` if present.

## Required Workflow

1. Confirm the bond codes to monitor. If the user uploads/pastes codes, create or update an Excel workbook with sheet `债券代码` and columns `国债代码`, `国开代码`, `地方债`.
2. Confirm refresh frequency before running the monitor: manual, 1 minute, 5 minutes, or 10 minutes.
3. Read `references/realtime-quote-monitor.md` before changing endpoint paths, Excel schema, refresh behavior, or UI fields.
4. Confirm DM credentials are available through CLI args, environment variables, or local `credentials.local.json`.
5. Start the server with `python server.py`; use another port with `--port` if 8810 is occupied.
6. In the browser, select the confirmed refresh frequency from the refresh dropdown.
7. Verify locally:
   - `GET /api/health` returns JSON.
   - `GET /api/dashboard` returns status and the Excel workbook path.
   - `POST /api/refresh` triggers one DM API refresh.
   - The browser screen renders KPI cards, group tabs, filters, sort controls, and quote rows.
8. Avoid silent background polling. Automatic refresh is allowed only after the user chooses a visible interval, because DM realtime quote calls consume API quota.

## App Contract

The generated app must provide:

- Backend: `server.py`, using `ThreadingHTTPServer`.
- Static files: `static/index.html`, `static/styles.css`, `static/app.js`.
- Local start helpers: `open_monitor.command`, `start_background.sh`, `stop_background.sh`.
- Credential example only: `credentials.local.example.json`; never bundle live `credentials.local.json`.
- API endpoints:
  - `GET /api/health`
  - `GET /api/dashboard`
  - `POST /api/refresh`
- Dashboard fields:
  - bond group, security ID, short name, issuer, remaining tenor
  - broker bid/offer yield
  - broker bid/offer net price
  - broker bid/offer volume
  - bid-offer yield spread and quote time

## Customization Rules

- For new bond groups, update both Excel parsing in `load_bond_universe()` and front-end group ranking/color display.
- For additional quote fields, add the DM field name to `QUOTE_FIELDS`, normalize camelCase to snake_case in `normalize_columns()`, then render it in `static/app.js`.
- For larger universes, keep batching at 200 securities per DM request unless the DM manual says otherwise.
- For auto-refresh, use the visible refresh interval control. Do not silently poll in the background.
- For UI changes, keep the screen dense, operational, and table-first. This is a trading/monitoring tool, not a landing page.

## Validation

Run these checks after edits:

```bash
python -m py_compile server.py
python server.py --help
python server.py --max-bonds 1
```

In a second shell:

```bash
curl http://127.0.0.1:8810/api/health
curl http://127.0.0.1:8810/api/dashboard
curl -X POST http://127.0.0.1:8810/api/refresh
```

Use Browser/Playwright when available to inspect `http://127.0.0.1:8810` across desktop and mobile widths. Confirm the table is nonblank after refresh or shows a clear error if credentials/API access fail.

## References

- `references/realtime-quote-monitor.md`: Excel schema, DM endpoint, output fields, backend/front-end behavior, and troubleshooting.
- `assets/bond_realtime_quote_monitor/`: reusable app template copied from the working desktop monitor, excluding live credentials and runtime files.
