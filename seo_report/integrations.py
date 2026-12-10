"""Cấu hình tích hợp (màn Cài đặt tích hợp, chỉ Chủ tool): DataForSEO, Đăng nhập bằng Google. Mỗi tích hợp khai báo các ô,
ô nào là mã bí mật, file lưu và cách kiểm tra; thêm tích hợp mới = thêm một mục trong INTEGRATIONS.

- Lưu vào các file trong secrets/ như trước (lịch chạy hằng ngày, lệnh terminal đọc thẳng), không vào git.
- Mã bí mật không bao giờ gửi lại trình duyệt: chỉ hiện dạng ••••a1b2; ô bỏ trống khi lưu = giữ mã cũ.
- Kiểm tra trước khi lưu: mã mới không chạy thì không thay mã cũ.
"""
import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Field:
    key: str
    label: str
    secret: bool = False
    placeholder: str = ""
    options: dict | None = None  # ô chọn
    hint: str = ""


@dataclass
class Integration:
    key: str
    name: str
    icon: str
    about: str
    fields: list[Field] = field(default_factory=list)
    path_attr: str = ""  # thuộc tính Config chứa đường dẫn file; trống thì dùng default_path
    default_path: str = ""
    required: tuple = ()
    group: str = "service"  # "service": dịch vụ số liệu; "login": đăng nhập


INTEGRATIONS = [
    Integration("dataforseo", "DataForSEO", "leaderboard",
                "Check rank thật trên Google và volume từ khóa. Lấy ở app.dataforseo.com > "
                "API Access.",
                [Field("login", "API login", placeholder="email đăng ký DataForSEO"),
                 Field("password", "API password", secret=True, hint="Không phải mật khẩu đăng nhập web")],
                path_attr="dataforseo_secret", required=("login", "password")),
    Integration("google_login", "Đăng nhập bằng Google", "login",
                "Cho mọi người đăng nhập tool bằng tài khoản Google. Tạo ở Google Cloud Console > APIs & Services > "
                "Credentials > Create credentials > OAuth client ID > loại “Web application”, thêm Authorized "
                "redirect URI như dòng bên dưới, rồi chép Client ID và Client secret vào đây.",
                [Field("client_id", "Client ID", placeholder="…apps.googleusercontent.com"),
                 Field("client_secret", "Client secret", secret=True, placeholder="GOCSPX-…")],
                default_path="secrets/google_login.toml", required=("client_id", "client_secret"), group="login"),
]


BY_KEY = {x.key: x for x in INTEGRATIONS}


def path_of(cfg, it: Integration) -> Path:
    if it.path_attr:
        return Path(getattr(cfg, it.path_attr))
    return Path(cfg.client_secret).parent / Path(it.default_path).name


def load(cfg, key: str) -> dict:
    """Giá trị đang lưu (kể cả mã bí mật: chỉ dùng phía server)."""
    p = path_of(cfg, BY_KEY[key])
    if not p.exists():
        return {}
    try:
        return {k: str(v) for k, v in tomllib.loads(p.read_text(encoding="utf-8")).items()}
    except (tomllib.TOMLDecodeError, OSError):
        return {}


def mask(value: str) -> str:
    """'abcdef123456' → '••••3456' (ngắn quá thì chỉ chấm)."""
    value = value or ""
    return ("••••" + value[-4:]) if len(value) > 8 else ("••••" if value else "")


def view(cfg, key: str) -> dict:
    """Giá trị gửi lên trình duyệt: ô thường hiện nguyên, ô bí mật chỉ hiện dạng che."""
    it, cur = BY_KEY[key], load(cfg, key)
    return {f.key: (mask(cur.get(f.key, "")) if f.secret else cur.get(f.key, "")) for f in it.fields}


def configured(cfg, key: str) -> bool:
    cur = load(cfg, key)
    return all(cur.get(k) for k in BY_KEY[key].required)


def merge(cfg, key: str, values: dict) -> dict:
    """Giá trị mới: ô bí mật bỏ trống (hoặc còn dạng che) = giữ mã cũ. Giá trị đã lưu không còn ô nhập (ví dụ model
    cũ của cổng) thì giữ nguyên."""
    it, cur = BY_KEY[key], load(cfg, key)
    known = {f.key for f in it.fields}
    out = {k: v for k, v in cur.items() if k not in known}
    for f in it.fields:
        v = (values.get(f.key) or "").strip()
        if f.secret and (not v or v.startswith("••••")):
            v = cur.get(f.key, "")
        out[f.key] = v
    missing = [f.label for f in it.fields if f.key in it.required and not out.get(f.key)]
    if missing:
        raise ValueError("Chưa điền: " + ", ".join(missing))
    return out


def _toml(values: dict, header: str) -> str:
    lines = [f"# {header}. File chứa mã bí mật: không gửi cho ai, không đưa lên git."]
    lines += [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in values.items() if v != ""]
    return "\n".join(lines) + "\n"


def save(cfg, key: str, values: dict) -> None:
    """Ghi file (ghi file tạm rồi thay, để không bao giờ còn file ghi dở)."""
    it = BY_KEY[key]
    p = path_of(cfg, it)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(_toml(values, f"{it.name}: sửa ở màn Cài đặt tích hợp của tool"), encoding="utf-8")
    os.replace(tmp, p)


# ---- Kiểm tra kết nối: (được hay không, câu hiện cho người dùng) ----

def _test_dataforseo(cfg, v: dict) -> tuple[bool, str]:
    from . import rank as R
    try:
        bal = R.DataForSEO(v["login"], v["password"], timeout=30).balance()
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "401" in msg or "Unauthorized" in msg:
            msg = "login hoặc API password không đúng"
        return False, f"Không kết nối được DataForSEO: {msg}"
    return True, (f"Kết nối được. Số dư DataForSEO: {R.usd(float(bal))} USD" if bal is not None
                  else "Kết nối được")


# Nhà cung cấp AI khác: gọi danh sách model (miễn phí, không tốn lượt) để biết khóa còn dùng được.


TESTS = {"dataforseo": _test_dataforseo, "google_login": lambda cfg, v: _test_google_login(cfg, v)}


def _test_google_login(cfg, v: dict) -> tuple[bool, str]:
    from . import google_login as GL
    return GL.test_client(cfg, v)


def test(cfg, key: str, values: dict) -> tuple[bool, str]:
    return TESTS[key](cfg, values)




# ---- Thư mục Google Drive (config.toml [drive] parent_folder) ----

def set_drive_folder(config_path: Path, folder_id: str) -> None:
    """Ghi [drive] parent_folder vào config.toml (giữ nguyên các dòng khác, kể cả ghi chú)."""
    import re
    text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    line = f'parent_folder = {json.dumps(folder_id)}'
    sec = re.search(r"(?m)^\[drive\]\s*$", text)
    if not sec:
        text = text.rstrip("\n") + f"\n\n[drive]\n{line}\n"
    else:
        nxt = re.search(r"(?m)^\[", text[sec.end():])
        end = sec.end() + (nxt.start() if nxt else len(text) - sec.end())
        body = text[sec.end():end]
        if re.search(r"(?m)^[ \t]*parent_folder[ \t]*=", body):
            body = re.sub(r"(?m)^[ \t]*parent_folder[ \t]*=.*$", line, body, count=1)
        else:
            body = "\n" + line + body
        text = text[:sec.end()] + body + text[end:]
    tmp = config_path.with_suffix(".toml.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, config_path)
