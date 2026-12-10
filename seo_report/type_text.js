// Chữ gõ dần sau con trỏ nhấp nháy (kiểu TypingAnimation), dùng cho câu tóm tắt của AI.
// - Chỉ gõ lần đầu người xem thấy bản mới (seenKey lưu trong trình duyệt); lần sau hiện ngay cả câu.
// - Trình đọc màn hình luôn đọc đủ câu (bản ẩn), phần đang gõ được ẩn khỏi trình đọc.
// - prefers-reduced-motion: hiện ngay cả câu, không con trỏ.
export default {
  template: `
    <span class="sr-type">
      <span class="sr-vh">{{ text }}</span>
      <span aria-hidden="true">{{ shown }}<span v-if="caret" class="sr-caret"></span></span>
    </span>`,
  props: {
    text: { type: String, default: "" },
    seenKey: { type: String, default: "" },
    speed: { type: Number, default: 22 },  // ms mỗi ký tự
  },
  data() { return { shown: "", caret: false }; },
  mounted() {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let seen = false;
    try { seen = !!this.seenKey && localStorage.getItem(this.seenKey) === "1"; } catch (e) { /* bỏ qua */ }
    if (reduce || seen || !this.text) { this.shown = this.text; return; }
    const chars = Array.from(this.text.normalize("NFC"));
    let i = 0;
    this.caret = true;
    this.timer = setInterval(() => {
      i += 1;
      this.shown = chars.slice(0, i).join("");
      if (i >= chars.length) {
        clearInterval(this.timer);
        try { if (this.seenKey) localStorage.setItem(this.seenKey, "1"); } catch (e) { /* bỏ qua */ }
        this.hide = setTimeout(() => { this.caret = false; }, 1600);  // nháy thêm chút rồi tắt
      }
    }, this.speed);
  },
  unmounted() { clearInterval(this.timer); clearTimeout(this.hide); },
};
