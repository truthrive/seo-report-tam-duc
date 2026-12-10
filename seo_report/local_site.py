"""Trang chi nhánh trên website (miễn phí, chỉ đọc trang công khai): tìm trang của từng hồ sơ Google Maps và so thông
tin trên trang với hồ sơ.

- Trang ứng viên: link website của từng hồ sơ (bỏ tham số), các URL loại "Cửa hàng" của dự án, trang chủ.
- Ghép trang với hồ sơ: trang có schema cửa hàng mang số điện thoại của hồ sơ → trang có số điện thoại trong HTML →
  link website của hồ sơ. Một trang liệt kê nhiều chi nhánh thì lấy đúng đối tượng schema có số của chi nhánh.
- Lưu mỗi hồ sơ một dòng (`local_pages`): trang đã ghép, schema cửa hàng, số / địa chỉ / tên có trong HTML không,
  có link tel: và bản đồ nhúng không (dùng cho Giai đoạn 3). Chạy cùng lúc lấy số Local SEO.
"""
import json
import math
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request

from . import safe_fetch as SF
from .local_pack import phone_key
from .local_signals import fold

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SEOReportBot/1.0; noi-bo)",
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Encoding": "gzip",
    "Accept-Language": "vi-VN,vi;q=0.9",
}
JSONLD = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", re.S | re.I)
LOCAL_TYPES = {
    "LocalBusiness", "Store", "Restaurant", "FoodEstablishment", "CafeOrCoffeeShop", "Bakery", "BarOrPub",
    "FastFoodRestaurant", "IceCreamShop", "Dentist", "MedicalBusiness", "MedicalClinic", "Hospital", "Pharmacy",
    "Physician", "Optician", "VeterinaryCare", "AutomotiveBusiness", "AutoRepair", "AutoDealer", "AutoWash",
    "AutoBodyShop", "AutoPartsStore", "MotorcycleDealer", "MotorcycleRepair", "GasStation", "BeautySalon",
    "HealthAndBeautyBusiness", "DaySpa", "HairSalon", "NailSalon", "TattooParlor", "Hotel", "LodgingBusiness",
    "Hostel", "Motel", "Resort", "BedAndBreakfast", "RealEstateAgent", "TravelAgency", "ProfessionalService",
    "LegalService", "Attorney", "Notary", "AccountingService", "FinancialService", "BankOrCreditUnion",
    "InsuranceAgency", "HomeAndConstructionBusiness", "Electrician", "Plumber", "GeneralContractor", "HVACBusiness",
    "HousePainter", "Locksmith", "RoofingContractor", "MovingCompany", "SelfStorage", "SportsActivityLocation",
    "ExerciseGym", "EntertainmentBusiness", "ChildCare", "EmploymentAgency", "ShoppingCenter", "DryCleaningOrLaundry",
    "InternetCafe", "Library", "RecyclingCenter", "TouristInformationCenter", "EmergencyService", "GovernmentOffice",
    "Florist", "PawnShop", "TireShop", "HobbyShop",
}


def _objects(x) -> list[dict]:
    out = []
    if isinstance(x, dict):
        out.append(x)
        for v in x.values():
            out += _objects(v)
    elif isinstance(x, list):
        for v in x:
            out += _objects(v)
    return out


def _types(o: dict) -> set[str]:
    t = o.get("@type") or []
    return set(t if isinstance(t, list) else [t])


MAX_PAGES = 60
MAX_GEO_M = 200

SCHEMA = """CREATE TABLE IF NOT EXISTS local_pages (
    location TEXT PRIMARY KEY,
    url TEXT,                      -- trang đã ghép; NULL: không tìm thấy
    match TEXT,                    -- schema | html | website
    data TEXT NOT NULL DEFAULT '{}',
    fetched_at TEXT NOT NULL
)"""

TEL = re.compile(r'href=["\']tel:([^"\']+)["\']', re.I)
# Bản đồ nhúng: thẻ iframe Google Maps, hoặc link maps/embed trong dữ liệu trang để JS vẽ ra (Next.js, lazy-load).
MAP = re.compile(r'<iframe[^>]+src=["\'][^"\']*(?:google\.[a-z.]+/maps|maps\.google\.)|google\.[a-z.]+/maps/embed', re.I)
RUNS = re.compile(r"\d{8,}")
TAGS = re.compile(r"<(script|style|noscript)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)
META = re.compile(r"<meta\s[^>]*>", re.I)
LINK = re.compile(r"<link\s[^>]*>", re.I)
ATTR = re.compile(r'([a-zA-Z-]+)\s*=\s*["\']([^"\']*)["\']')
SHINGLE = 5            # độ dài cụm từ khi so nội dung hai trang
MAX_SIMILAR = 0.8      # giống nhau hơn mức này: coi là trang sao chép, chỉ đổi tên quận
CITIES = ("hochiminh", "tphcm", "hcm", "hanoi", "danang", "haiphong", "cantho", "vietnam", "saigon")


def ensure(con: sqlite3.Connection) -> None:
    con.execute(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_url(u: str) -> str:
    """Bỏ tham số (UTM…) và #: trang thật mà hồ sơ trỏ tới."""
    p = urlsplit((u or "").strip())
    return urlunsplit((p.scheme, p.netloc, p.path or "/", "", "")) if p.scheme in ("http", "https") else ""


def _addr(a) -> str:
    a = a[0] if isinstance(a, list) and a else a
    if isinstance(a, dict):
        return ", ".join(str(a[f]) for f in ("streetAddress", "addressLocality", "addressRegion") if a.get(f))
    return str(a or "")


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parse(html: str) -> dict:
    """{"shops": [{type, name, phone, address, lat, lng}], "phones": [số trong HTML], "text": chữ đã bỏ dấu,
    "tel": có link tel:, "map": có bản đồ Google nhúng}."""
    objs = []
    for block in JSONLD.findall(html):
        try:
            objs += _objects(json.loads(block.strip()))
        except ValueError:
            continue
    shops = []
    for o in objs:
        ts = _types(o)
        local = sorted(t for t in ts if isinstance(t, str) and (t in LOCAL_TYPES or t.endswith("Store")))
        if not local:
            continue
        geo = o.get("geo") if isinstance(o.get("geo"), dict) else {}
        shops.append({"type": local[0], "name": str(o.get("name") or ""), "phone": phone_key(o.get("telephone")),
                      "address": _addr(o.get("address")), "lat": _num(geo.get("latitude")),
                      "lng": _num(geo.get("longitude"))})
    text = unescape(TAGS.sub(" ", html))
    joined = re.sub(r"(?<=\d)[\s.\-()]+(?=\d)", "", text)  # "0283 999.888" → "0283999888"
    phones = set(RUNS.findall(joined)[:300]) | {phone_key(t) for t in TEL.findall(html)}
    noindex, canonical = False, ""
    for tag in META.findall(html):
        a = {k.lower(): v for k, v in ATTR.findall(tag)}
        if a.get("name", "").lower() in ("robots", "googlebot") and "noindex" in a.get("content", "").lower():
            noindex = True
    for tag in LINK.findall(html):
        a = {k.lower(): v for k, v in ATTR.findall(tag)}
        if a.get("rel", "").lower() == "canonical" and not canonical:
            canonical = unescape(a.get("href", "")).strip()

    def first(rx) -> str:
        m = rx.search(html)
        return " ".join(unescape(TAGS.sub(" ", m.group(1))).split()) if m else ""
    return {"shops": shops, "phones": sorted(p for p in phones if p), "text": fold(text), "tel": bool(TEL.search(html)),
            "map": bool(MAP.search(html)), "title": first(TITLE), "h1": first(H1), "noindex": noindex,
            "canonical": canonical, "shingles": shingles(text)}


def has_phone(runs: list[str], ph: str) -> bool:
    """Số của hồ sơ có trong các dãy số trên trang không (bỏ số 0 / 84 đầu: "+84 283…" và "0283…" đều khớp). Dãy số
    trên trang có thể dính với số đứng cạnh ("… 29 0283 999 888 328") nên so theo chuỗi con."""
    return len(ph) >= 9 and any(ph[1:] in r for r in runs)


def shingles(text: str) -> set[int]:
    """Các cụm SHINGLE từ liền nhau (băm) của chữ trên trang: để đo hai trang giống nhau bao nhiêu."""
    w = re.findall(r"\w+", text.lower())
    return {hash(" ".join(w[i:i + SHINGLE])) for i in range(max(0, len(w) - SHINGLE + 1))}


def similarity(a: set[int], b: set[int]) -> float:
    """Phần nội dung của trang nhỏ hơn có ở trang kia (0–1)."""
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def fetch(url: str, timeout: int = 20) -> tuple:
    """(mã trả về, URL cuối, HTML, header X-Robots-Tag); lỗi mạng: (None, url, "", "")."""
    try:
        resp = SF.OPEN.open(Request(url, headers=HEADERS), timeout=timeout)  # chỉ tới địa chỉ công khai
        return (resp.status, resp.geturl(), SF.read_body(resp, 3_000_000).decode("utf-8", "ignore"),
                resp.headers.get("X-Robots-Tag") or "")
    except Exception as e:  # noqa: BLE001
        return getattr(e, "code", None), url, "", ""


def candidates(con, site: str, locs: list[dict]) -> list[str]:
    out: list[str] = []
    for x in locs:
        u = clean_url((x.get("data") or {}).get("websiteUri") or "")
        if u and u not in out:
            out.append(u)
    try:
        from . import urls as U
        for (u,) in con.execute("SELECT url FROM urls WHERE site = ? AND type = ? ORDER BY url", (site, U.STORE)):
            if u not in out:
                out.append(u)
    except sqlite3.Error:
        pass
    home = clean_url(site)
    if home and home not in out:
        out.append(home)
    return out[:MAX_PAGES]


def street(loc: dict) -> str:
    """Dòng địa chỉ đầu của hồ sơ đã bỏ dấu ("459 Trường Chinh" → "459truongchinh"); trống nếu không có."""
    lines = ((loc.get("data") or {}).get("storefrontAddress") or {}).get("addressLines") or []
    s = fold(lines[0].split(",")[0]) if lines else ""  # số nhà + tên đường (phần sau dấu phẩy là phường / quận)
    return re.sub(r"^(so|sonha)(?=\d)", "", s)


def _street_raw(loc: dict) -> str:
    """Số nhà + tên đường của hồ sơ như Google ghi, để hiện cho người đọc."""
    lines = ((loc.get("data") or {}).get("storefrontAddress") or {}).get("addressLines") or []
    return lines[0].split(",")[0].strip() if lines else ""


def gbp_phone(loc: dict) -> str:
    return phone_key(((loc.get("data") or {}).get("phoneNumbers") or {}).get("primaryPhone"))


def match(loc: dict, pages: dict[str, dict]) -> tuple[str | None, str | None, dict | None]:
    """(url, cách ghép, đối tượng schema của chi nhánh) cho một hồ sơ trong các trang đã đọc."""
    ph = gbp_phone(loc)
    own = clean_url((loc.get("data") or {}).get("websiteUri") or "")
    order = sorted(pages, key=lambda u: (u != own, u))  # trang hồ sơ trỏ tới được ưu tiên khi ngang nhau
    if ph:
        for u in order:
            shop = next((s for s in pages[u]["shops"] if s["phone"] == ph), None)
            if shop:
                return u, "schema", shop
        for u in order:
            if has_phone(pages[u]["phones"], ph):
                shops = pages[u]["shops"]
                return u, "html", shops[0] if len(shops) == 1 else None
    if own in pages:
        shops = pages[own]["shops"]
        return own, "website", shops[0] if len(shops) == 1 else None
    return None, None, None


def scan(con, site: str, locs: list[dict], fetcher=fetch, log=print) -> int:
    """Đọc trang ứng viên, ghép với từng hồ sơ, lưu `local_pages`. Trả số hồ sơ ghép được trang."""
    ensure(con)
    urls = candidates(con, site, locs)
    if not urls or not locs:
        return 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        got = list(ex.map(fetcher, urls))
    pages, failed = {}, 0
    for u, r in zip(urls, got):
        status, final, html = r[:3]
        robots_header = r[3] if len(r) > 3 else ""
        if status and status < 400 and html:
            pages[u] = {**parse(html), "status": status, "final": final}
            pages[u]["noindex"] = pages[u]["noindex"] or "noindex" in (robots_header or "").lower()
        else:
            failed += 1
    matched = {x["name"]: match(x, pages) for x in locs}
    home = clean_url(site)
    boiler = (pages.get(home) or {}).get("shingles") or set()  # đầu / chân trang chung: không tính
    own_text = {u: pages[u]["shingles"] - boiler for u in {m[0] for m in matched.values() if m[0]} if u != home}
    n = 0
    with con:
        for x in locs:
            u, how, shop = matched[x["name"]]
            p = pages.get(u) or {}
            st, ph = street(x), gbp_phone(x)
            shared = [short_name(y) for y in locs if y is not x and u and matched[y["name"]][0] == u]
            sim = (0.0, "")
            if u in own_text:
                sim = max(((similarity(own_text[u], t), v) for v, t in own_text.items() if v != u),
                          default=(0.0, ""), key=lambda z: z[0])
            data = {"status": p.get("status"), "final": p.get("final"), "shop": shop,
                    "phone_in_html": has_phone(p.get("phones", []), ph),
                    "street_in_html": bool(st) and st in p.get("text", ""),
                    "tel": p.get("tel", False), "map": p.get("map", False), "pages_read": len(pages),
                    "pages_failed": failed, "title": p.get("title", ""), "h1": p.get("h1", ""),
                    "noindex": p.get("noindex", False), "canonical": p.get("canonical", ""),
                    "own_url": clean_url((x.get("data") or {}).get("websiteUri") or ""), "home": home,
                    "branches": len(locs), "shared_with": shared,
                    "similar": {"score": round(sim[0], 2), "url": sim[1]} if sim[1] else None}
            n += bool(u)
            con.execute("INSERT OR REPLACE INTO local_pages VALUES (?, ?, ?, ?, ?)",
                        (x["name"], u, how, json.dumps(data, ensure_ascii=False), _now()))
    log(f"Đã đọc {len(pages)}/{len(urls)} trang website, ghép được {n}/{len(locs)} chi nhánh.")
    return n


def short_name(loc: dict) -> str:
    from .local_branches import short
    return short(loc.get("title") or "")


def pages(con) -> dict[str, dict]:
    """{location: {"url", "match", **data}} đã lưu."""
    ensure(con)
    return {loc: {"url": u, "match": m, **json.loads(d or "{}")}
            for loc, u, m, d in con.execute("SELECT location, url, match, data FROM local_pages")}


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def _path(u: str | None) -> str:
    p = urlsplit(u or "")
    return (p.path or "/") if p.netloc else (u or "")


def checks(loc: dict, page: dict | None) -> dict[str, tuple[str, str]]:
    """Ba mục Đồng bộ thông tin của một chi nhánh: {key: (status, chi tiết)}."""
    if page is None:
        why = "Bấm Lấy số mới để đọc trang chi nhánh"
        return {k: ("later", why) for k in ("entity.schema", "entity.nap", "entity.geo")}
    if not page.get("url"):
        why = "Không tìm thấy trang có số điện thoại của chi nhánh trên website"
        return {k: ("fail", why) for k in ("entity.schema", "entity.nap", "entity.geo")}
    where = _path(page["url"])
    shop = page.get("shop")
    out = {}
    out["entity.schema"] = ("pass", f"{shop['type']} · {where}") if shop else (
        "fail", f"Trang {where} chưa có schema cửa hàng của chi nhánh")
    ph, st = gbp_phone(loc), street(loc)
    bad = []
    if ph:
        if shop and shop.get("phone"):
            if shop["phone"] != ph:
                bad.append(f"SĐT schema {shop['phone']} khác hồ sơ {ph}")
        elif not page.get("phone_in_html"):
            bad.append("trang không có SĐT của hồ sơ")
    if st:
        in_schema = bool(shop and st in fold(shop.get("address")))
        if shop and shop.get("address") and not in_schema:
            line = (((loc.get("data") or {}).get("storefrontAddress") or {}).get("addressLines") or [""])[0]
            bad.append(f"địa chỉ khác nhau: hồ sơ “{line.split(',')[0]}”, schema “{shop['address'].split(',')[0]}”")
        elif not in_schema and not page.get("street_in_html"):
            bad.append("trang không có địa chỉ của hồ sơ")
    msg = "; ".join(bad)
    out["entity.nap"] = ("fail", msg[:1].upper() + msg[1:] + f" · {where}") if bad else (
        "pass", f"Khớp SĐT, địa chỉ · {where}")
    ll = (loc.get("data") or {}).get("latlng") or {}
    g = (ll.get("latitude"), ll.get("longitude"))
    if None in g:
        out["entity.geo"] = ("later", "Google không trả tọa độ của hồ sơ này, kiểm tra ghim bằng tay")
    elif not shop:
        out["entity.geo"] = ("fail", "Chưa có schema cửa hàng nên chưa có tọa độ")
    elif shop.get("lat") is None or shop.get("lng") is None:
        out["entity.geo"] = ("fail", "Schema chưa khai geo (latitude, longitude)")
    else:
        d = distance_m(g, (shop["lat"], shop["lng"]))
        txt = f"Lệch {d:,.0f} m".replace(",", ".") if d < 1000 else f"Lệch {d / 1000:.1f} km".replace(".", ",")
        out["entity.geo"] = ("pass" if d <= MAX_GEO_M else "fail", txt)
    return out


def _same(a: str, b: str) -> bool:
    """Hai URL cùng một trang (bỏ / cuối, chữ hoa ở tên miền)."""
    pa, pb = urlsplit(a or ""), urlsplit(b or "")
    return (pa.netloc.lower().removeprefix("www."), pa.path.rstrip("/")) == (
        pb.netloc.lower().removeprefix("www."), pb.path.rstrip("/"))


def areas(loc: dict, multi: bool = False) -> list[str]:
    """Tên khu vực của chi nhánh (đã bỏ dấu) để tìm trong Title / H1: quận / phường trong dòng địa chỉ, khu vực con
    của hồ sơ, và tên chi nhánh sau dấu " - " khi có nhiều chi nhánh. "Quận 7" có thêm cách viết "q7"."""
    a = (loc.get("data") or {}).get("storefrontAddress") or {}
    parts = [a.get("sublocality") or ""]
    for line in a.get("addressLines") or []:
        parts += line.split(",")[1:]
    if multi:
        parts.append(short_name(loc))
    out: list[str] = []
    for x in parts:
        f = re.sub(r"[^a-z0-9]", "", fold(x))
        if len(f) < 3 or any(c in f for c in CITIES):
            continue
        for v in (f, re.sub(r"^quan(?=\d)", "q", f), re.sub(r"^(quan|huyen|phuong|thanhpho|tp)(?=[a-z])", "", f)):
            if len(v) >= 2 and v not in out:
                out.append(v)
    return out


def url_key(u: str) -> tuple[str, str]:
    p = urlsplit(u or "")
    return p.netloc.lower().removeprefix("www."), p.path.rstrip("/")


def page_checks(loc: dict, page: dict | None, speed: dict | None = None) -> dict[str, tuple[str, str]]:
    """Sáu mục Trang chi nhánh: {key: (status, chi tiết)}. status "na": không áp dụng (một chi nhánh).
    speed: speed_index() của số đo tốc độ trang trên điện thoại."""
    keys = ("pages.own_page", "pages.indexable", "pages.contact", "pages.unique", "pages.area_title")
    if page is None:
        return {k: ("later", "Bấm Lấy số mới để đọc trang chi nhánh") for k in keys}
    if not page.get("url"):
        return {k: ("fail", "Không tìm thấy trang có số điện thoại của chi nhánh trên website") for k in keys}
    u, where = page["url"], _path(page["url"])
    multi = (page.get("branches") or 1) > 1
    own = page.get("own_url") or ""
    out = {}
    if not own:
        out["pages.own_page"] = ("fail", "Hồ sơ chưa gắn website")
    elif page.get("shared_with"):
        out["pages.own_page"] = ("fail", f"Trang {where} dùng chung với " + ", ".join(page["shared_with"][:4]))
    elif multi and _same(own, page.get("home") or ""):
        out["pages.own_page"] = ("fail", f"Hồ sơ trỏ về trang chủ; trang của chi nhánh là {where}")
    elif not _same(own, u):
        out["pages.own_page"] = ("fail", f"Hồ sơ trỏ {_path(own)}, trang có SĐT của chi nhánh là {where}")
    else:
        out["pages.own_page"] = ("pass", where)
    bad = []
    if page.get("status") != 200:
        bad.append(f"mã {page.get('status')}")
    if page.get("final") and not _same(page["final"], u):
        bad.append(f"chuyển hướng tới {_path(page['final'])}")
    if page.get("noindex"):
        bad.append("có noindex")
    if page.get("canonical") and not _same(page["canonical"], page.get("final") or u):
        bad.append(f"canonical trỏ {_path(page['canonical'])}")
    msg = "; ".join(bad)
    out["pages.indexable"] = ("fail", msg[:1].upper() + msg[1:] + f" · {where}") if bad else ("pass", where)
    miss = [t for t, ok in (("nút gọi (tel:)", page.get("tel")), ("bản đồ nhúng", page.get("map")),
                            ("SĐT dạng chữ", page.get("phone_in_html")),
                            (f"địa chỉ \"{_street_raw(loc)}\" dạng chữ", page.get("street_in_html"))) if not ok]
    out["pages.contact"] = ("fail", "Thiếu " + ", ".join(miss)) if miss else (
        "pass", "Có nút gọi, bản đồ, SĐT, địa chỉ")
    sim = page.get("similar")
    if not multi:
        out["pages.unique"] = ("na", "Một chi nhánh")
    elif page.get("shared_with"):
        out["pages.unique"] = ("na", "Dùng chung trang với chi nhánh khác")
    elif not sim:
        out["pages.unique"] = ("pass", "Không có trang chi nhánh khác để so")
    else:
        out["pages.unique"] = ("fail" if sim["score"] > MAX_SIMILAR else "pass",
                               f"Giống {_path(sim['url'])} {sim['score'] * 100:.0f}%")
    terms = areas(loc, multi)
    head = re.sub(r"[^a-z0-9]", "", fold((page.get("title") or "") + " " + (page.get("h1") or "")))
    if not terms:
        out["pages.area_title"] = ("later", "Hồ sơ không có tên quận / phường để so")
    else:
        ok = any(t in head for t in terms)
        out["pages.area_title"] = ("pass" if ok else "fail", f"Title: {page.get('title') or '(trống)'}"[:140])
    return out
