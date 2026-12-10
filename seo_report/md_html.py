"""Markdown gọn → HTML cho báo cáo PDF: tiêu đề (#–####), bảng |…|, danh sách - và 1., **đậm**, `code`,
<badge color="…">…</badge>. Chữ được escape trước, nên nội dung người dùng dán vào không chèn được HTML."""
import html
import re

BADGE = {"success": ("#15803D", "#DCFCE7"), "info": ("#2563EB", "#DBEAFE"), "danger": ("#B91C1C", "#FEE2E2"),
         "warning": ("#B45309", "#FEF3C7")}


def inline(s: str) -> str:
    out = []
    for p in re.split(r"(`[^`]+`)", s):
        if len(p) > 1 and p.startswith("`") and p.endswith("`"):
            out.append(f"<code>{html.escape(p[1:-1])}</code>")
            continue
        p = html.escape(p, quote=False)
        p = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", p)
        p = re.sub(r"&lt;badge color=\"(\w+)\"&gt;(.+?)&lt;/badge&gt;",
                   lambda m: '<span class="badge" style="color:{0};background:{1}">{2}</span>'.format(
                       *BADGE.get(m.group(1), ("#1C1917", "#F5F5F4")), m.group(2)), p)
        p = re.sub(r"&lt;text[^&]*&gt;(.+?)&lt;/text&gt;", r'<span class="src">\1</span>', p)
        out.append(p)
    return "".join(out)


def to_html(text: str, shift: int = 0) -> str:
    """`shift`: hạ cấp tiêu đề (# → h(1+shift)) để nằm dưới tiêu đề mục của báo cáo."""
    lines = (text or "").replace("\r\n", "\n").splitlines()
    body, i = [], 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            i += 1
            continue
        m = re.match(r"^(#{1,4}) (.+)", ln)
        if m:
            lvl = min(len(m.group(1)) + shift, 6)
            body.append(f"<h{lvl}>{inline(m.group(2))}</h{lvl}>")
            i += 1
            continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip().strip("|").split("|"))
                i += 1
            spec = rows[1] if len(rows) > 1 and all(re.fullmatch(r"\s*:?-{2,}:?\s*", c) for c in rows[1]) else None
            head, data = rows[0], rows[2:] if spec else rows[1:]
            al = ["right" if s.strip().endswith(":") else "left" for s in spec] if spec else ["left"] * len(head)
            th = "".join(f'<th style="text-align:{a}">{inline(h.strip())}</th>' for h, a in zip(head, al))
            tb = "".join("<tr>" + "".join(f'<td style="text-align:{a}">{inline(c.strip())}</td>'
                                          for c, a in zip(r, al)) + "</tr>" for r in data)
            body.append(f"<table><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table>")
            continue
        if re.match(r"^\s*[-*•] ", ln):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*•] ", lines[i]):
                items.append(f"<li>{inline(re.sub(r'^\s*[-*•] ', '', lines[i]).strip())}</li>")
                i += 1
            body.append("<ul>" + "".join(items) + "</ul>")
            continue
        if re.match(r"^\d+[.)] ", ln):
            items = []
            while i < len(lines) and re.match(r"^\d+[.)] ", lines[i]):
                items.append(f"<li>{inline(re.sub(r'^\d+[.)] ', '', lines[i]).strip())}</li>")
                i += 1
            body.append("<ol>" + "".join(items) + "</ol>")
            continue
        para = [ln.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4} |\s*\||\s*[-*•] |\d+[.)] )", lines[i]):
            para.append(lines[i].strip())
            i += 1
        body.append(f"<p>{'<br>'.join(inline(x) for x in para)}</p>")
    return "".join(body)
