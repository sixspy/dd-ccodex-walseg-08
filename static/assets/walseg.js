const { createApp } = Vue;

createApp({
  components: {
    WalsegSegmentDeck: window.WalsegSegmentDeck,
    WalsegIngestLane: window.WalsegIngestLane,
    WalsegJournalRail: window.WalsegJournalRail,
    WalsegDecodeBench: window.WalsegDecodeBench,
    WalsegVolumeBoard: window.WalsegVolumeBoard,
    WalsegQuarantineShelf: window.WalsegQuarantineShelf,
    WalsegHoleBooks: window.WalsegHoleBooks,
  },
  data() {
    return {
      view: "segments",
      profile: null,
      login: "walseg01",
      password: "walseg01",
      loginError: "",
      volumes: [],
      selectedVol: "",
      segments: [],
      journal: [],
      faults: [],
      lastJob: null,
      boardCards: [],
      quarantineItems: [],
      holeLedger: { claims: [], draft_rows: [], claim_distinct: 0, claim_submissions: 0, draft_count: 0, policy: "" },
      wsholCut: null,
    };
  },
  async mounted() {
    await this.trySession();
  },
  methods: {
    async trySession() {
      const res = await fetch("/api/auth/me", { credentials: "include" });
      if (res.ok) {
        const data = await res.json();
        this.profile = data.profile;
        await this.bootstrap();
      }
    },
    async doLogin() {
      this.loginError = "";
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ login: this.login, password: this.password }),
      });
      const data = await res.json();
      if (!data.ok) { this.loginError = data.message || "登录失败"; return; }
      this.profile = data.profile;
      await this.bootstrap();
    },
    async bootstrap() {
      await Promise.all([this.loadVolumes(), this.loadJournal(), this.loadFaults(), this.loadBoard(), this.loadWsholCut()]);
      if (this.volumes.length && !this.selectedVol) {
        // 默认落到 walseg-08 专用核对卷（存在时），否则第一卷。
        const hol = this.volumes.find((v) => v.vol_key === "VOL-WSHOL-08");
        this.selectedVol = hol ? hol.vol_key : this.volumes[0].vol_key;
      }
      await Promise.all([this.loadSegments(), this.loadLedgers()]);
    },
    async loadVolumes() {
      const res = await fetch("/api/volumes", { credentials: "include" });
      const data = await res.json();
      this.volumes = data.items || [];
    },
    async loadSegments() {
      if (!this.selectedVol) return;
      const res = await fetch("/api/volumes/" + encodeURIComponent(this.selectedVol) + "/segments", { credentials: "include" });
      const data = await res.json();
      this.segments = data.items || [];
    },
    async loadJournal() {
      const res = await fetch("/api/journal/recent", { credentials: "include" });
      const data = await res.json();
      this.journal = data.items || [];
    },
    async loadFaults() {
      const res = await fetch("/api/slotbook/faults", { credentials: "include" });
      const data = await res.json();
      this.faults = data.items || [];
    },
    async loadBoard() {
      const res = await fetch("/api/volumes/board", { credentials: "include" });
      const data = await res.json();
      this.boardCards = data.items || [];
    },
    async loadWsholCut() {
      try {
        const res = await fetch("/api/cut/walseg-08", { credentials: "include" });
        if (res.ok) this.wsholCut = (await res.json()).cut;
      } catch (e) { this.wsholCut = null; }
    },
    async loadQuarantine() {
      if (!this.selectedVol) return;
      const res = await fetch("/api/quarantine/" + encodeURIComponent(this.selectedVol), { credentials: "include" });
      const data = await res.json();
      this.quarantineItems = data.items || [];
    },
    async loadHoleLedger() {
      if (!this.selectedVol) return;
      const res = await fetch("/api/hole-ledger/" + encodeURIComponent(this.selectedVol), { credentials: "include" });
      const data = await res.json();
      if (data.ok) {
        this.holeLedger = {
          claims: data.claims || [],
          draft_rows: data.draft_rows || [],
          claim_distinct: data.claim_distinct || 0,
          claim_submissions: data.claim_submissions || 0,
          draft_count: data.draft_count || 0,
          policy: data.policy || "",
        };
      }
    },
    async loadLedgers() {
      await Promise.all([this.loadQuarantine(), this.loadHoleLedger()]);
    },
    onSelectVol(key) {
      this.selectedVol = key;
      this.loadSegments();
      this.loadLedgers();
    },
    async onIngested(outcome) {
      this.lastJob = outcome;
      await Promise.all([this.loadVolumes(), this.loadSegments(), this.loadJournal(), this.loadBoard(), this.loadLedgers()]);
    },
    setView(name) { this.view = name; },
  },
  template: `
  <div class="shell" v-if="profile">
    <header class="topbar">
      <div class="brand">WAL 段实验室 · walseg-08 {{ profile.display_name }}</div>
      <nav class="nav">
        <button :class="{active: view==='segments'}" @click="setView('segments')">段卷</button>
        <button :class="{active: view==='ingest'}" @click="setView('ingest')">投喂</button>
        <button :class="{active: view==='journal'}" @click="setView('journal')">日志</button>
        <button :class="{active: view==='decode'}" @click="setView('decode')">解码</button>
      </nav>
    </header>
    <main class="main">
      <div v-show="view==='segments'">
        <WalsegSegmentDeck :volumes="volumes" :segments="segments"
          :selected-vol="selectedVol" @select-vol="onSelectVol"/>
        <WalsegVolumeBoard :cards="boardCards"/>
        <WalsegQuarantineShelf :items="quarantineItems" :vol-key="selectedVol"/>
        <WalsegHoleBooks :ledger="holeLedger" :cut="wsholCut" :vol-key="selectedVol"/>
      </div>
      <WalsegIngestLane v-show="view==='ingest'" :volumes="volumes" :selected-vol="selectedVol"
        :last-job="lastJob" @ingested="onIngested"/>
      <WalsegJournalRail v-show="view==='journal'" :entries="journal"/>
      <WalsegDecodeBench v-show="view==='decode'" :faults="faults"/>
    </main>
  </div>
  <div v-else class="login-box panel">
    <h2>值班登录</h2>
    <p class="muted">walseg-08 实验台 · 载荷中段零字节空洞核对</p>
    <input v-model="login" placeholder="账号"/>
    <input v-model="password" type="password" placeholder="口令"/>
    <button @click="doLogin">进入实验室</button>
    <p class="tag-bad" v-if="loginError">{{ loginError }}</p>
    <p class="muted" style="margin-top:10px">种子账号 walseg01 / walseg01（回放值班 walseg02 / walseg02）</p>
  </div>
  `,
}).mount("#app");
