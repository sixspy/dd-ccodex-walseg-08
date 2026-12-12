window.WalsegDecodeBench = {
  name: "WalsegDecodeBench",
  props: { faults: Array },
  data() { return { pages: [], busy: false, loadingSample: false, sampleHint: "" }; },
  methods: {
    async preview() {
      const file = this.$refs.sample.files[0];
      if (!file) { this.sampleHint = "请先选择样本文件，或点“载入 WS-HOL-08 样本”"; return; }
      const fd = new FormData(); fd.append("file", file);
      this.busy = true;
      this.sampleHint = "";
      try {
        const res = await fetch("/api/decode/preview", { method: "POST", body: fd, credentials: "include" });
        const data = await res.json();
        this.pages = data.pages || [];
      } finally { this.busy = false; }
    },
    async loadHolSample() {
      this.loadingSample = true;
      this.sampleHint = "正在从 /samples 载入 WS-HOL-08 …";
      try {
        const res = await fetch("/samples/WS-HOL-08.bin", { credentials: "same-origin" });
        if (!res.ok) throw new Error("样本缺失 " + res.status);
        const blob = await res.blob();
        const file = new File([blob], "WS-HOL-08.bin", { type: "application/octet-stream" });
        const dt = new DataTransfer();
        dt.items.add(file);
        this.$refs.sample.files = dt.files;
        this.sampleHint = "已载入 WS-HOL-08（3 页：P0 合规 / P1 中段空洞 / P2 合规），点击“扫页预览”。";
      } catch (e) {
        this.sampleHint = "载入失败：" + e.message + "（可先运行 python scripts/build_ws_hol_08.py）";
      } finally { this.loadingSample = false; }
    },
    holeList(p) { return (p.details && p.details.holes) || []; },
    shortFp(fp) { return fp ? String(fp).slice(0, 12) + "…" : ""; },
  },
  template: `
  <section class="panel">
    <h2>解码预览与页型故障表</h2>
    <div class="form-row">
      <label>样本页文件<input type="file" ref="sample"/></label>
      <button class="btn" :disabled="busy" @click="preview">扫页预览</button>
      <button class="btn btn-ghost" :disabled="loadingSample" @click="loadHolSample">载入 WS-HOL-08 样本</button>
    </div>
    <p v-if="sampleHint" class="muted">{{ sampleHint }}</p>
    <div class="grid-two">
      <div>
        <h3 class="muted">扫页结果（载荷连续面）</h3>
        <div v-for="p in pages" :key="p.index" class="theme-line-2 scan-row" style="margin-bottom:8px">
          <div>
            <span :class="p.ok ? 'tag-ok' : 'tag-bad'">#{{ p.index }}</span>
            <span v-if="p.ok"> LSN {{ p.lsn }} · 记录 {{ p.records.length }}</span>
            <span v-else> {{ p.error_code }}</span>
          </div>
          <div v-if="!p.ok && p.error_code === 'PAYLOAD_HOLE'" class="hole-detail">
            <div class="hole-alert">载荷中段零字节空洞 · 已拦截，不得整条升入正式段卷</div>
            <div v-for="h in holeList(p)" :key="h.fingerprint" class="muted">
              记录@{{ h.record_offset }} rtype=0x{{ Number(h.rtype).toString(16).padStart(2,'0') }} ·
              页内偏移 @{{ h.page_offset }} 起 {{ h.length }} 字节零空洞 ·
              指纹 <code :title="h.fingerprint">{{ shortFp(h.fingerprint) }}</code>
            </div>
          </div>
          <div v-if="p.ok" class="record-list">
            <div v-for="(r, i) in p.records" :key="i" class="record-line">
              <code>@{{ r.offset }} 0x{{ Number(r.rtype).toString(16).padStart(2,'0') }} {{ r.rtype_name }} len={{ r.length }}</code>
              <span :class="r.continuity === 'hole' ? 'tag-bad' : 'tag-ok'">
                {{ r.continuity === 'hole' ? '载荷含空洞' : '载荷密实' }}
              </span>
              <span class="muted" v-if="r.interior_zero_runs && r.interior_zero_runs.length">
                中段零游程 {{ r.interior_zero_runs.map(z => z.length).join('/') }}
              </span>
            </div>
          </div>
        </div>
        <p v-if="!pages.length" class="muted">尚未扫页。WS-HOL-08 的 P1 页 CRC 合法但载荷中段有 8 连零空洞，旧链路会误判齐套。</p>
      </div>
      <div>
        <h3 class="muted">页型故障表（接线状态实时来自登记表）</h3>
        <div class="fault-grid">
          <div v-for="f in faults" :key="f.slug" class="fault-card" :class="{ 'fault-wired': f.wired }">
            <strong>{{ f.cut_id }}. {{ f.title }}</strong><br/>
            <span class="muted">页型 0x{{ f.page_type.toString(16) }} ·
              <span :class="f.wired ? 'tag-ok' : 'muted'">{{ f.wired ? '已接（walseg-08 乙口径）' : '空桩' }}</span>
            </span>
          </div>
        </div>
      </div>
    </div>
    <p class="muted">扫页预览不上账，仅供值班对照 TLV 偏移、空洞坐标与错误码；投喂链路使用同一道空洞闸。</p>
  </section>`
};
