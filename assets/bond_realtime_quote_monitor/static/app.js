const state = {
  payload: null,
  group: "全部",
  search: "",
  quotedOnly: false,
  sortKey: "broker_bid_yield",
  sortDirection: "asc",
  refreshTimer: null,
  refreshing: false,
};

const $ = (id) => document.getElementById(id);

const escapeHtml = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");

const fmt = (value, digits = 4) => {
  const num = Number(value);
  if (!Number.isFinite(num)) return "--";
  return num.toFixed(digits);
};

const fmtVol = (value) => {
  const num = Number(value);
  if (!Number.isFinite(num)) return "--";
  return Math.round(num).toLocaleString("zh-CN");
};

const groupRank = (group) => {
  const order = { 国债: 1, 国开债: 2, 地方债: 3 };
  return order[group] || 99;
};

async function fetchDashboard() {
  const response = await fetch("/api/dashboard", { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  state.payload = await response.json();
  render();
}

async function triggerRefresh() {
  if (state.refreshing) return;
  state.refreshing = true;
  $("refreshButton").disabled = true;
  try {
    await fetch("/api/refresh", { method: "POST" });
    await waitForRefresh();
  } finally {
    $("refreshButton").disabled = false;
    state.refreshing = false;
  }
}

async function waitForRefresh(maxAttempts = 90) {
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, attempt < 2 ? 500 : 1000));
    await fetchDashboard().catch(() => {});
    const status = state.payload?.status?.status;
    if (status && status !== "running" && status !== "idle") return;
  }
}

function renderStatus(payload) {
  const status = payload.status || {};
  $("statusDot").className = `status-dot ${status.status === "ok" ? "ok" : status.status === "error" ? "error" : "running"}`;
  $("statusText").textContent = status.last_error || status.message || "--";
  $("clockText").textContent = payload.generated_at || "--";
  $("accountName").textContent = payload.account || "DM API Account";
  $("tableMeta").textContent = `${payload.api_path || ""} / ${payload.workbook_path || ""}`;
}

function renderSummary(payload) {
  const rows = payload.rows || [];
  const quoted = rows.filter((row) => row.has_quote).length;
  const bidCount = rows.filter((row) => row.broker_bid_yield !== null || row.broker_bid_net_price !== null).length;
  const ofrCount = rows.filter((row) => row.broker_ofr_yield !== null || row.broker_ofr_net_price !== null).length;
  const cards = [
    ["监控债券", rows.length, "来自 Excel：新债券代码"],
    ["有经纪商报价", quoted, rows.length ? `${((quoted / rows.length) * 100).toFixed(1)}% 覆盖率` : "--"],
    ["有报买", bidCount, "broker bid"],
    ["有报卖", ofrCount, "broker offer"],
  ];
  $("summaryGrid").innerHTML = cards
    .map(
      ([label, value, sub]) => `
        <article class="summary-card">
          <span>${escapeHtml(label)}</span>
          <strong>${escapeHtml(value)}</strong>
          <small>${escapeHtml(sub)}</small>
        </article>
      `,
    )
    .join("");
}

function renderGroupTabs(payload) {
  const groups = payload.groups || [];
  const total = (payload.rows || []).length;
  const quoted = (payload.rows || []).filter((row) => row.has_quote).length;
  const tabs = [{ group: "全部", total, quoted }, ...groups];
  if (!tabs.some((item) => item.group === state.group)) state.group = "全部";
  $("groupTabs").innerHTML = tabs
    .map(
      (item) => `
        <button class="${item.group === state.group ? "active" : ""}" data-group="${escapeHtml(item.group)}">
          <span>${escapeHtml(item.group)}</span>
          <strong>${item.quoted}/${item.total}</strong>
        </button>
      `,
    )
    .join("");
}

function filteredRows() {
  const payload = state.payload || {};
  const query = state.search.trim().toLowerCase();
  return (payload.rows || [])
    .filter((row) => state.group === "全部" || row.bond_group === state.group)
    .filter((row) => !state.quotedOnly || row.has_quote)
    .filter((row) => {
      if (!query) return true;
      return [row.security_id, row.sec_short_name, row.issuer_full_name, row.bond_group].some((item) =>
        String(item || "").toLowerCase().includes(query),
      );
    })
    .sort((left, right) => compareRows(left, right, state.sortKey, state.sortDirection));
}

function compareRows(left, right, key, direction) {
  const multiplier = direction === "asc" ? 1 : -1;
  if (key === "bond_group") {
    return (groupRank(left.bond_group) - groupRank(right.bond_group) || String(left.security_id).localeCompare(String(right.security_id))) * multiplier;
  }
  if (key === "security_id") {
    return String(left.security_id).localeCompare(String(right.security_id)) * multiplier;
  }
  const leftValue = Number(left[key]);
  const rightValue = Number(right[key]);
  const leftMissing = !Number.isFinite(leftValue);
  const rightMissing = !Number.isFinite(rightValue);
  if (leftMissing && rightMissing) return String(left.security_id).localeCompare(String(right.security_id));
  if (leftMissing) return 1;
  if (rightMissing) return -1;
  return (leftValue - rightValue) * multiplier;
}

function renderTable() {
  const rows = filteredRows();
  $("visibleCount").textContent = `${rows.length} 条`;
  if (!rows.length) {
    $("quoteBody").innerHTML = `<tr><td colspan="10" class="empty">当前条件下暂无数据</td></tr>`;
    return;
  }
  $("quoteBody").innerHTML = rows
    .slice(0, 600)
    .map(
      (row) => `
        <tr class="${row.has_quote ? "" : "muted-row"}">
          <td><span class="group-tag group-${escapeHtml(row.bond_group)}">${escapeHtml(row.bond_group || "未分类")}</span></td>
          <td>
            <div class="bond-name">${escapeHtml(row.sec_short_name || row.security_id)}</div>
            <div class="bond-code">${escapeHtml(row.security_id)} / ${escapeHtml(row.issuer_full_name)}</div>
          </td>
          <td>${escapeHtml(row.remaining_tenor || "--")}</td>
          <td class="num">${fmt(row.broker_bid_yield, 4)}</td>
          <td class="num">${fmt(row.broker_ofr_yield, 4)}</td>
          <td class="num">${fmt(row.broker_bid_yield_sub_ofr, 4)}</td>
          <td class="num">${fmt(row.broker_bid_net_price, 4)}</td>
          <td class="num">${fmt(row.broker_ofr_net_price, 4)}</td>
          <td class="num">${fmtVol(row.broker_bid_volume_value)} / ${fmtVol(row.broker_ofr_volume_value)}</td>
          <td>${escapeHtml(row.broker_issue_time || "--")}</td>
        </tr>
      `,
    )
    .join("");
}

function render() {
  const payload = state.payload;
  renderStatus(payload);
  renderSummary(payload);
  renderGroupTabs(payload);
  renderTable();
}

$("refreshButton").addEventListener("click", triggerRefresh);
$("searchInput").addEventListener("input", (event) => {
  state.search = event.target.value;
  renderTable();
});
$("quotedOnly").addEventListener("change", (event) => {
  state.quotedOnly = event.target.checked;
  renderTable();
});
$("sortSelect").addEventListener("change", (event) => {
  state.sortKey = event.target.value;
  renderTable();
});
$("sortDirection").addEventListener("click", () => {
  state.sortDirection = state.sortDirection === "asc" ? "desc" : "asc";
  $("sortDirection").dataset.direction = state.sortDirection;
  $("sortDirection").textContent = state.sortDirection === "asc" ? "升序" : "降序";
  renderTable();
});
$("refreshInterval").addEventListener("change", (event) => {
  const interval = Number(event.target.value);
  if (state.refreshTimer) {
    clearInterval(state.refreshTimer);
    state.refreshTimer = null;
  }
  if (Number.isFinite(interval) && interval > 0) {
    state.refreshTimer = setInterval(triggerRefresh, interval);
  }
});
$("groupTabs").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-group]");
  if (!button) return;
  state.group = button.dataset.group;
  renderGroupTabs(state.payload);
  renderTable();
});

async function initialLoad() {
  try {
    await fetchDashboard();
    await triggerRefresh();
  } catch (error) {
    $("statusText").textContent = `连接失败: ${error.message}`;
    $("statusDot").className = "status-dot error";
  }
}

initialLoad();
