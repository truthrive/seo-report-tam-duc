// Nút tắt của trang: cột icon dọc cố định ở mép phải (màn từ 1280px), nút tròn nổi mở danh sách (máy tính bảng,
// điện thoại). Hai kiểu:
//   mode "nav":    các tab của trang (link thật, mở tab); tab đang mở có aria-current="page"
//   mode "scroll": các khối của trang dài (Tổng quan); bấm cuộn tới khối, khối đang xem được tô
// Tên hiện khi rê / focus (màn rộng) hoặc hiện sẵn trong danh sách (màn hẹp). Danh sách là hộp thoại: Escape hoặc
// bấm nền để đóng, focus quay về nút mở.
let uid = 0;

// Link tới một tab của chính trang đang mở (menu trái, cột nút tắt): bấm nút tab có sẵn trên trang thay vì tải lại
// cả trang (1–2 giây). Không tìm thấy nút tab cùng tên (tab là trang riêng) thì để trình duyệt mở link như thường.
const norm = (t) => (t || "").replace(/\s+/g, " ").trim().toLowerCase();

function inPageTab(href, label) {
  const u = new URL(href, location.origin);
  if (u.pathname !== location.pathname) return null;
  const want = norm(label);
  const cands = [...document.querySelectorAll(".q-tabs .q-tab, .sr-op-card")]
    .filter((el) => !el.closest(".sr-rail-root, .q-drawer"));
  const text = (el) => norm((el.querySelector(".q-tab__label, .sr-op-card-name") || el).innerText.split("\n")[0]);
  return cands.find((el) => text(el) === want) || cands.find((el) => text(el).startsWith(want)) || null;
}

function syncUrl(href, siblings) {
  // giữ tham số khác của trang (vd ?preset=week), đặt tham số của tab mới, bỏ tham số tab cũ
  const u = new URL(href, location.origin);
  const here = new URL(location.href);
  for (const s of siblings) for (const k of new URL(s, location.origin).searchParams.keys()) here.searchParams.delete(k);
  for (const [k, v] of u.searchParams) here.searchParams.set(k, v);
  history.replaceState(null, "", here.pathname + here.search);
}

export function switchTab(href, label, siblings) {
  const el = inPageTab(href, label);
  if (!el) return false;
  el.click();
  syncUrl(href, siblings);
  return true;
}

export default {
  template: `
    <div class="sr-rail-root">
      <nav class="sr-rail" :aria-label="label">
        <a v-for="it in items" :key="it.href || it.target" class="sr-rail-a" :class="{ on: isOn(it) }"
           :href="it.href || ('#' + it.target)" :aria-current="isOn(it) ? (mode === 'nav' ? 'page' : 'true') : null"
           @click="go($event, it)">
          <q-icon v-if="it.icon" :name="it.icon" size="20px" aria-hidden="true" />
          <span v-else class="sr-rail-letter" aria-hidden="true">{{ it.label.charAt(0) }}</span>
          <span class="sr-rail-l">{{ it.label }}</span>
        </a>
      </nav>
      <button ref="btn" type="button" class="sr-rail-btn" :class="{ open: open }" :aria-expanded="open ? 'true' : 'false'"
              :aria-controls="open ? sheetId : null" :aria-label="label" :title="label" @click="toggle">
        <q-icon name="toc" size="22px" aria-hidden="true" />
      </button>
      <div v-if="open" class="sr-rail-scrim" aria-hidden="true" @click="close(true)"></div>
      <div v-if="open" :id="sheetId" class="sr-rail-sheet" role="dialog" aria-modal="true" :aria-label="label"
           @keydown.esc="close(true)">
        <div class="sr-rail-sheet-head">
          <span>{{ label }}</span>
          <button type="button" class="sr-rail-x" aria-label="Đóng" @click="close(true)">
            <q-icon name="close" size="20px" aria-hidden="true" /></button>
        </div>
        <div class="sr-rail-grid">
          <a v-for="(it, i) in items" :key="'s' + (it.href || it.target)" :ref="el => (links[i] = el)"
             class="sr-rail-item" :class="{ on: isOn(it) }" :href="it.href || ('#' + it.target)"
             :aria-current="isOn(it) ? (mode === 'nav' ? 'page' : 'true') : null" @click="go($event, it)">
            <span class="sr-rail-ico">
              <q-icon v-if="it.icon" :name="it.icon" size="19px" aria-hidden="true" />
              <span v-else class="sr-rail-letter" aria-hidden="true">{{ it.label.charAt(0) }}</span>
            </span>
            <span class="sr-rail-item-l">{{ it.label }}</span>
          </a>
        </div>
      </div>
    </div>`,
  props: {
    items: { type: Array, default: () => [] },  // [{label, icon?, href?} | {label, icon?, target}]
    mode: { type: String, default: "nav" },
    label: { type: String, default: "Đi tới" },
  },
  data() { return { open: false, loc: location.pathname + location.search, cur: null, domOn: null, wanted: null, pinned: 0, links: [], sheetId: `sr-rail-${++uid}` }; },
  mounted() {
    document.body.classList.add("sr-has-rail");
    if (this.mode === "nav") {  // tab con trên menu trái: cũng đổi tại chỗ khi cùng trang
      this.onNav = (e) => {
        const a = e.target.closest && e.target.closest("a.sr-nav-sub");
        if (!a || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return;
        if (!switchTab(a.getAttribute("href"), a.innerText, this.items.map((o) => o.href))) return;
        e.preventDefault();
        this.loc = location.pathname + location.search;
        if (window.innerWidth < 1024) {  // menu đè lên trang (màn hẹp): đóng lại sau khi chọn
          const bd = document.querySelector(".q-drawer__backdrop");
          if (bd) bd.click();
        }
      };
      document.addEventListener("click", this.onNav, true);
    }
    // các trang đổi tab bằng history.replaceState (không tải lại): theo dõi địa chỉ để tô đúng tab
    // và theo nút tab đang chọn trên trang (vài trang ghi địa chỉ khác tên tab, vd Danh sách → ?tab=links)
    const tick = () => {
      const l = location.pathname + location.search;
      if (l !== this.loc) this.loc = l;
      const act = [...document.querySelectorAll(".q-tabs .q-tab--active, .sr-op-card.on")]
        .find((el) => !el.closest(".sr-rail-root, .q-drawer"));
      const t = act ? norm((act.querySelector(".q-tab__label, .sr-op-card-name") || act).innerText.split("\n")[0]) : null;
      if (t !== this.domOn) this.domOn = t;
    };
    tick();
    this.timer = setInterval(tick, 600);
    if (this.mode === "scroll") {
      this.onScroll = () => {
        // đang cuộn tới khối vừa bấm: giữ nguyên, không tô lần lượt các khối đi qua
        if (this.pinned && Date.now() < this.pinned) return;
        let cur = null;
        for (const it of this.items) {
          const el = document.getElementById(it.target);
          if (el && el.getBoundingClientRect().top < window.innerHeight * 0.35) cur = it.target;
        }
        // tới đáy trang: khối cuối không lên được tới vạch 35% nên tô khối cuối (hoặc khối vừa bấm nếu nó đã hiện)
        const doc = document.documentElement;
        if (window.innerHeight + window.scrollY >= doc.scrollHeight - 4) {
          const last = this.items[this.items.length - 1];
          // vừa bấm một khối gần cuối (vd Content) mà trang chạm đáy: giữ khối đó; tự cuộn tay thì tô khối cuối
          const want = this.wanted && Date.now() < this.pinned + 1500 && document.getElementById(this.wanted);
          const top = want ? want.getBoundingClientRect().top : -1;
          cur = want && top >= -10 && top < window.innerHeight ? this.wanted : last && last.target;
        }
        this.cur = cur;
      };
      window.addEventListener("scroll", this.onScroll, { passive: true });
      this.onScroll();
    }
  },
  unmounted() {
    clearInterval(this.timer);
    if (this.onScroll) window.removeEventListener("scroll", this.onScroll);
    if (this.onNav) document.removeEventListener("click", this.onNav, true);
    document.body.classList.remove("sr-has-rail");
  },
  methods: {
    isOn(it) {
      if (this.mode === "scroll") return it.target === this.cur;
      const u = new URL(it.href, location.origin);
      if (this.domOn && u.pathname === new URL(this.loc, location.origin).pathname
          && this.items.some((o) => norm(o.label) === this.domOn)) return norm(it.label) === this.domOn;
      const here = new URL(this.loc, location.origin);
      if (u.pathname !== here.pathname) return false;
      if (u.search) {  // tab có tham số (?tab=…, ?bo=…): mọi tham số phải khớp
        for (const [k, v] of u.searchParams) if (here.searchParams.get(k) !== v) return false;
        return true;
      }
      // tab đầu (không tham số): đang mở khi địa chỉ không có tham số nào mà các tab khác dùng
      const keys = new Set();
      for (const o of this.items) if (o.href) for (const k of new URL(o.href, location.origin).searchParams.keys()) keys.add(k);
      for (const k of keys) if (here.searchParams.has(k)) return false;
      return true;
    },
    go(e, it) {
      if (this.mode !== "scroll") {  // tab cùng trang: đổi tại chỗ; tab là trang khác: trình duyệt tự mở link
        this.close(false);
        if (!e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0
            && switchTab(it.href, it.label, this.items.map((o) => o.href))) {
          e.preventDefault();
          this.loc = location.pathname + location.search;
        }
        return;
      }
      e.preventDefault();
      this.close(false);
      const el = document.getElementById(it.target);
      if (!el) return;
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.cur = this.wanted = it.target;  // tô ngay nút vừa bấm
      this.pinned = Date.now() + 900;      // trong lúc cuộn mượt
      this.$nextTick(() => el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" }));
    },
    toggle() { this.open ? this.close(true) : this.show(); },
    show() {
      this.open = true;
      document.body.classList.add("sr-dim-rail");
      this.$nextTick(() => {
        const i = Math.max(0, this.items.findIndex(it => this.isOn(it)));
        this.links[i] && this.links[i].focus();
      });
    },
    close(focusBtn) {
      this.open = false;
      document.body.classList.remove("sr-dim-rail");
      if (focusBtn) this.$nextTick(() => this.$refs.btn && this.$refs.btn.focus());
    },
  },
};
