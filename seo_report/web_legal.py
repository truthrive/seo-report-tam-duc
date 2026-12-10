"""Trang công khai (không cần đăng nhập) cho Google OAuth verification: Chính sách quyền riêng tư (/privacy) và Điều
khoản sử dụng (/terms), tiếng Việt + English (?lang=en). Trang HTML tĩnh, nhẹ, không cần kết nối websocket.

Nội dung phải khớp cách tool dùng dữ liệu thật (google_login.py: openid + email; user_google.py: Search Console và
Google Analytics chỉ đọc; disconnect thu hồi token). Đổi cách dùng dữ liệu Google thì sửa trang này."""
from html import escape

UPDATED = {"vi": "Cập nhật lần cuối: 27/11/2026", "en": "Last updated: November 27, 2026"}
APP = "TruThrive SEO Report"
OWNER = "TruThrive"

PRIVACY = {
    "vi": ("Chính sách quyền riêng tư", [
        ("Giới thiệu", [
            f"{APP} (“tool”, tại {{site}}) là công cụ báo cáo SEO do {OWNER} vận hành cho đội SEO và khách hàng của "
            f"{OWNER}. Chính sách này giải thích tool thu thập dữ liệu gì, dùng vào việc gì và bạn kiểm soát dữ liệu "
            "của mình thế nào."]),
        ("Dữ liệu tool thu thập", [
            "<b>Đăng nhập bằng Google:</b> chỉ lấy địa chỉ email Google của bạn (quyền <code>openid</code>, "
            "<code>email</code>) để nhận ra bạn và áp đúng quyền xem / sửa.",
            "<b>Kết nối Google (trang “Google của tôi”), chỉ khi bạn tự bấm và đồng ý:</b> quyền <b>chỉ đọc</b> Google "
            "Search Console (<code>webmasters.readonly</code>) và Google Analytics (<code>analytics.readonly</code>). "
            "Tool dùng quyền này để liệt kê website / tài sản bạn có và lấy số liệu của những website bạn chọn thêm "
            "vào tool: lượt click, lượt hiển thị, vị trí, truy vấn tìm kiếm, trang, phiên truy cập theo kênh. Tool "
            "không sửa, không xóa và không ghi gì lên tài khoản Google của bạn.",
            "<b>Dữ liệu khi dùng tool:</b> tên hiển thị, nhóm quyền, ghi chú, việc đã đánh dấu và nhật ký thao tác "
            "(ai làm gì, lúc nào) để đội SEO phối hợp và kiểm tra lại."]),
        ("Tool dùng dữ liệu vào việc gì", [
            "Chỉ để hiển thị báo cáo, biểu đồ, cảnh báo và gợi ý việc SEO cho chính bạn và những người bạn (hoặc "
            "Owner / Admin của dự án) cấp quyền xem dự án đó.",
            "Khi bạn bấm các nút AI trong tool (ví dụ “Bản tin AI”), một phần số liệu tổng hợp của dự án được gửi qua "
            "API tới nhà cung cấp mô hình AI chỉ để viết nội dung bạn yêu cầu. Dữ liệu không được dùng để huấn luyện "
            "mô hình AI tổng quát.",
            "Tool <b>không</b> bán dữ liệu, <b>không</b> dùng dữ liệu cho quảng cáo, <b>không</b> cho bên khác đọc dữ "
            "liệu Google của bạn ngoài những người bạn đã cấp quyền."]),
        ("Cam kết Limited Use với dữ liệu Google", [
            f"{APP}'s use and transfer to any other app of information received from Google APIs will adhere to the "
            "<a href=\"https://developers.google.com/terms/api-services-user-data-policy\" rel=\"noopener\">Google API "
            "Services User Data Policy</a>, including the Limited Use requirements.",
            "(Việc tool dùng và chuyển dữ liệu nhận từ Google API tuân theo Chính sách dữ liệu người dùng của Google API "
            "Services, gồm các yêu cầu Limited Use.)"]),
        ("Lưu trữ và bảo mật", [
            f"Dữ liệu lưu trên máy chủ do {OWNER} quản lý. Kết nối tới tool luôn qua HTTPS. Mã truy cập Google (token) "
            "của mỗi người được lưu riêng trên máy chủ, chỉ máy chủ dùng để gọi Google API, không hiện ra trình duyệt.",
            "Chỉ người được cấp quyền vào dự án mới xem được số liệu của dự án đó."]),
        ("Chia sẻ dữ liệu", [
            "Tool không chia sẻ dữ liệu với bên thứ ba, trừ: nhà cung cấp hạ tầng và nhà cung cấp mô hình AI xử lý dữ "
            "liệu thay mặt tool (như mục trên), hoặc khi pháp luật bắt buộc."]),
        ("Thời gian lưu và xóa dữ liệu", [
            "Bạn có thể <b>ngắt kết nối Google bất cứ lúc nào</b> ở trang “Google của tôi”: tool thu hồi quyền với "
            "Google và xóa token ngay. Bạn cũng có thể gỡ quyền tại "
            "<a href=\"https://myaccount.google.com/permissions\" rel=\"noopener\">myaccount.google.com/permissions</a>.",
            "Số liệu đã lấy được giữ theo dự án để xem lịch sử báo cáo. Muốn xóa hẳn dữ liệu của bạn hoặc của một "
            "website, gửi email tới địa chỉ ở mục Liên hệ; tool xóa trong vòng 30 ngày."]),
        ("Cookie", [
            "Tool chỉ dùng cookie cần thiết để giữ phiên đăng nhập và lựa chọn giao diện. Không dùng cookie quảng cáo "
            "hay theo dõi."]),
        ("Thay đổi chính sách", [
            "Khi chính sách thay đổi, trang này được cập nhật kèm ngày cập nhật. Thay đổi lớn về cách dùng dữ liệu "
            "Google sẽ được báo trong tool trước khi áp dụng."]),
        ("Liên hệ", ["Mọi câu hỏi hoặc yêu cầu về dữ liệu: {email}."]),
    ]),
    "en": ("Privacy Policy", [
        ("Introduction", [
            f"{APP} (the “tool”, at {{site}}) is an SEO reporting tool operated by {OWNER} for its SEO team and "
            "clients. This policy explains what data the tool collects, how it is used and how you control it."]),
        ("Data we collect", [
            "<b>Sign in with Google:</b> only your Google email address (scopes <code>openid</code>, <code>email</code>), "
            "used to identify you and apply your view / edit permissions.",
            "<b>Connect Google (the “My Google” page), only when you choose to and consent:</b> <b>read-only</b> access "
            "to Google Search Console (<code>webmasters.readonly</code>) and Google Analytics "
            "(<code>analytics.readonly</code>). The tool uses this access to list the sites / properties you own and to "
            "read data for the sites you add to the tool: clicks, impressions, positions, search queries, pages and "
            "sessions by channel. The tool never modifies, deletes or writes anything in your Google account.",
            "<b>Usage data:</b> display name, role, notes, tasks you mark and an activity log (who did what and when) "
            "so the SEO team can coordinate and audit work."]),
        ("How we use data", [
            "Only to show reports, charts, alerts and SEO task suggestions to you and to the people you (or the "
            "project's Owner / Admin) grant access to that project.",
            "When you press an AI button in the tool (for example “AI Brief”), part of the project's aggregated data is "
            "sent through an API to an AI model provider solely to generate the content you requested. This data is "
            "not used to train generalized AI models.",
            "We do <b>not</b> sell data, do <b>not</b> use it for advertising, and do <b>not</b> let anyone read your "
            "Google data other than the people you have granted access."]),
        ("Limited Use disclosure", [
            f"{APP}'s use and transfer to any other app of information received from Google APIs will adhere to the "
            "<a href=\"https://developers.google.com/terms/api-services-user-data-policy\" rel=\"noopener\">Google API "
            "Services User Data Policy</a>, including the Limited Use requirements."]),
        ("Storage and security", [
            f"Data is stored on servers managed by {OWNER}. All connections to the tool use HTTPS. Each user's Google "
            "access token is stored separately on the server, used only server-side to call Google APIs, and never "
            "exposed to the browser.",
            "Only people granted access to a project can see that project's data."]),
        ("Sharing", [
            "We do not share data with third parties, except infrastructure and AI model providers processing data on "
            "the tool's behalf (as described above), or when required by law."]),
        ("Retention and deletion", [
            "You can <b>disconnect Google at any time</b> on the “My Google” page: the tool revokes its access with "
            "Google and deletes the token immediately. You can also remove access at "
            "<a href=\"https://myaccount.google.com/permissions\" rel=\"noopener\">myaccount.google.com/permissions</a>.",
            "Data already retrieved is kept per project so report history stays available. To have your data or a "
            "site's data permanently deleted, email the address under Contact; we delete it within 30 days."]),
        ("Cookies", [
            "The tool only uses cookies needed to keep you signed in and remember interface choices. No advertising or "
            "tracking cookies."]),
        ("Changes", [
            "When this policy changes, this page is updated with a new date. Material changes to how Google data is "
            "used will be announced in the tool before they take effect."]),
        ("Contact", ["Questions or data requests: {email}."]),
    ]),
}

TERMS = {
    "vi": ("Điều khoản sử dụng", [
        ("Dịch vụ", [
            f"{APP} (tại {{site}}) là công cụ báo cáo và theo dõi SEO do {OWNER} cung cấp cho đội SEO và khách hàng của "
            f"{OWNER}. Khi dùng tool, bạn đồng ý với các điều khoản này và "
            "<a href=\"/privacy\">Chính sách quyền riêng tư</a>."]),
        ("Tài khoản và quyền truy cập", [
            "Tài khoản do Owner / Admin của tool cấp hoặc duyệt. Bạn giữ an toàn cho tài khoản Google / mật khẩu của "
            "mình và không chia sẻ quyền truy cập cho người khác.",
            "Quyền xem / sửa từng dự án do Owner / Admin quyết định và có thể thay đổi hoặc thu hồi bất cứ lúc nào."]),
        ("Kết nối Google", [
            "Bạn chỉ kết nối tài khoản Google và thêm những website, tài sản Google Analytics mà bạn có quyền hợp pháp. "
            "Tool chỉ đọc số liệu; bạn có thể ngắt kết nối bất cứ lúc nào ở trang “Google của tôi”.",
            "Việc dùng Google API tuân theo điều khoản của Google; quyền truy cập có thể ngừng nếu Google thay đổi hoặc "
            "thu hồi."]),
        ("Quyền sở hữu dữ liệu", [
            f"Dữ liệu website của bạn vẫn thuộc về bạn. {OWNER} chỉ dùng dữ liệu để vận hành tool theo Chính sách quyền "
            "riêng tư."]),
        ("Sử dụng hợp lệ", [
            "Không dùng tool để truy cập trái phép dữ liệu của người khác, dò quét hệ thống, phá hoại hay làm quá tải "
            "dịch vụ. Tài khoản vi phạm có thể bị khóa."]),
        ("Số liệu và nội dung AI", [
            "Số liệu lấy từ nguồn bên ngoài (Google và các nhà cung cấp dữ liệu SEO) và có thể chậm, thiếu hoặc khác "
            "với giao diện gốc. Nhận định do AI viết chỉ để tham khảo. Tool không bảo đảm thứ hạng, lượng truy cập hay "
            "doanh thu."]),
        ("Giới hạn trách nhiệm", [
            f"Tool được cung cấp theo hiện trạng. Trong phạm vi pháp luật cho phép, {OWNER} không chịu trách nhiệm cho "
            "thiệt hại gián tiếp phát sinh từ việc dùng hoặc không dùng được tool."]),
        ("Tạm ngưng và chấm dứt", [
            f"{OWNER} có thể bảo trì, thay đổi hoặc ngừng một phần dịch vụ. Bạn có thể ngừng dùng tool và yêu cầu xóa "
            "dữ liệu bất cứ lúc nào theo Chính sách quyền riêng tư."]),
        ("Thay đổi điều khoản", [
            "Điều khoản có thể được cập nhật; ngày cập nhật ghi ở đầu trang. Tiếp tục dùng tool nghĩa là bạn đồng ý với "
            "bản mới."]),
        ("Luật áp dụng", ["Điều khoản này theo pháp luật Việt Nam."]),
        ("Liên hệ", ["{email}"]),
    ]),
    "en": ("Terms of Service", [
        ("The service", [
            f"{APP} (at {{site}}) is an SEO reporting and monitoring tool provided by {OWNER} to its SEO team and clients. "
            "By using the tool you agree to these terms and the <a href=\"/privacy?lang=en\">Privacy Policy</a>."]),
        ("Accounts and access", [
            "Accounts are created or approved by the tool's Owner / Admin. Keep your Google account / password secure "
            "and do not share your access with others.",
            "View / edit permissions for each project are set by the Owner / Admin and may be changed or revoked at "
            "any time."]),
        ("Connecting Google", [
            "Only connect Google accounts and add sites or Google Analytics properties you are legally entitled to "
            "access. The tool only reads data; you can disconnect at any time on the “My Google” page.",
            "Use of Google APIs is subject to Google's terms; access may stop if Google changes or revokes it."]),
        ("Data ownership", [
            f"Your site data remains yours. {OWNER} uses it only to operate the tool as described in the Privacy "
            "Policy."]),
        ("Acceptable use", [
            "Do not use the tool to access other people's data without authorization, probe or attack systems, or "
            "overload the service. Accounts that violate this may be suspended."]),
        ("Data and AI content", [
            "Data comes from external sources (Google and SEO data providers) and may be delayed, incomplete or differ "
            "from the original interfaces. AI-written insights are for reference only. The tool does not guarantee "
            "rankings, traffic or revenue."]),
        ("Limitation of liability", [
            f"The tool is provided as is. To the extent permitted by law, {OWNER} is not liable for indirect damages "
            "arising from the use of or inability to use the tool."]),
        ("Suspension and termination", [
            f"{OWNER} may maintain, change or discontinue parts of the service. You may stop using the tool and request "
            "deletion of your data at any time under the Privacy Policy."]),
        ("Changes", [
            "These terms may be updated; the date at the top shows the latest version. Continued use means you accept "
            "the updated terms."]),
        ("Governing law", ["These terms are governed by the laws of Vietnam."]),
        ("Contact", ["{email}"]),
    ]),
}

CSS = """
:root { --ink: #1F221E; --muted: #6B6A5E; --line: #E7E5DC; --bg: #F3F2ED; --green: #1E7C31; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.65 'Be Vietnam Pro', 'Segoe UI', sans-serif; }
.wrap { max-width: 760px; margin: 0 auto; padding: 32px 16px 64px; }
.top { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 20px; }
.brand { font-weight: 700; font-size: 15px; color: var(--ink); text-decoration: none; }
.lang { display: inline-flex; background: #fff; border: 1px solid var(--line); border-radius: 999px; padding: 3px; }
.lang a { padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 600; color: var(--muted);
  text-decoration: none; min-height: 32px; display: inline-flex; align-items: center; }
.lang a[aria-current] { background: var(--ink); color: #fff; }
main { background: #fff; border: 1px solid var(--line); border-radius: 16px; padding: 28px 28px 20px; }
h1 { font-size: 28px; line-height: 1.25; margin: 0 0 4px; letter-spacing: -0.02em; }
.upd { color: var(--muted); font-size: 13.5px; margin: 0 0 18px; }
h2 { font-size: 17px; margin: 24px 0 6px; }
p { margin: 0 0 10px; }
code { font-size: 13.5px; background: #F3F2ED; border-radius: 6px; padding: 1px 6px; }
a { color: var(--green); }
a:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; border-radius: 4px; }
footer { margin-top: 18px; font-size: 13.5px; color: var(--muted); display: flex; gap: 16px; flex-wrap: wrap; }
@media (max-width: 600px) { main { padding: 20px 16px 12px; } h1 { font-size: 24px; } }
"""


def page(kind: str, lang: str, site: str, email: str) -> str:
    """HTML đầy đủ của /privacy hoặc /terms."""
    lang = "en" if lang == "en" else "vi"
    title, sections = (PRIVACY if kind == "privacy" else TERMS)[lang]
    path = "/privacy" if kind == "privacy" else "/terms"
    site_s = escape(site or "SEO Report")
    mail = (f'<a href="mailto:{escape(email)}">{escape(email)}</a>' if email
            else ("(email liên hệ đang cập nhật)" if lang == "vi" else "(contact email coming soon)"))
    body = []
    for head, paras in sections:
        body.append(f"<h2>{escape(head)}</h2>")
        for p in paras:  # đoạn văn viết sẵn trong file này (có thẻ <b>, <a>, <code>); chỉ chèn site / email đã escape
            body.append("<p>" + p.replace("{site}", site_s).replace("{email}", mail) + "</p>")
    other = "/terms" if kind == "privacy" else "/privacy"
    other_t = {("privacy", "vi"): "Điều khoản sử dụng", ("privacy", "en"): "Terms of Service",
               ("terms", "vi"): "Chính sách quyền riêng tư", ("terms", "en"): "Privacy Policy"}[(kind, lang)]
    q = "?lang=en" if lang == "en" else ""
    vi_cur = ' aria-current="page"' if lang == "vi" else ""
    en_cur = ' aria-current="page"' if lang == "en" else ""
    return f"""<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · {APP}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head>
<body><div class="wrap">
<div class="top"><a class="brand" href="/">{APP}</a>
<nav class="lang" aria-label="Ngôn ngữ / Language"><a href="{path}" hreflang="vi"{vi_cur}>Tiếng Việt</a>
<a href="{path}?lang=en" hreflang="en"{en_cur}>English</a></nav></div>
<main><h1>{escape(title)}</h1><p class="upd">{UPDATED[lang]}</p>
{''.join(body)}
</main>
<footer><a href="{other}{q}">{other_t}</a><a href="/">{APP}</a></footer>
</div></body></html>"""
