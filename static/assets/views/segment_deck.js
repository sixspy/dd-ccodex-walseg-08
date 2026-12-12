window.WalsegSegmentDeck = {
  name: "WalsegSegmentDeck",
  props: { volumes: Array, segments: Array, selectedVol: String },
  emits: ["select-vol"],
  methods: {
    acceptedPages(s) {
      return (s.accepted_page_count !== undefined && s.accepted_page_count !== null && Number(s.accepted_page_count) > 0)
        ? Number(s.accepted_page_count)
        : Number(s.page_count || 0);
    },
    holePages(s) { return Number(s.hole_page_count || 0); },
    statusClass(s) {
      if (s.formal_status === "formal") return "tag-ok";
      if (s.formal_status === "mixed") return "tag-warn";
      return "muted";
    },
  },
  template: `
  <section class="panel">
    <h2>段卷与段文件 · 正式段账</h2>
    <p class="muted">512 字节页为最小寻址单位；walseg-08 乙口径下正式段只计载荷密实且校验通过的合规页，带洞页剥离隔离廊并在“空洞剥离”列备忘。</p>
    <div class="form-row">
      <label>段卷
        <select :value="selectedVol" @change="$emit('select-vol', $event.target.value)">
          <option v-for="v in volumes" :key="v.vol_key" :value="v.vol_key">{{ v.vol_key }} · 分片 {{ v.shard_id }}</option>
        </select>
      </label>
    </div>
    <table v-if="segments.length">
      <thead><tr>
        <th>段号</th><th>epoch</th><th>合规入卷页</th><th>空洞剥离</th><th>字节</th><th>状态</th><th>口径/批次</th><th>路径标签</th>
      </tr></thead>
      <tbody>
        <tr v-for="s in segments" :key="s.id || (s.volume_id + '-' + s.seg_no)">
          <td>{{ s.seg_no }}</td>
          <td>E{{ s.epoch }}</td>
          <td class="tag-ok">{{ acceptedPages(s) }}</td>
          <td><span v-if="holePages(s) > 0" class="tag-bad">{{ holePages(s) }}</span><span v-else class="muted">0</span></td>
          <td>{{ s.byte_size }}</td>
          <td><span :class="statusClass(s)">{{ s.formal_status }}</span></td>
          <td>
            <span v-if="s.policy" class="policy-badge">{{ s.policy }}</span>
            <span v-else class="muted">legacy</span>
            <div class="muted" style="font-size:0.75rem" v-if="s.batch_key">{{ s.batch_key }}</div>
          </td>
          <td>{{ s.path_label }}</td>
        </tr>
      </tbody>
    </table>
    <p v-else class="muted">该卷尚无段文件，请先投喂字节（可在投喂页一键载入 WS-HOL-08）。</p>
    <p class="muted">页宽固定 512 字节；段号为卷内落账序号，epoch 来自页头，二者不互相替代。</p>
  </section>`
};
