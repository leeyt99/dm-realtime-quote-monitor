# Realtime Quote Monitor Reference

## Source Pattern

This skill is standardized from the bundled app template:

```text
assets/bond_realtime_quote_monitor
```

The app reads a user-provided bond universe workbook:

```text
/path/to/新债券代码.xlsx
```

## Excel Bond Universe

- Preferred workbook name: `新债券代码.xlsx`
- Preferred sheet: `债券代码`; fallback: active sheet.
- Header row: row 1.
- Required columns:
  - `国债代码` -> group `国债`
  - `国开代码` -> group `国开债`
  - `地方债` -> group `地方债`
- One non-empty code equals one security ID.
- Duplicates are removed while preserving first-seen group order.

If the user uploads or pastes a plain list of bond codes, create this workbook for them and place each code into the appropriate group column when the group is known. If the group is unknown, ask the user to confirm the group or place the code into the closest agreed column.

## DM API

- Endpoint: `/dm-quant-func-service/api/v1/bond/market-data/realtime-quote`
- Function: bond realtime latest quote for the current day.
- Standard request payload:

```json
{
  "security_id_list": ["260002.IB", "250220.IB"],
  "field_names": [
    "security_id",
    "sec_short_name",
    "issue_date",
    "remaining_tenor",
    "coupon_rate",
    "issuer_full_name",
    "broker_issue_time",
    "broker_bid_yield",
    "broker_bid_net_price",
    "broker_bid_volume_value",
    "broker_ofr_yield",
    "broker_ofr_net_price",
    "broker_ofr_volume_value",
    "broker_bid_net_price_sub_ofr",
    "broker_bid_yield_sub_ofr"
  ]
}
```

Batch security IDs in groups of 200.

## Credentials

Read credentials in this order:

1. CLI args `--app-key` / `--app-secret`
2. Env vars `DM_APP_KEY` / `DM_APP_SECRET`
3. Compatible env vars `INNO_APP_KEY` / `INNO_APP_SECRET` / `INNO_SM4_KEY`
4. App-local `credentials.local.json`

Never commit or bundle live credentials into a skill asset.

## Backend Behavior

Backend responsibilities:

1. Read Excel bond universe.
2. Call DM realtime quote endpoint in batches.
3. Normalize DM response keys from camelCase to snake_case when needed.
4. Merge quote data with Excel group labels.
5. Compute:
   - `has_quote`
   - group coverage summary
   - rating summary placeholder if no ratings are provided
6. Serve:
   - `GET /api/health`
   - `GET /api/dashboard`
   - `POST /api/refresh`
   - static frontend files.

Standard refresh mode is `page_open_once`: the frontend triggers one refresh on initial page load, then users refresh manually.

When the user confirms a refresh frequency, use the visible browser control:

- manual
- 1 minute
- 5 minutes
- 10 minutes

Do not add hidden polling. Every automatic interval consumes one DM realtime quote request per 200 bonds.

## Frontend Behavior

The dashboard should include:

- top status strip: DM account, refresh time, API status, manual refresh button
- KPI cards: monitored bonds, quoted bonds, bid count, offer count
- group tabs: all, government bonds, CDB bonds, local government bonds
- controls:
  - search by code, short name, issuer
  - quoted-only toggle
  - sort select
  - ascending/descending toggle
  - refresh interval select: manual, 1 minute, 5 minutes, 10 minutes
- quote table:
  - group
  - bond name/code/issuer
  - remaining tenor
  - bid yield
  - offer yield
  - yield spread
  - bid net price
  - offer net price
  - bid/offer volume
  - quote time

## Troubleshooting

- Missing `openpyxl`: install `openpyxl` or run in an environment that already has it.
- Missing DM client: install the DM wheel, add the wheel to `sys.path`, or use the existing `$dm-fixed-income-api` skill assets if present.
- Missing workbook: pass `--workbook /abs/path/to/新债券代码.xlsx`.
- Port occupied: pass `--port 8811` or stop the old server with `stop_background.sh`.
- API refresh fails but page loads: inspect `server.log`, `/api/dashboard.status.last_error`, and credential fields.
- Blank table after refresh: check Excel sheet/columns, security ID format, and whether DM returned quotes for the current day.
