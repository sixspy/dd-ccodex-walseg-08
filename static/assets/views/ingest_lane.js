window.WalsegIngestLane = {
  name: "WalsegIngestLane",
  props: { volumes: Array, selectedVol: String, lastJob: Object },
  emits: ["ingested"],
  data() {
    return { sourceName: "", strictCrc: true, busy: false, message: "", outcome: null, loadingSample: false };
  },
  methods: {
    async submit(ev) {
      const file = this.$refs.file.files[0];
      if (!file) { this.message = "请选择段文件，或点“载入 WS-HOL-08”"; return; }
      const fd = new FormData();
      fd.append("vol_key", this.selectedVol);
      fd.append("source_name", this.sourceName || file.name);
      fd.append("strict_crc", this.strictCrc ? "true" : "false");
      fd.append("file", file);
      this.busy = true;
      this.message = "";
      try {
        const res = await fetch("/api/ingest/upload", { method: "POST", body: fd, credentials: "include" });
        const data = await res.json();
        if (!data.ok) { this.message = data.message || "投喂失败"; this.outcome = null; return; }
        this.outcome = data.outcome;
        this.message = "作业 " + data.outcome.job_key + " 完成（状态 " + data.outcome.state + "）";
        this.$emit("ingested", data.outcome);
      } finally { this.busy = false; }
    },
    async loadHolSample() {
      this.loadingSample = true;
      try {
        const res = await fetch("/samples/WS-HOL-08.bin", { credentials: "same-origin" });
        if (!res.ok) throw new Error("样本缺失 " + res.status);
        const blob = await res.blob();
        const file = new File([blob], "WS-HOL-08.bin", { type: "application/octet-stream" });
        const dt = new DataTransfer();
        dt.items.add(file);
        this.$refs.file.files = dt.files;
        if (!this.sourceName) this.sourceName = "WS-HOL-08";
        this.message = "已载入 WS-HOL-08.bin（1536 字节 / 3 页），请确认段卷为 VOL-WSHOL-08 后开始投喂。";
      } catch (e) {
        this.message = "载入 WS-HOL-08 失败：" + e.message;
      } finally { this.loadingSample = false; }
    },
  },
  template: `
  <section class="panel">
    <h2>字节投喂</h2>
    <p class="muted">仅接受页长整数倍的原始段；CRC 严检与载荷中段空洞闸相互独立，关闭 CRC 严检也不会放行 PAYLOAD_HOLE。</p>
    <div class="form-row">
      <label>源名<input v-model="sourceName" placeholder="如 WS-HOL-08"/></label>
      <label>严检 CRC<input type="checkbox" v-model="strictCrc"/></label>
      <label>段文件<input type="file" ref="file"/></label>
      <button class="btn" :disabled="busy" @click="submit">开始投喂</button>
      <button class="btn btn-ghost" :disabled="loadingSample" @click="loadHolSample">载入 WS-HOL-08</button>
    </div>
    <p v-if="message" class="muted">{{ message }}</p>
    <div v-if="outcome" class="ingest-outcome" :class="outcome.hole_pages > 0 ? 'outcome-split' : 'outcome-clean'">
      <div>作业 {{ outcome.job_key }} · 好页 {{ outcome.good_pages }} / 坏页 {{ outcome.bad_pages }}</div>
      <template v-if="outcome.policy">
        <div>口径：<span class="policy-badge">{{ outcome.policy }}</span></div>
        <div v-if="outcome.hole_pages > 0" class="hole-verdict">
          检出载荷中段零字节空洞 {{ outcome.hole_pages }} 页 / {{ outcome.hole_instances }} 处：
          已剥离隔离廊留证（新裁决 {{ outcome.hole_claims_new }}、重复通道累加 {{ outcome.hole_claims_duplicate }}）；
          同批合规 {{ outcome.accepted_page_count }} 页照常写入正式段卷；填洞草稿区 +{{ outcome.draft_pages }}。
        </div>
        <div v-else class="tag-ok">未检出空洞，全部合规页按既有口径入账。</div>
      </template>
    </div>
    <div v-else-if="lastJob" class="muted">最近：{{ lastJob.job_key }} · 好页 {{ lastJob.good_pages }} / 坏页 {{ lastJob.bad_pages }}</div>
    <ul class="muted" style="margin-top:10px;padding-left:18px">
      <li>段文件须为 512 字节整数倍，否则上传直接被拒。</li>
      <li>walseg-08 乙口径：带洞页进隔离廊与 hole_claims 指纹账，合规页进正式段，草稿区零增。</li>
      <li>同一带洞记录被多通道并发递交时，指纹裁决唯一、claim_count 累加，不会两边升格。</li>
      <li>配额按合规好页递增，超限时段卷将拒绝新投喂。</li>
    </ul>
  </section>`
};
