# 债券实时经纪商报价监控屏

本地实时报价监控屏，读取 `新债券代码.xlsx`，按国债、国开债、地方债三个板块展示债券经纪商报买价和报卖价。

## 启动

```bash
cd "bond_realtime_quote_monitor"
python server.py
```

打开：

```text
http://127.0.0.1:8810
```

也可以双击：

```text
open_monitor.command
```

## 数据源

债券清单来自：

```text
/path/to/新债券代码.xlsx
```

读取优先级：

1. 本目录 `bond_realtime_quote_monitor/新债券代码.xlsx`
2. 上一级目录 `新债券代码.xlsx`
3. 命令行参数 `--workbook /path/to/新债券代码.xlsx`

使用 sheet：

```text
债券代码
```

读取字段：

- 国债代码
- 国开代码
- 地方债

## DM API

使用 DM PythonAPI 用户手册 V2.1 第三个函数：

```text
/dm-quant-func-service/api/v1/bond/market-data/realtime-quote
```

监控屏只使用经纪商最新最优报价字段：

- `broker_bid_yield`
- `broker_bid_net_price`
- `broker_bid_volume_value`
- `broker_ofr_yield`
- `broker_ofr_net_price`
- `broker_ofr_volume_value`
- `broker_issue_time`

DM 接口单次最多 200 只债券，服务端会自动分批请求。

## 功能

- 按债券板块分类：国债、国开债、地方债。
- 支持按板块切换。
- 支持只看有经纪商报价的债券。
- 支持搜索债券代码、债券简称、发行人。
- 支持排序：报买收益率、报卖收益率、报买净价、报卖净价、收益率价差、债券板块、债券代码。
- 打开网页时刷新一次数据。
- 页面右上角刷新按钮会手动触发一次刷新。
- 页面右上角可选择自动刷新频率：手动、1分钟、5分钟、10分钟。
- 当前债券池 46 只，DM 实时报价接口单次最多 200 只，完整刷新 1 次 API 请求。
- 如果服务已经开着，浏览器重新打开或刷新该网址会触发一次 DM 数据刷新。
- 自动刷新会消耗 DM API 调用额度，请按实际监控需求选择频率。

## 凭据

凭据读取顺序：

1. 命令行参数 `--app-key` / `--app-secret`
2. 环境变量 `DM_APP_KEY` / `DM_APP_SECRET`
3. 兼容环境变量 `INNO_APP_KEY` / `INNO_SM4_KEY`
4. 本目录 `credentials.local.json`

`credentials.local.json` 仅本地使用。
