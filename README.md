# WAL 段实验室 · walseg

## 所属领域

- **领域**：系统与存储
- **子方向**：畸形字节流对抗编解码
- **场景**：数据库 WAL 段文件（512 字节定长页、TLV 变长记录、页脚 CRC）

## 一键起栈

```bash
docker compose up -d --build
```

浏览器访问 `http://127.0.0.1:15418/`。

环境变量：`WALSEG_DB` 默认 `data/walseg.sqlite`（容器内为 `/data/walseg.sqlite`）。

## 开发自检

```bash
set PYTHONPATH=backend
set WALSEG_DB=data/walseg.sqlite
set WALSEG_FIXTURES=fixtures
uvicorn walseg.app:app --port 15411
pytest -q
python scripts/count_loc.py
```

## 登录

- 账号：`walseg01`
- 密码：`walseg01`

## 主链路

段卷列表 → 字节投喂 → TLV 解码预览 → 回放日志册。页级畸形由编解码层拒收或隔离，正式段与隔离廊分册记账。

## walseg-08 · 载荷中段零字节空洞（WS-HOL-08）

- **编号**：walseg-08（切口 08 · 页型 `0xa8` · slug `payload_hole`）；**复现样本**：`fixtures/samples/WS-HOL-08.bin`（3 页：P0 合规 / P1 载荷中段 8 连零空洞且页脚 CRC 合法 / P2 合规），坐标与期望账见 `fixtures/samples/WS-HOL-08.manifest.json`。
- **拍板口径（单选，不再改口）：路径乙 `B_isolate_corridor`**。带洞页在页编解码闸口判 `PAYLOAD_HOLE`（精确到页内偏移/长度/记录指纹），整页剥离进隔离廊 `quarantine_rows` 并写入指纹去重裁决账 `hole_claims`（同指纹并发递交 `claim_count` 累加、只保留一条裁决）；同批 2 个密实合规页照常写成 1 行正式段（`page_count=2`，空洞仅作 `hole_page_count=1` 备忘）；填洞草稿区 `hole_draft_rows` 对空洞保持 **零增**。不存在甲/乙切换开关。
- **三面收口**：载荷连续面（`/api/decode/preview` 返回 `PAYLOAD_HOLE` + 空洞细节，解码页红色告警）、正式段卷（`/api/volumes/{key}/segments` 只计合规页）、填洞草稿区（`/api/hole-ledger/{key}` 的 `draft_count=0`），另加隔离廊与看板计数交叉核对。
- **并发防线**：段卷级写锁 + SQLite `UNIQUE(volume_id,fingerprint)` + `busy_timeout`；8 通道并发递交同一 WS-HOL-08 时裁决唯一、`claim_count=8`、7→… 不出现两边升格。
- **稳态**：`scripts/ws_hol_08_stress.py` 持续投喂空洞风暴并核对峰值 RSS（当班上限 `STRESS_MEM_CAP_MB=256` MiB）。最终代码全量演练 2000 串行批 + 16 线程×50 批 + 8 通道争用：2808 作业九项账实全部相符，峰值 RSS 48.3 MiB。

### 复现与验收命令

```bash
# 1) 生成/刷新规范样本
PYTHONPATH=backend python scripts/build_ws_hol_08.py
# 2) 全量测试（含三面账、HTTP/直测争用、内存上限子进程）
PYTHONPATH=backend pytest -q
# 3) 进程内端到端验收（20+ 项断言，临时库）
PYTHONPATH=backend python scripts/ws_hol_08_verify.py
# 4) 内存压测风暴
PYTHONPATH=backend python scripts/ws_hol_08_stress.py --rounds 2000
# 5) 起栈后对真实服务验收（服务端口 15418；先导出环境变量）
PYTHONPATH=backend WALSEG_DB=data/walseg.sqlite WALSEG_FIXTURES=fixtures \
  /tmp/walseg_venv/bin/python -m uvicorn walseg.app:app --host 127.0.0.1 --port 15418
# 另开终端：
python scripts/ws_hol_08_verify.py --base-url http://127.0.0.1:15418
python scripts/ws_hol_08_stress.py --http http://127.0.0.1:15418 --http-requests 300
```

环境变量：`WALSEG_DB`（默认 `data/walseg.sqlite`）、`WALSEG_FIXTURES`（默认 `fixtures`）、`WALSEG_HOLE_MIN_RUN`（空洞零游程阈值，默认 2，仅实验阈值，不改乙口径）。

专用核对卷：`VOL-WSHOL-08`（种子已内置）。登录 `walseg01 / walseg01`，页面导航固定为 **段卷 / 投喂 / 日志 / 解码** 四个可见页 + 值班登录；段卷页内嵌段账、配额看板、隔离廊与 walseg-08 三面账面板；投喂/解码页均有「载入 WS-HOL-08」一键按钮（样本只读挂载在 `/samples/`）。

> 注：本仓库工作区已含一份在本机 `http://127.0.0.1:15418/` 运行并完成 WS-HOL-08 落账的演示库 `data/walseg.sqlite`（`data/` 已 gitignore）；Docker 一键栈仍为 `docker compose up -d --build`，访问 `http://127.0.0.1:15418/`（compose 把容器 15411 映射到宿主 15418）。
