"""Báo cáo PDF tổng hợp của một tháng (trang Báo cáo › Tháng › Xuất báo cáo): Tóm tắt · Nhận xét · Công việc & OKR ·
Search Console · GA4 & chuyển đổi · AI Search · Thứ hạng · Index · Kế hoạch tháng sau. Dựng HTML rồi in PDF bằng Chrome / Edge chạy ẩn trên máy tool.

Hai bản: "internal" (đủ người phụ trách, ghi chú OKR) và "client" (bỏ người phụ trách và ghi chú nội bộ).
"""
import html
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from .md_html import to_html

BLUE, GREEN, RED, AMBER, INK, MUTED, LINE = "#2563EB", "#15803D", "#B91C1C", "#B45309", "#1C1917", "#78716C", "#E7E5E4"
BROWSERS = (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser")


# ---------------------------------------------------------------- định dạng
def n(v, dec=0):
    if v is None:
        return "–"
    return f"{v:,.{dec}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def pct(v, dec=1):
    return "–" if v is None else n(v * 100, dec) + "%"


def ch(now, prev, inverse=False):
    """▲/▼ % so kỳ trước, màu theo tốt / xấu; kỳ trước quá nhỏ (< 20) thì không ghi % (không có nghĩa)."""
    if now is None or not prev or prev < 20:
        return '<span class="muted">–</span>'
    c = (now - prev) / prev
    if abs(c) < 0.0005:
        return '<span class="muted">0%</span>'
    col = GREEN if (c > 0) != inverse else RED
    return f'<span style="color:{col}">{"▲" if c > 0 else "▼"} {n(abs(c) * 100, 1)}%</span>'


def dif(now, prev, inverse=False, dec=1, unit=""):
    if now is None or prev is None:
        return '<span class="muted">–</span>'
    x = now - prev
    if abs(x) < 10 ** -dec / 2:
        return f'<span class="muted">0{unit}</span>'
    col = GREEN if (x > 0) != inverse else RED
    return f'<span style="color:{col}">{"▲" if x > 0 else "▼"} {n(abs(x), dec)}{unit}</span>'


def esc(s):
    return html.escape(str(s if s is not None else ""))


def vd(x) -> str:
    x = date.fromisoformat(str(x)[:10]) if not isinstance(x, date) else x
    return f"{x:%d/%m/%Y}"


def kpi(label, value, delta="", sub=""):
    return (f'<div class="kpi"><div class="kl">{label}</div><div class="kv">{value}</div>'
            f'<div class="kd">{delta}</div><div class="ks">{sub}</div></div>')


def table(headers, rows, num=True):
    th = "".join(f"<th>{h}</th>" for h in headers)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{"num" if num else ""}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>'


def bars(rows, color=BLUE, h=140, w=330, fmt=n):
    """Cột theo tháng, một chuỗi số; trục từ 0."""
    vals = [v or 0 for _, v in rows]
    mx = max(vals) or 1
    bw, gap, top, base = 40, 18, 18, h - 22
    x0 = (w - (len(rows) * bw + (len(rows) - 1) * gap)) / 2
    out = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">',
           f'<line x1="0" y1="{base}" x2="{w}" y2="{base}" stroke="{LINE}"/>']
    for i, (lab, v) in enumerate(rows):
        x = x0 + i * (bw + gap)
        if v is None:
            out.append(f'<text x="{x + bw / 2}" y="{base - 6}" class="t" text-anchor="middle">–</text>')
        else:
            bh = max((base - top) * v / mx, 1)
            out.append(f'<rect x="{x}" y="{base - bh}" width="{bw}" height="{bh}" rx="3" fill="{color}"/>')
            out.append(f'<text x="{x + bw / 2}" y="{base - bh - 5}" class="t v" text-anchor="middle">{fmt(v)}</text>')
        out.append(f'<text x="{x + bw / 2}" y="{h - 6}" class="t" text-anchor="middle">{esc(lab)}</text>')
    return "".join(out) + "</svg>"


def path(u, site):
    p = (u or "").replace(site.rstrip("/"), "") or "/"
    return "Trang chủ" if p == "/" else p


def ok(x):
    return x is not None and not (isinstance(x, dict) and x.get("error"))


CSS = f"""
@page {{ size: A4; margin: 14mm 13mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: 'Segoe UI', Arial, sans-serif; color: {INK}; font-size: 10.2pt; line-height: 1.45; margin: 0;
       background: #fff; }}
.head {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 12px; border-bottom: 3px solid {BLUE};
        padding-bottom: 8px; margin-bottom: 8px; }}
.lab {{ font-size: 9pt; color: {MUTED}; letter-spacing: .03em; }}
h1 {{ font-size: 19pt; margin: 2px 0 2px; line-height: 1.2; }}
.tag {{ font-size: 8.5pt; color: {MUTED}; text-align: right; white-space: nowrap; }}
h2 {{ font-size: 13pt; margin: 18px 0 8px; padding-bottom: 4px; border-bottom: 2px solid {INK}; break-after: avoid; }}
h3 {{ font-size: 10.8pt; margin: 12px 0 5px; color: {BLUE}; break-after: avoid; }}
h4, h5 {{ font-size: 10.2pt; margin: 10px 0 4px; break-after: avoid; }}
p {{ margin: 5px 0; }}
ul, ol {{ margin: 4px 0 6px; padding-left: 20px; }}
li {{ margin: 2px 0; }}
code {{ font-family: Consolas, monospace; font-size: 9pt; background: #F5F5F4; padding: 0 3px; border-radius: 3px; }}
.muted {{ color: {MUTED}; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 6px 0 8px; }}
.kpi {{ border: 1px solid {LINE}; border-radius: 8px; padding: 7px 10px; break-inside: avoid; }}
.kl {{ font-size: 8pt; color: {MUTED}; text-transform: uppercase; letter-spacing: .03em; }}
.kv {{ font-size: 16pt; font-weight: 700; margin-top: 2px; }}
.kd {{ font-size: 9.5pt; font-weight: 600; }}
.ks {{ font-size: 8.5pt; color: {MUTED}; }}
.box {{ background: #F5F5F4; border-radius: 8px; padding: 8px 14px; margin: 4px 0 8px; }}
.box ul {{ margin: 0; }}
table {{ width: 100%; border-collapse: collapse; font-size: 9pt; margin: 4px 0 8px; }}
th {{ text-align: left; font-weight: 600; color: {MUTED}; border-bottom: 1px solid {INK}; padding: 4px 6px; }}
td {{ border-bottom: 1px solid {LINE}; padding: 3.5px 6px; vertical-align: top; }}
tr {{ break-inside: avoid; }}
table.num td:not(:first-child), table.num th:not(:first-child) {{ text-align: right; white-space: nowrap; }}
td:first-child {{ overflow-wrap: anywhere; }}
.row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
.card {{ border: 1px solid {LINE}; border-radius: 8px; padding: 8px 10px; break-inside: avoid; }}
.ct {{ font-weight: 600; font-size: 9.5pt; margin-bottom: 4px; }}
svg .t {{ font-size: 9px; fill: {MUTED}; font-family: 'Segoe UI', Arial; }}
svg .v {{ fill: {INK}; font-weight: 600; }}
.note {{ font-size: 8.5pt; color: {MUTED}; margin: 3px 0; }}
.prog {{ display: grid; grid-template-columns: 1fr 140px 70px; gap: 8px; align-items: center; margin: 3px 0; }}
.bar {{ background: #F5F5F4; height: 9px; border-radius: 3px; overflow: hidden; }}
.bar div {{ height: 100%; background: {GREEN}; }}
.badge {{ display: inline-block; font-weight: 600; font-size: 9pt; padding: 1px 8px; border-radius: 10px; }}
.src {{ font-size: 8.5pt; color: {MUTED}; }}
.md table td, .md table th {{ white-space: normal; }}
.pb {{ break-before: page; }}
"""


# ---------------------------------------------------------------- các phần
def _summary(d, site) -> list[str]:
    rep = d["rep"]
    sk, sp = rep.site_kpi, rep.site_prev
    gch = _gsc_ch(rep)
    out = [f"Click Google {gch(sk.clicks, sp.clicks)} ({n(sp.clicks)} → {n(sk.clicks)}), lượt hiển thị "
           f"{gch(sk.impressions, sp.impressions)}, CTR {pct(sp.ctr, 2)} → {pct(sk.ctr, 2)}, vị trí trung bình "
           f"{n(sp.position, 1)} → {n(sk.position, 1)}."]
    br = d.get("brand")
    if ok(br) and br and sum(br["prev"]):
        out.append(f"Click từ khóa thương hiệu {gch(br['cur'][0], br['prev'][0])} ({n(br['prev'][0])} → "
                   f"{n(br['cur'][0])}); không thương hiệu {gch(br['cur'][1], br['prev'][1])}.")
    mv = d.get("movers")
    if ok(mv) and (mv[0] or mv[1]):
        bits = []
        if mv[0]:
            bits.append(f"tăng nhiều nhất {esc(path(mv[0][0]['url'], site))} (+{n(mv[0][0]['diff'])} click)")
        if mv[1]:
            bits.append(f"giảm nhiều nhất {esc(path(mv[1][0]['url'], site))} ({n(mv[1][0]['diff'])} click)")
        out.append("Trang " + "; ".join(bits) + ".")
    g = d.get("ga4")
    if ok(g) and g:
        def s(side, key="sessions", chan=None):
            return sum(r[key] for r in g[side]["channels"] if chan is None or r["sessionDefaultChannelGroup"] == chan)
        out.append(f"GA4: tổng phiên {ch(s('cur'), s('prev'))}, phiên Organic Search "
                   f"{ch(s('cur', chan='Organic Search'), s('prev', chan='Organic Search'))}, Key Events "
                   f"{ch(s('cur', 'keyEvents'), s('prev', 'keyEvents'))} ({n(s('prev', 'keyEvents'))} → "
                   f"{n(s('cur', 'keyEvents'))}); phiên từ AI Assistant {ch(g['cur']['ai'], g['prev']['ai'])}.")
    am = d.get("aio_months")
    if ok(am) and am:
        full = [m for m in am if m["impressions"] is not None and m["web"]]
        if len(full) >= 2:
            a, b = full[0], full[-1]
            out.append(f"Tỷ lệ lượt hiển thị có AI Overviews: {a['label']} {pct(a['impressions'] / a['web'], 1)} → "
                       f"{b['label']} {pct(b['impressions'] / b['web'], 1)}."
                       + (f" Click từ AI Overviews / AI Mode {b['label']}: {n(b['clicks'])} "
                          f"(CTR {pct(b['clicks'] / b['impressions'], 2)})." if b.get("clicks") is not None else ""))
    o = d.get("okr")
    if ok(o) and o:
        out.append(f"OKR ({esc(o['cycle'])}): {o['counts'].get('done', 0)}/{o['total']} hạng mục hoàn thành, "
                   f"{len(o['late'])} trễ hạn.")
    return out


def _okr(d, client: bool) -> list[str]:
    from . import okr as O
    o = d.get("okr")
    if not ok(o) or not o:
        return []
    P = ["<h2>Công việc & OKR</h2>"]
    for ob in o["objectives"]:
        v = ob["pct"] or 0
        P.append(f'<div class="prog"><div><b>{esc(ob["code"])}</b> {esc(ob["title"])}</div><div class="bar">'
                 f'<div style="width:{v * 100:.0f}%"></div></div><div style="text-align:right">{ob["done"]}/'
                 f'{ob["total"]} · {pct(ob["pct"], 0)}</div></div>')
    c = o["counts"]
    P.append(f'<p class="note">{esc(o["cycle"])}: {c.get("done", 0)} hoàn thành · {c.get("doing", 0)} đang làm · '
             f'{c.get("wait", 0)} đang chờ · {len(o["late"])} trễ hạn · {c.get("pause", 0)} tạm hoãn.</p>')
    per = o.get("period") or {}

    def rows(items, cols):
        return [[esc(i["code"]), esc(i["title"])] + [f(i) for f in cols] for i in items]
    when = lambda i: (f"{vd(i['start'])[:5]} – {vd(i['end'])[:5]}" if i.get("start") and i.get("end") else "–")  # noqa: E731
    stat = lambda i: esc(O.STATUS_LABEL.get(i["status"], i.get("status_raw") or "–"))  # noqa: E731
    pic = [] if client else [lambda i: esc(i.get("pic"))]
    note = [] if client else [lambda i: esc(i.get("note"))]
    h_pic = [] if client else ["PIC"]
    h_note = [] if client else ["Ghi chú"]
    if per.get("done"):
        P.append("<h3>Hoàn thành trong tháng</h3>" + table(["ID", "Hạng mục", "Thời gian"] + h_pic,
                                                            rows(per["done"], [when] + pic), num=False))
    if o["late"]:
        P.append("<h3>Trễ hạn</h3>" + table(["ID", "Hạng mục", "Hạn", "Trạng thái"] + h_note,
                                            rows(o["late"], [lambda i: vd(i["end"])[:5], stat] + note), num=False))
    if o.get("waiting") and not client:
        P.append("<h3>Đang chờ</h3>" + table(["ID", "Hạng mục", "Chờ", "Số ngày"], [
            [esc(i["code"]), esc(i["title"]), esc((i["wait"] or {}).get("who_label")),
             n((i["wait"] or {}).get("days"))] for i in o["waiting"]], num=False))
    return P


def _gsc_ch(rep):
    """% thay đổi cho số GSC: kỳ so sánh bắt đầu trước ngày đầu có số GSC (rep.thin) thì luôn "–"."""
    if getattr(rep, "thin", ""):
        return lambda *a, **k: '<span class="muted">–</span>'
    return ch


def _gsc(d, site) -> list[str]:
    from .report import compare_name
    rep = d["rep"]
    sk, sp = rep.site_kpi, rep.site_prev
    gch, cn = _gsc_ch(rep), esc(compare_name(rep))
    thin = getattr(rep, "thin", "")
    gdif = (lambda *a, **k: '<span class="muted">–</span>') if thin else dif
    P = ["<h2 class='pb'>Google Search Console</h2>",
         '<div class="kpis">' + kpi("Click", n(sk.clicks), gch(sk.clicks, sp.clicks), f"{cn} {n(sp.clicks)}")
         + kpi("Lượt hiển thị", n(sk.impressions), gch(sk.impressions, sp.impressions), f"{cn} {n(sp.impressions)}")
         + kpi("CTR", pct(sk.ctr, 2), gdif((sk.ctr or 0) * 100, (sp.ctr or 0) * 100, dec=2, unit=" điểm"),
               f"{cn} {pct(sp.ctr, 2)}")
         + kpi("Vị trí trung bình", n(sk.position, 1), gdif(sk.position, sp.position, inverse=True),
               f"{cn} {n(sp.position, 1)}") + "</div>"]
    if thin:
        P.append(f'<p class="note">{cn}: {esc(thin[0].lower() + thin[1:])}.</p>')
    tr = rep.trend[-6:]
    if len(tr) >= 2:
        P.append('<div class="row">'
                 f'<div class="card"><div class="ct">Click theo tháng</div>{bars([(t["week"], t["site_clicks"]) for t in tr])}</div>'
                 f'<div class="card"><div class="ct">Lượt hiển thị theo tháng</div>'
                 f'{bars([(t["week"], t["site_impressions"]) for t in tr], "#0891B2", fmt=lambda v: n(v / 1000) + "K")}</div></div>')
    br = d.get("brand")
    if ok(br) and br:
        P.append("<h3>Thương hiệu và không thương hiệu</h3>" + table(
            ["Nhóm từ khóa", "Click", cn, "Thay đổi"],
            [[f"Thương hiệu ({esc(', '.join(br['terms']))})", n(br["cur"][0]), n(br["prev"][0]),
              gch(br["cur"][0], br["prev"][0])],
             ["Không thương hiệu", n(br["cur"][1]), n(br["prev"][1]), gch(br["cur"][1], br["prev"][1])]]))
        P.append('<p class="note">Tính trên truy vấn Google trả về; Search Console ẩn truy vấn hiếm nên tổng nhỏ hơn '
                 'click toàn site.</p>')
    if rep.by_type:
        P.append("<h3>Theo loại trang</h3>" + table(
            ["Loại trang", "Click", cn, "Thay đổi", "Lượt hiển thị"],
            [[esc(r["type"]), n(r["clicks"]), n(r["prev_clicks"]), gch(r["clicks"], r["prev_clicks"]),
              n(r["impressions"])] for r in rep.by_type]))
    mv = d.get("movers")
    if ok(mv) and (mv[0] or mv[1]):
        def t(rows, good):
            col = GREEN if good else RED
            return table(["Trang", "Click", "±"], [[esc(path(r["url"], site)), n(r["clicks"]),
                                                    f'<span style="color:{col}">{"▲" if good else "▼"} '
                                                    f'{n(abs(r["diff"]))}</span>'] for r in rows])
        P.append(f'<div class="row"><div><h3>Trang tăng click</h3>{t(mv[0], True)}</div>'
                 f'<div><h3>Trang giảm click</h3>{t(mv[1], False)}</div></div>')
    if rep.top_queries:
        P.append("<h3>Truy vấn nhiều click</h3>" + table(
            ["Truy vấn", "Click", cn, "Thay đổi", "Lượt hiển thị"],
            [[esc(r["query"]), n(r["clicks"]), n(r["prev"]), gch(r["clicks"], r["prev"]), n(r["impressions"])]
             for r in rep.top_queries]))
    return P


def _ga4(d, site) -> list[str]:
    g = d.get("ga4")
    if g is None:
        return []
    P = ["<h2 class='pb'>Google Analytics 4 & chuyển đổi</h2>"]
    if not ok(g):
        return P + [f'<p class="muted">Không lấy được số GA4: {esc(g.get("error"))}</p>']
    (gs, ge), (qs, qe) = d["ga_cur"], d["ga_prev"]
    P.append(f'<p class="src">GA4 {vd(gs)[:5]} – {vd(ge)} so với {vd(qs)[:5]} – {vd(qe)}.</p>')

    def s(side, key="sessions", chan=None):
        return sum(r[key] for r in g[side]["channels"] if chan is None or r["sessionDefaultChannelGroup"] == chan)
    P.append('<div class="kpis">'
             + kpi("Tổng phiên", n(s("cur")), ch(s("cur"), s("prev")), f"Kỳ trước {n(s('prev'))}")
             + kpi("Phiên Organic Search", n(s("cur", chan="Organic Search")),
                   ch(s("cur", chan="Organic Search"), s("prev", chan="Organic Search")),
                   f"Kỳ trước {n(s('prev', chan='Organic Search'))}")
             + kpi("Key Events", n(s("cur", "keyEvents")), ch(s("cur", "keyEvents"), s("prev", "keyEvents")),
                   f"Kỳ trước {n(s('prev', 'keyEvents'))}")
             + kpi("Phiên từ AI Assistant", n(g["cur"]["ai"]), ch(g["cur"]["ai"], g["prev"]["ai"]),
                   f"Kỳ trước {n(g['prev']['ai'])}") + "</div>")
    prevc = {r["sessionDefaultChannelGroup"]: r for r in g["prev"]["channels"]}
    tot = s("cur") or 1
    rows = []
    for r in sorted(g["cur"]["channels"], key=lambda r: -r["sessions"])[:12]:
        p_ = prevc.get(r["sessionDefaultChannelGroup"], {})
        rows.append([esc(r["sessionDefaultChannelGroup"]), n(r["sessions"]), pct(r["sessions"] / tot, 1),
                     ch(r["sessions"], p_.get("sessions")),
                     pct(r["engagedSessions"] / r["sessions"], 0) if r["sessions"] else "–",
                     n(r["keyEvents"]), n(p_.get("keyEvents"))])
    P.append("<h3>Phiên theo kênh</h3>" + table(
        ["Kênh", "Phiên", "Tỷ trọng", "Thay đổi", "Tương tác", "Key Events", "KE kỳ trước"], rows))
    ke, kp = g["cur"]["key_events"], g["prev"]["key_events"]
    if ke or kp:
        names = sorted(set(ke) | set(kp), key=lambda k: -(ke.get(k) or 0))
        P.append("<h3>Key Events theo sự kiện</h3>" + table(
            ["Sự kiện", "Kỳ này", "Kỳ trước", "Thay đổi"],
            [[esc(k), n(ke.get(k, 0)), n(kp.get(k, 0)), ch(ke.get(k, 0), kp.get(k))] for k in names]))
    ev = g["cur"]["events"]
    steps = [("Xem sản phẩm", "view_item"), ("Thêm vào giỏ", "add_to_cart"), ("Bắt đầu thanh toán", "begin_checkout"),
             ("Nhập thông tin thanh toán", "add_payment_info"), ("Mua hàng", "purchase")]
    funnel = [(lab, ev[k][1]) for lab, k in steps if k in ev]
    tt = g["cur"]["total"]
    if len(funnel) >= 2:
        P.append("<h3>Phễu mua hàng (số phiên có sự kiện)</h3>" + table(
            ["Bước", "Phiên", "So với bước trước"],
            [[lab, n(v), pct(v / funnel[i - 1][1], 0) if i and funnel[i - 1][1] else "–"]
             for i, (lab, v) in enumerate(funnel)]))
        if tt.get("ecommercePurchases"):
            P.append(f'<p class="note">{n(tt["ecommercePurchases"])} đơn, doanh thu {n(tt.get("purchaseRevenue"))} '
                     f'đồng (GA4).</p>')
    if g.get("landing"):
        P.append("<h3>Trang đích Organic Search nhiều phiên nhất</h3>" + table(
            ["Trang đích", "Phiên", "Key Events"],
            [[esc(r["landingPagePlusQueryString"]), n(r["sessions"]), n(r["keyEvents"])] for r in g["landing"]]))
    return P


def _ai(d) -> list[str]:
    am, g = d.get("aio_months"), d.get("ga4")
    src = g.get("ai_sources") if ok(g) and g else None
    if not (ok(am) and am) and not src:
        return []
    P = ["<h2>AI Search</h2>"]
    if ok(am) and am:
        P.append("<h3>AI Overviews / AI Mode (file Search Console đã nhập)</h3>" + table(
            ["Tháng", "Lượt hiển thị AI Overviews", "Click", "CTR", "Lượt hiển thị Google Web", "Tỷ lệ"],
            [[m["label"], n(m["impressions"]) if m["impressions"] is not None
              else f'<span class="muted">có {m["covered"]}/{m["days"]} ngày</span>',
              n(m["clicks"]) if m.get("clicks") is not None else "–",
              pct(m["clicks"] / m["impressions"], 2) if m.get("clicks") is not None and m["impressions"] else "–",
              n(m["web"]),
              pct(m["impressions"] / m["web"], 1) if m["impressions"] and m["web"] else "–"] for m in am]))
    if src:
        names = {"CHATGPT": "ChatGPT", "GEMINI": "Gemini", "PERPLEXITY": "Perplexity", "CLAUDE": "Claude",
                 "COPILOT": "Copilot", "DEEPSEEK": "DeepSeek"}
        P.append("<h3>Phiên từ AI Assistant theo nguồn (GA4)</h3>" + table(
            ["Nguồn", "Phiên", "Kỳ trước", "Thay đổi", "Key Events"],
            [[names.get(x["source"], esc(x["source"])), n(x["sessions"]), n(x["prev"]), ch(x["sessions"], x["prev"]),
              n(x.get("keyEvents"))] for x in src]))
    return P


def _rank_bl(d, site) -> list[str]:
    P = ["<h2 class='pb'>Thứ hạng từ khóa</h2>"]
    r = d.get("rank")
    if ok(r) and r and r.get("checked"):
        t = r["total"]
        P.append('<div class="kpis">' + kpi("Top 3", f"{r['top3']}/{t}") + kpi("Top 5", f"{r['top5']}/{t}")
                 + kpi("Top 10", f"{r['top10']}/{t}")
                 + kpi("Lên / rớt hạng", f'<span style="color:{GREEN}">▲{r["up"]}</span> '
                       f'<span style="color:{RED if r["down"] else MUTED}">▼{r["down"]}</span>', "",
                       "so với lần check trước") + "</div>")
        P.append(f'<p class="note">Lần check mới nhất {vd(r["last"])}, đã check {r["checked"]}/{t} từ khóa.</p>')
        rk = d.get("ranked")
        if ok(rk) and rk:
            P.append("<h3>Từ khóa đang có thứ hạng tốt nhất</h3>" + table(
                ["Từ khóa", "Vị trí", "Trang xếp hạng"],
                [[esc(x["keyword"]), str(x["rank"]), esc(path(x["url"], site))] for x in rk]))
    else:
        P.append('<p class="muted">Chưa có lần check thứ hạng nào.</p>')
    return P


def _local(d, client: bool) -> list[str]:
    lo = d.get("local")
    if not ok(lo) or not lo:
        return []
    now, prev = lo["now"], lo["prev"]
    P = ["<h2 class='pb'>Local SEO</h2>"]
    rv, rvp = lo["reviews"], lo["reviews_prev"]
    cards = [kpi("Lượt xem hồ sơ", n(now.get("views")), ch(now.get("views"), prev.get("views")),
                 f"kỳ trước {n(prev.get('views'))}"),
             kpi("Cuộc gọi", n(now.get("CALL_CLICKS")), ch(now.get("CALL_CLICKS"), prev.get("CALL_CLICKS")),
                 f"kỳ trước {n(prev.get('CALL_CLICKS'))}"),
             kpi("Chỉ đường", n(now.get("BUSINESS_DIRECTION_REQUESTS")),
                 ch(now.get("BUSINESS_DIRECTION_REQUESTS"), prev.get("BUSINESS_DIRECTION_REQUESTS")),
                 f"kỳ trước {n(prev.get('BUSINESS_DIRECTION_REQUESTS'))}"),
             kpi("Đánh giá mới", n(rv["total"]), ch(rv["total"], rvp["total"]),
                 f"điểm TB {n(rv['avg'], 2)}" if rv.get("avg") else "")]
    pk = lo.get("pack") or {}
    if pk.get("with_pack"):
        cards.append(kpi("Top 3 Bản đồ", f"{pk['in_top3']}/{pk['with_pack']}", "", "từ khóa có khối Bản đồ"))
    P.append('<div class="kpis">' + "".join(cards) + "</div>")
    if len(lo["rows"]) > 1:
        P.append("<h3>Theo chi nhánh</h3>" + table(
            ["Chi nhánh", "Lượt xem", "Cuộc gọi", "Chỉ đường", "Click website", "Đánh giá mới", "Điểm TB"],
            [[esc(r["short"]), n(r["views"]), n(r["calls"]), n(r["directions"]), n(r["web"]),
              n(r["reviews"]["total"]), n(r["reviews"]["avg"], 2) if r["reviews"]["avg"] else "–"]
             for r in lo["rows"]]))
    gs = [(lo["group_titles"][k], g) for k, g in lo["groups"].items() if g["total"]]
    if gs:
        P.append("<h3>Tiêu chuẩn Local SEO</h3>" + table(
            ["Nhóm", "Đạt", "Cần sửa", "Nên sửa", "Kiểm tra tay"],
            [[esc(t_), f"{g['pass']}/{g['total']}"] + [n(g[k]) if g[k] else "–" for k in ("critical", "should", "check")]
             for t_, g in gs]))
    if not client and lo.get("todos"):
        lv = {"high": f'<span style="color:{RED}">Cần sửa</span>', "medium": f'<span style="color:{AMBER}">Nên sửa</span>'}
        P.append("<h3>Mục chưa đạt</h3>" + table(
            ["Mục", "Mức", "Chi tiết"], [[esc(x["title"]), lv[x["level"]], esc(x["n"] or x["detail"])]
                                         for x in lo["todos"]], num=False))
    return P


def _tech(d) -> list[str]:
    P = ["<h2>Index Google</h2>"]
    ix = d.get("index")
    cards = []
    if ok(ix) and ix and ix.get("total"):
        cards.append(kpi("URL đã index", n(ix["ok"]), "", f"trên {n(ix['total'])} URL đã kiểm tra"))
        cards.append(kpi("Chưa index cần xem", n(ix["fix"])))
    if cards:
        P.append('<div class="kpis">' + "".join(cards) + "</div>")
    if ok(ix) and ix and ix.get("rows"):
        P.append("<h3>Lý do chưa index nhiều nhất</h3>" + table(["Lý do", "Số URL"],
                                                                 [[esc(c), n(k)] for c, k in ix["rows"]]))
    return P if len(P) > 1 else []


def _plan(d, client: bool) -> list[str]:
    rep, o = d["rep"], d.get("okr")
    nxt = (o.get("period") or {}).get("next") if ok(o) and o else None
    if not (rep.plan or "").strip() and not nxt:
        return []
    P = ["<h2 class='pb'>Kế hoạch tháng sau</h2>"]
    if (rep.plan or "").strip():
        P.append(f'<div class="md">{to_html(rep.plan, shift=2)}</div>')
    if nxt:
        from . import okr as O
        P.append("<h3>Hạng mục OKR đến lịch tháng sau</h3>" + table(
            ["ID", "Hạng mục", "Thời gian", "Trạng thái"] + ([] if client else ["PIC"]),
            [[esc(i["code"]), esc(i["title"]),
              f"{vd(i['start'])[:5]} – {vd(i['end'])[:5]}" if i.get("start") and i.get("end") else "–",
              esc(O.STATUS_LABEL.get(i["status"], i.get("status_raw") or "–"))]
             + ([] if client else [esc(i.get("pic"))]) for i in nxt], num=False))
    return P


# ---------------------------------------------------------------- ghép + in
SECTIONS = [("summary", "Tóm tắt"), ("note", "Nhận xét"), ("okr", "Công việc & OKR"), ("gsc", "Search Console"),
            ("ga4", "GA4 & chuyển đổi"), ("ai", "AI Search"), ("rank", "Thứ hạng từ khóa"),
            ("local", "Local SEO"), ("tech", "Index Google"), ("plan", "Kế hoạch tháng sau")]
KEYS = [k for k, _ in SECTIONS]


def saved_sections(con, site: str, audience: str) -> list[str]:
    """Các phần đã chọn ở lần xuất trước của dự án (theo từng bản); chưa chọn lần nào thì đủ mọi phần."""
    from .report import get_note
    raw = get_note(con, site, f"pdf_sections:{audience}")
    keys = [k for k in raw.split(",") if k in KEYS] if raw else []
    return keys or list(KEYS)


def save_sections(con, site: str, audience: str, keys: list[str], user: str) -> None:
    from .report import save_note
    save_note(con, site, f"pdf_sections:{audience}", ",".join(k for k in KEYS if k in keys), user)


def build_html(d: dict, project: str, site: str, audience: str = "internal", sections=None) -> str:
    """sections: các khóa trong KEYS muốn in; None = tất cả."""
    client = audience == "client"
    on = set(KEYS if sections is None else sections)
    d["site"] = site
    rep = d["rep"]
    (ws, we), (ps, pe) = d["cur"], d["prev"]
    P = [f'<div class="head"><div><div class="lab">BÁO CÁO THÁNG {ws:%m/%Y} · '
         f'{"BẢN GỬI KHÁCH HÀNG" if client else "NỘI BỘ"}</div><h1>{esc(project)} · '
         f'{esc(site.replace("https://", "").rstrip("/"))}</h1><div class="muted">{vd(ws)[:5]} – {vd(we)} so với '
         f'{vd(ps)[:5]} – {vd(pe)}</div></div><div class="tag">Xuất ngày {date.today():%d/%m/%Y}<br>Search Console '
         f'đến {vd(rep.data_until)}</div></div>']
    if "summary" in on:
        P.append("<h2>Tóm tắt</h2><div class='box'><ul>" + "".join(f"<li>{x}</li>" for x in _summary(d, site))
                 + "</ul></div>")
    if "note" in on and (rep.note or "").strip():
        P.append(f'<h2>Nhận xét</h2><div class="md">{to_html(rep.note, shift=2)}</div>')
    parts = {"okr": lambda: _okr(d, client), "gsc": lambda: _gsc(d, site), "ga4": lambda: _ga4(d, site),
             "ai": lambda: _ai(d), "rank": lambda: _rank_bl(d, site), "local": lambda: _local(d, client), "tech": lambda: _tech(d),
             "plan": lambda: _plan(d, client)}
    for key, fn in parts.items():
        if key in on:
            P.extend(fn())
    first = next((i for i, x in enumerate(P[1:], 1) if x.startswith("<h2")), None)
    if first is not None:  # phần đầu tiên đứng ngay dưới tiêu đề: không sang trang mới
        P[first] = P[first].replace("<h2 class='pb'>", "<h2>", 1)
    P.append(f'<p class="note" style="margin-top:14px;border-top:1px solid {LINE};padding-top:6px">Nguồn: Google '
             "Search Console, Google Analytics 4, Google Business Profile, "
             "dữ liệu thứ hạng và OKR trong tool SEO Report.</p>")
    return (f"<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>Báo cáo tháng {ws:%m/%Y} "
            f"{esc(project)}</title><style>{CSS}</style></head><body>{''.join(P)}</body></html>")


def browser_path() -> str | None:
    return next((p for p in BROWSERS if Path(p).exists()), None)


def html_to_pdf(doc: str) -> bytes:
    exe = browser_path()
    if not exe:
        raise RuntimeError("Máy chạy tool chưa có Chrome hoặc Edge để in PDF.")
    with tempfile.TemporaryDirectory() as tmp:
        hp, out = Path(tmp) / "report.html", Path(tmp) / "report.pdf"
        hp.write_text(doc, encoding="utf-8")
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={Path(tmp) / 'profile'}", f"--print-to-pdf={out}", hp.as_uri()],
                       check=True, capture_output=True, timeout=180)
        return out.read_bytes()


def build_pdf(cfg, con, rep, project: str, audience: str = "internal", sections=None) -> bytes:
    from .report_pdf_data import collect
    return html_to_pdf(build_html(collect(cfg, con, rep), project, cfg.site_url, audience, sections))


def filename(rep, project: str, audience: str) -> str:
    import re
    import unicodedata
    slug = unicodedata.normalize("NFD", project.replace("Đ", "D").replace("đ", "d")).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", slug).strip("-") or "du-an"
    return f"Bao-cao-tong-hop_{slug}_{rep.week[0]:%Y-%m}" + ("_khach-hang" if audience == "client" else "")
