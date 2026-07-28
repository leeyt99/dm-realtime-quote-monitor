from __future__ import annotations

import argparse
import inspect
import json
import math
import mimetypes
import os
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd

try:
    import openpyxl
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("openpyxl is required to read the bond screening workbook") from exc

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
DM_CLIENT_WHEEL_CANDIDATES = [
    APP_DIR / "dm_quant_api_client-0.2.3-py3-none-any.whl",
    Path(os.getenv("DM_QUANT_API_CLIENT_WHEEL", "")).expanduser(),
    Path(os.getenv("DM_FIXED_INCOME_API_SKILL_DIR", Path.home() / ".codex/skills/dm-fixed-income-api")).expanduser()
    / "assets/dm_quant_api_client-0.2.3-py3-none-any.whl",
    Path(os.getenv("DM_FIXED_INCOME_API_SKILL_DIR", Path.home() / ".codex/skills/dm-fixed-income-api")).expanduser()
    / "assets/dm_quant_api_client-0.2.2-py3-none-any.whl",
]
WORKBOOK_FILENAME = "新债券代码.xlsx"
DEFAULT_WORKBOOK_CANDIDATES = [
    APP_DIR / WORKBOOK_FILENAME,
    APP_DIR.parent / WORKBOOK_FILENAME,
]
CREDENTIALS_PATH = APP_DIR / "credentials.local.json"
REALTIME_QUOTE_API_PATH = "/dm-quant-func-service/api/v1/bond/market-data/realtime-quote"
ACCOUNT_NAME = os.getenv("DM_ACCOUNT_NAME", "DM API Account")

for wheel_path in DM_CLIENT_WHEEL_CANDIDATES:
    if wheel_path.exists() and str(wheel_path) not in sys.path:
        sys.path.insert(0, str(wheel_path))
        break

from dm_quant_api_client import DMQuantApiClient  # type: ignore  # noqa: E402
from dm_quant_api_client.exceptions import (  # type: ignore  # noqa: E402
    CryptoError,
    HttpStatusError,
    ResponseDecodeError,
    Sm4HttpClientError,
)

DM_API_ERRORS = (CryptoError, HttpStatusError, ResponseDecodeError, Sm4HttpClientError, ValueError, RuntimeError)

QUOTE_FIELDS = [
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
    "broker_bid_yield_sub_ofr",
]


@dataclass(frozen=True)
class RuntimeConfig:
    host: str
    port: int
    workbook_path: Path
    app_key: str
    app_secret: str
    max_bonds: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run DM bond realtime quote monitor")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8810)
    parser.add_argument("--workbook", default="")
    parser.add_argument("--max-bonds", type=int, default=0, help="0 means all bonds from the workbook")
    parser.add_argument("--app-key", default="")
    parser.add_argument("--app-secret", default="")
    return parser.parse_args()


def now_text() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def read_local_credentials() -> dict[str, str]:
    if not CREDENTIALS_PATH.exists():
        return {}
    try:
        return json.loads(CREDENTIALS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def build_config(args: argparse.Namespace) -> RuntimeConfig:
    local_creds = read_local_credentials()
    workbook_path = Path(args.workbook).expanduser() if args.workbook else resolve_default_workbook()
    return RuntimeConfig(
        host=args.host,
        port=args.port,
        workbook_path=workbook_path,
        app_key=args.app_key
        or os.getenv("DM_APP_KEY", "")
        or os.getenv("INNO_APP_KEY", "")
        or local_creds.get("app_key", "")
        or local_creds.get("appKey", ""),
        app_secret=args.app_secret
        or os.getenv("DM_APP_SECRET", "")
        or os.getenv("INNO_APP_SECRET", "")
        or os.getenv("INNO_SM4_KEY", "")
        or local_creds.get("app_secret", "")
        or local_creds.get("appSecret", "")
        or local_creds.get("sm4_key", ""),
        max_bonds=max(int(args.max_bonds), 0),
    )


def resolve_default_workbook() -> Path:
    for path in DEFAULT_WORKBOOK_CANDIDATES:
        if path.exists():
            return path
    return DEFAULT_WORKBOOK_CANDIDATES[0]


def clean_value(value: Any) -> Any:
    if hasattr(value, "item") and callable(getattr(value, "item")):
        try:
            value = value.item()
        except Exception:
            pass
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat(sep=" ", timespec="seconds")
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


def clean_json_obj(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: clean_json_obj(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_json_obj(item) for item in value]
    return clean_value(value)


def to_number(value: Any) -> float | None:
    if value in ("", None, "--"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if not math.isfinite(number) else number


def normalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        return frame.copy()
    rename_map = {
        "securityId": "security_id",
        "secShortName": "sec_short_name",
        "issueDate": "issue_date",
        "remainingTenor": "remaining_tenor",
        "couponRate": "coupon_rate",
        "issuerFullName": "issuer_full_name",
        "brokerIssueTime": "broker_issue_time",
        "brokerBidYield": "broker_bid_yield",
        "brokerBidNetPrice": "broker_bid_net_price",
        "brokerBidVolumeValue": "broker_bid_volume_value",
        "brokerOfrYield": "broker_ofr_yield",
        "brokerOfrNetPrice": "broker_ofr_net_price",
        "brokerOfrVolumeValue": "broker_ofr_volume_value",
        "brokerBidNetPriceSubOfr": "broker_bid_net_price_sub_ofr",
        "brokerBidYieldSubOfr": "broker_bid_yield_sub_ofr",
    }
    return frame.rename(columns={source: target for source, target in rename_map.items() if source in frame.columns})


def create_client(config: RuntimeConfig) -> DMQuantApiClient:
    if not config.app_key or not config.app_secret:
        raise ValueError("缺少 DM API 凭据：请设置 DM_APP_KEY / DM_APP_SECRET，或填写 credentials.local.json")
    signature = inspect.signature(DMQuantApiClient)
    params = signature.parameters
    kwargs: dict[str, Any] = {
        "app_key": config.app_key,
        "pythonic": True,
    }
    if "app_secret" in params:
        kwargs["app_secret"] = config.app_secret
    else:
        kwargs["sm4_key"] = config.app_secret
    if "base_url" in params:
        kwargs["base_url"] = os.getenv("DM_BASE_URL") or os.getenv("INNO_BASE_URL") or None
    if "timeout" in params:
        kwargs["timeout"] = 20
    return DMQuantApiClient(**kwargs)


def load_bond_universe(path: Path, max_bonds: int = 0) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"找不到债券代码 Excel：{path}")
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook["债券代码"] if "债券代码" in workbook.sheetnames else workbook.active
    headers = [cell.value for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    index = {str(name).strip(): idx for idx, name in enumerate(headers) if name}
    group_columns = [
        ("国债", "国债代码"),
        ("国开债", "国开代码"),
        ("地方债", "地方债"),
    ]
    missing = [column for _, column in group_columns if column not in index]
    if missing:
        raise KeyError(f"Excel 缺少字段：{', '.join(missing)}")

    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for group_name, column_name in group_columns:
        for row in sheet.iter_rows(min_row=2, values_only=True):
            code = row[index[column_name]]
            if not code:
                continue
            security_id = str(code).strip()
            if not security_id or security_id in seen:
                continue
            seen.add(security_id)
            rows.append(
                {
                    "security_id": security_id,
                    "sec_short_name": "",
                    "bond_group": group_name,
                    "rating": "未评级",
                    "remaining_tenor": "",
                    "issuer_full_name": "",
                }
            )
            if max_bonds and len(rows) >= max_bonds:
                return rows
    return rows


def post_realtime_quotes(client: DMQuantApiClient, security_ids: list[str]) -> pd.DataFrame:
    result = client.post_data(
        {"security_id_list": security_ids, "field_names": QUOTE_FIELDS},
        api_path=REALTIME_QUOTE_API_PATH,
        return_type="dataframe",
    )
    if result is None:
        return pd.DataFrame()
    if isinstance(result, pd.DataFrame):
        return normalize_columns(result.copy())
    return normalize_columns(pd.DataFrame(result))


def fetch_realtime_quotes(client: DMQuantApiClient, bonds: list[dict[str, Any]]) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    codes = [item["security_id"] for item in bonds]
    for start in range(0, len(codes), 200):
        batch = codes[start : start + 200]
        if batch:
            frames.append(post_realtime_quotes(client, batch))
    if not frames:
        return pd.DataFrame()
    return normalize_columns(pd.concat(frames, ignore_index=True))


def build_quote_rows(bonds: list[dict[str, Any]], quotes: pd.DataFrame) -> list[dict[str, Any]]:
    quote_map: dict[str, dict[str, Any]] = {}
    if not quotes.empty and "security_id" in quotes.columns:
        for row in quotes.to_dict("records"):
            security_id = str(row.get("security_id") or "").strip()
            if security_id:
                quote_map[security_id] = row

    rows: list[dict[str, Any]] = []
    for bond in bonds:
        quote = quote_map.get(bond["security_id"], {})
        sec_short_name = str(quote.get("sec_short_name") or bond.get("sec_short_name") or "").strip()
        remaining_tenor = str(quote.get("remaining_tenor") or bond.get("remaining_tenor") or "").strip()
        issuer_full_name = str(quote.get("issuer_full_name") or bond.get("issuer_full_name") or "").strip()
        bid_yield = to_number(quote.get("broker_bid_yield"))
        ofr_yield = to_number(quote.get("broker_ofr_yield"))
        bid_price = to_number(quote.get("broker_bid_net_price"))
        ofr_price = to_number(quote.get("broker_ofr_net_price"))
        rows.append(
            {
                **bond,
                "sec_short_name": sec_short_name,
                "remaining_tenor": remaining_tenor,
                "issuer_full_name": issuer_full_name,
                "broker_issue_time": clean_value(quote.get("broker_issue_time")),
                "broker_bid_yield": bid_yield,
                "broker_bid_net_price": bid_price,
                "broker_bid_volume_value": to_number(quote.get("broker_bid_volume_value")),
                "broker_ofr_yield": ofr_yield,
                "broker_ofr_net_price": ofr_price,
                "broker_ofr_volume_value": to_number(quote.get("broker_ofr_volume_value")),
                "broker_bid_yield_sub_ofr": to_number(quote.get("broker_bid_yield_sub_ofr"))
                if quote.get("broker_bid_yield_sub_ofr") is not None
                else (bid_yield - ofr_yield if bid_yield is not None and ofr_yield is not None else None),
                "broker_bid_net_price_sub_ofr": to_number(quote.get("broker_bid_net_price_sub_ofr"))
                if quote.get("broker_bid_net_price_sub_ofr") is not None
                else (bid_price - ofr_price if bid_price is not None and ofr_price is not None else None),
                "has_quote": bid_yield is not None or ofr_yield is not None or bid_price is not None or ofr_price is not None,
            }
        )
    return rows


def build_group_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {"国债": 1, "国开债": 2, "地方债": 3}
    summary: dict[str, dict[str, Any]] = {}
    for row in rows:
        group = row.get("bond_group") or "未分类"
        bucket = summary.setdefault(group, {"group": group, "total": 0, "quoted": 0})
        bucket["total"] += 1
        if row.get("has_quote"):
            bucket["quoted"] += 1
    return sorted(summary.values(), key=lambda item: (order.get(str(item["group"]), 99), str(item["group"])))


def build_rating_summary(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for row in rows:
        rating = row.get("rating") or "未评级"
        bucket = summary.setdefault(rating, {"rating": rating, "total": 0, "quoted": 0})
        bucket["total"] += 1
        if row.get("has_quote"):
            bucket["quoted"] += 1
    order = {"AAA": 1, "AA+": 2, "AA": 3, "AA-": 4, "A+": 5, "A": 6, "未评级": 99}
    return sorted(summary.values(), key=lambda item: (order.get(str(item["rating"]), 50), str(item["rating"])))


class QuoteBackend:
    def __init__(self, config: RuntimeConfig):
        self.config = config
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.payload: dict[str, Any] = {
            "generated_at": now_text(),
            "status": {"status": "idle", "message": "等待网页打开后刷新", "last_error": ""},
            "account": ACCOUNT_NAME,
            "rows": [],
            "ratings": [],
            "groups": [],
            "refresh_mode": "page_open_once",
            "workbook_path": str(config.workbook_path),
        }

    def start(self) -> None:
        return

    def stop(self) -> None:
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)

    def trigger_refresh(self) -> None:
        self._start_refresh_thread()

    def _start_refresh_thread(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.thread = threading.Thread(target=self.refresh_once, name="bond-quote-refresh", daemon=True)
        self.thread.start()

    def read_payload(self) -> dict[str, Any]:
        with self.lock:
            return clean_json_obj(self.payload)

    def _set_status(self, status: str, message: str, last_error: str = "") -> None:
        with self.lock:
            self.payload["status"] = {
                "status": status,
                "message": message,
                "last_error": last_error,
                "updated_at": now_text(),
            }

    def refresh_once(self) -> None:
        if not self.lock.acquire(blocking=False):
            return
        self.payload["status"] = {"status": "running", "message": "正在刷新经纪商实时报价", "last_error": "", "updated_at": now_text()}
        self.lock.release()
        try:
            bonds = load_bond_universe(self.config.workbook_path, self.config.max_bonds)
            client = create_client(self.config)
            quotes = fetch_realtime_quotes(client, bonds)
            rows = build_quote_rows(bonds, quotes)
            quoted_count = sum(1 for row in rows if row["has_quote"])
            payload = {
                "generated_at": now_text(),
                "status": {
                    "status": "ok",
                    "message": f"已刷新 {len(rows)} 只债券，{quoted_count} 只有经纪商报价",
                    "last_error": "",
                    "updated_at": now_text(),
                },
                "account": ACCOUNT_NAME,
                "rows": rows,
                "ratings": build_rating_summary(rows),
                "groups": build_group_summary(rows),
                "refresh_mode": "page_open_once",
                "workbook_path": str(self.config.workbook_path),
                "api_path": REALTIME_QUOTE_API_PATH,
            }
            with self.lock:
                self.payload = clean_json_obj(payload)
        except (*DM_API_ERRORS, FileNotFoundError, KeyError) as exc:
            self._set_status("error", "刷新失败，已保留上一轮成功数据", str(exc))
        except Exception as exc:
            self._set_status("error", "刷新失败，已保留上一轮成功数据", f"{type(exc).__name__}: {exc}")


class QuoteHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], handler: type[BaseHTTPRequestHandler], backend: QuoteBackend):
        super().__init__(address, handler)
        self.backend = backend


class RequestHandler(BaseHTTPRequestHandler):
    server: QuoteHTTPServer

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(f"[{now_text()}] {self.address_string()} {fmt % args}\n")

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_static_headers("index.html")
            return
        if parsed.path.startswith("/static/"):
            self._send_static_headers(parsed.path.removeprefix("/static/"))
            return
        if parsed.path in ("/api/dashboard", "/api/health"):
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            return
        self._send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/dashboard":
            self._send_json(self.server.backend.read_payload())
            return
        if parsed.path == "/api/health":
            self._send_json({"ok": True, "timestamp": now_text()})
            return
        if parsed.path in ("/", "/index.html"):
            self._serve_static("index.html")
            return
        if parsed.path.startswith("/static/"):
            self._serve_static(parsed.path.removeprefix("/static/"))
            return
        self._send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/refresh":
            self.server.backend.trigger_refresh()
            self._send_json({"ok": True})
            return
        self._send_error(HTTPStatus.NOT_FOUND, "Not found")

    def _serve_static(self, relative: str) -> None:
        target = self._static_target(relative)
        if target is None:
            self._send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        content = target.read_bytes()
        mime_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8" if mime_type.startswith("text/") else mime_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_static_headers(self, relative: str) -> None:
        target = self._static_target(relative)
        if target is None:
            self._send_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        mime_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8" if mime_type.startswith("text/") else mime_type)
        self.send_header("Content-Length", str(target.stat().st_size))
        self.end_headers()

    def _static_target(self, relative: str) -> Path | None:
        target = (STATIC_DIR / relative).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.exists() or target.is_dir():
            return None
        return target

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        content = json.dumps(clean_json_obj(payload), ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_error(self, status: HTTPStatus, message: str) -> None:
        self._send_json({"error": message}, status=status)


def main() -> int:
    config = build_config(parse_args())
    backend = QuoteBackend(config)
    backend.start()
    server = QuoteHTTPServer((config.host, config.port), RequestHandler, backend)
    print(f"Bond realtime quote monitor: http://{config.host}:{config.port}")
    print(f"Workbook: {config.workbook_path}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        backend.stop()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
