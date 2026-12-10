# SEO Report · Mắt Kính Tâm Đức

Tool báo cáo SEO cho website **matkinhtamduc.com**, chạy trên máy tính của Tâm Đức. Số liệu lấy từ Google Search Console, Google Analytics 4, Google Business Profile và DataForSEO, lưu ngay trên máy (file `data/seo.db`). Không có máy chủ trung gian: chỉ có máy chạy tool và tài khoản Google của bạn.

**Các màn**

| Màn | Dùng để |
|---|---|
| Tổng quan | Nhịp số liệu 7 / 28 / 90 ngày: GSC, GA4, truy cập từ AI, Local SEO, thứ hạng, KPI, OKR |
| Báo cáo | Báo cáo tuần / tháng, xuất Excel, Google Sheets, PDF |
| KPI cam kết | Tiến độ từng cam kết theo tháng dự án |
| Công việc & OKR | OKR và Weekly Task từ Google Sheet dự án |
| URL Performance · Nguồn traffic · Quản lý URL | Số GSC theo từng URL, theo nguồn tìm kiếm, nhóm URL |
| Index | Kiểm tra URL đã được Google index chưa |
| Local SEO | Hồ sơ Google Maps các chi nhánh: hiệu suất, đánh giá và trả lời, bài đăng, tiêu chuẩn Local SEO |
| Thứ hạng từ khóa | Check rank qua DataForSEO theo lịch |
| Traffic từ AI | Phiên từ ChatGPT, Gemini, Perplexity… (GA4) theo nguồn, trang đích, quốc gia |
| Quản trị | Dự án, Phân quyền, Cài đặt tích hợp (chỉ Owner) |

**Phân quyền:** một **Owner** có toàn quyền. Mọi người khác là **Guest**: xem các màn báo cáo, không sửa được gì.

---

## Bạn nhận được gì

1. **Repo này:** mã nguồn tool.
2. **File dữ liệu** `seo-report-tam-duc-data.zip` (gửi riêng qua Google Drive, khoảng 60 MB): gồm `data/seo.db` và `data/gbp_media`. Trong đó có 16 tháng số GSC, lịch sử Local SEO, thứ hạng, KPI và OKR của dự án đến ngày bàn giao. File này **không** nằm trong repo.

3. **Link Google Sheet dự án** (OKRs, Weekly Task Tracker, KPI cam kết).

Không có file dữ liệu thì tool vẫn chạy và tự lấy lại 16 tháng số GSC ở lần đầu, nhưng mất lịch sử Local SEO, thứ hạng và KPI.

**Không đi kèm** (Tâm Đức tự tạo, xem mục C và mục Cài đặt tích hợp):
- Project Google Cloud, OAuth client, token Google: bản trước chạy bằng project và tài khoản Google của đơn vị SEO, không chuyển giao.
- Tài khoản DataForSEO (check rank).
- Cài đặt đăng nhập bằng Google, địa chỉ tool.

---

## Việc cần chuẩn bị (làm một lần)

### A. Máy chạy tool

- Windows 10/11. Nên là máy bật thường xuyên: tool lấy số mỗi sáng 6:00, và máy tắt thì Guest không mở được tool.
- **Python 3.14**: tải ở https://www.python.org/downloads/. Khi cài, **tích ô "Add python.exe to PATH"**.
- **Git** (để tải repo): https://git-scm.com/download/win. Hoặc bấm **Code → Download ZIP** trên trang repo.
- Đặt tool ở đường dẫn ngắn, ví dụ `D:\seo-report`. Đường dẫn quá dài làm Windows không nạp được một số thư viện.

### B. Tài khoản Google của Owner

Chọn **một** tài khoản Google làm tài khoản của tool, ví dụ `seo@matkinhtamduc.com`. Tool đọc số bằng quyền của tài khoản này, nên tài khoản cần có:

| Nơi | Quyền tối thiểu |
|---|---|
| Search Console, property `https://matkinhtamduc.com/` | Full user |
| Google Analytics 4, property `288379033` | Viewer |
| Google Business Profile, các chi nhánh | Manager (để trả lời đánh giá, đăng bài) |
| Google Sheet dự án (OKR, Weekly Task, KPI cam kết) | Editor |

### C. Project Google Cloud và OAuth client

Tool cần một "OAuth client" để xin quyền đọc số từ Google. Đăng nhập https://console.cloud.google.com bằng tài khoản ở mục B, rồi làm lần lượt:

1. **Tạo project** mới, ví dụ `seo-report-tamduc`.
2. **APIs & Services → Library**: tìm và bấm **Enable** từng API sau.
   - Google Search Console API
   - Google Analytics Data API
   - Google Analytics Admin API
   - Google Drive API
   - Google Sheets API
   - My Business Account Management API
   - My Business Business Information API
   - Business Profile Performance API
   - Google My Business API
3. **Xin quyền dùng API Business Profile.** Google chỉ mở các API Business Profile cho project đã được duyệt.
   - Gửi đơn ở https://developers.google.com/my-business/content/prereqs (mục *Request access to the API*), điền đúng số project vừa tạo.
   - Google thường trả lời trong vài ngày tới vài tuần.
   - Trong lúc chờ, màn Local SEO chỉ hiện số cũ có trong file dữ liệu. Các màn khác chạy bình thường.
4. **APIs & Services → OAuth consent screen:**
   - User type: **Internal** nếu tài khoản thuộc Google Workspace của công ty; Gmail cá nhân thì **External**.
   - Điền tên app (ví dụ `SEO Report Tâm Đức`) và email hỗ trợ.
   - Nếu chọn External: bấm **Publish app** để chuyển sang **In production**. Để ở Testing thì Google tự hủy quyền sau 7 ngày.
   - Khi đăng nhập, Google sẽ báo "ứng dụng chưa xác minh". Đây là app của chính bạn: bấm **Nâng cao → Tiếp tục**.
5. **APIs & Services → Credentials → Create credentials → OAuth client ID**, chọn Application type **Desktop app**. Bấm **Download JSON**, đổi tên file thành `client_secret.json`.

File `client_secret.json` là khóa của project: không gửi cho người khác, không đưa lên repo.

### D. Nhận lại file Google từ đơn vị SEO

Một số file tool dùng đang nằm trong Google Drive của đơn vị SEO. Tool chạy bằng tài khoản Owner nên cần các file này nằm trong Drive của Tâm Đức (hoặc ít nhất Owner có quyền sửa).

| File | Cần làm |
|---|---|
| Google Sheet dự án (OKRs, Weekly Task Tracker, KPI cam kết, Từ khóa cam kết) | Chuyển quyền sở hữu sang tài khoản Owner. Tool đọc OKR và ghi tab KPI vào sheet này |
| Thư mục Drive "SEO Report – matkinhtamduc.com" (báo cáo đã xuất) | Chuyển quyền sở hữu hoặc tải về lưu. Tool không cần thư mục cũ: lần xuất báo cáo đầu tiên tool tự tạo thư mục mới trong Drive của Owner |

**Cách chuyển quyền sở hữu** (đơn vị SEO làm): mở file trên Google Drive → **Chia sẻ** → thêm email Owner với quyền Người chỉnh sửa → bấm vào quyền của email đó → **Chuyển quyền sở hữu**. Owner mở email xác nhận để nhận.

**Nếu Google không cho chuyển** (Google chỉ cho chuyển giữa hai tài khoản Gmail cá nhân, hoặc trong cùng một tổ chức Google Workspace):
1. Đơn vị SEO chia sẻ sheet cho Owner quyền Người xem.
2. Owner mở sheet → **Tệp → Tạo bản sao**, lưu vào Drive của mình.
3. Dán link bản sao vào `[okr] sheet` trong `config.toml` (bước Cài đặt 4).
4. Sau khi mở tool: vào **KPI cam kết**, bấm nút **⋮ → Đổi sheet / tạo sheet dự án mới** → Gỡ sheet, rồi dán link bản sao vào ô **Dán link Google Sheet đã có** → **Dùng sheet này**. Lịch sử KPI các tháng đã chốt vẫn giữ trong tool.

**Quyền trên website:** GSC, GA4 và Google Business Profile là tài sản của Tâm Đức. Sau bàn giao, Tâm Đức tự quyết giữ hay gỡ quyền của tài khoản đơn vị SEO trên các property này; tool chỉ cần quyền của tài khoản Owner (mục B).

---

## Cài đặt

Mở **PowerShell** và chạy lần lượt từng lệnh.

**1. Tải tool**

```powershell
cd D:\
```

```powershell
git clone https://github.com/truthrive/seo-report-tam-duc.git seo-report
```

```powershell
cd D:\seo-report
```

**2. Cài thư viện**

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
```

**3. Đặt file dữ liệu và khóa Google**

- Giải nén `seo-report-tam-duc-data.zip` vào `D:\seo-report` (bấm chuột phải → Extract All, chọn `D:\seo-report`). File zip đã có sẵn thư mục `data`.
- Tạo thư mục `secrets`, rồi chép `client_secret.json` (mục C) vào đó.

Kết quả:

```
D:\seo-report\
  data\seo.db
  data\gbp_media\...
  secrets\client_secret.json
  seo_report\...
```

**4. Tạo file cấu hình**

```powershell
copy config.example.toml config.toml
```

```powershell
notepad config.toml
```

Sửa hai chỗ rồi lưu:

```toml
[okr]
sheet = "https://docs.google.com/spreadsheets/d/.../edit"   # link Google Sheet dự án

[access]
editors = ["seo@matkinhtamduc.com"]   # email Owner (tài khoản ở mục B)
```

Website, GA4 và từ khóa thương hiệu đã điền sẵn.

**5. Đăng nhập Google cho tool**

```powershell
.\.venv\Scripts\python -m seo_report login
```

Trình duyệt mở ra: đăng nhập bằng tài khoản Owner và **tích đủ mọi quyền** được hỏi. Xong, lệnh in danh sách property GSC và GA4 mà tài khoản xem được. Danh sách phải có `https://matkinhtamduc.com/` và `properties/288379033`. Token được lưu ở `secrets\token.json`.

**6. Mở tool**

```powershell
.\.venv\Scripts\python -m seo_report web
```

Trình duyệt mở http://127.0.0.1:8080. Mở trên chính máy chạy tool thì vào thẳng với quyền Owner, không cần mật khẩu.

**7. Cho tool tự chạy**

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\cai-dat-may-chu.ps1
```

Script tạo hai việc trong Task Scheduler:
- **SEO Report web:** giao diện chạy nền mỗi khi đăng nhập Windows, tự bật lại nếu bị tắt.
- **SEO Report sync:** 6:00 mỗi ngày lấy số GSC và Local SEO, cập nhật volume từ khóa, đồng bộ sheet OKR / KPI, check index, sao lưu.

Script cũng hỏi có tắt chế độ ngủ khi cắm sạc không. Khi rời máy thì khóa màn hình (Win + L), đừng Sign out.

Sau đó:
- `mo_giao_dien.cmd`: nhấp đúp để mở tool (tool chưa chạy thì tự bật).
- `khoi_dong_lai.cmd`: nhấp đúp sau khi sửa `config.toml`.
- Gỡ việc chạy nền: `.\scripts\go-may-chu.ps1`.

---

## Làm Owner

### Đăng nhập từ máy khác

Trên máy chạy tool, vào **Quản trị → Phân quyền** và đặt mật khẩu cho email Owner. Từ máy khác (qua địa chỉ ở mục "Mở tool từ xa"), đăng nhập bằng email Owner và mật khẩu đó.

### Thêm Guest

Vào **Quản trị → Phân quyền → Thêm người:**
1. Nhập email hoặc tên đăng nhập (ví dụ `sep-ha`: 3–32 ký tự gồm chữ không dấu, số, `. _ -`).
2. Tick website Tâm Đức, rồi lưu.
3. Tool tạo mật khẩu (chỉ hiện một lần) và tin mời soạn sẵn. Gửi tin mời qua Zalo / email.

**Guest:**
- Xem được Tổng quan, Báo cáo, KPI, OKR, Nguồn traffic, Traffic từ AI, Local SEO, Index, Thứ hạng.
- Không sửa được gì, không thấy màn Quản trị.
- Bị đăng xuất ở lần mở trang kế tiếp khi bị gỡ quyền hoặc được đặt lại mật khẩu.

Tab **Nhật ký** ghi mọi thay đổi quyền.

### Chỉ Owner làm được

- Sửa bộ từ khóa và lịch check rank (màn Thứ hạng từ khóa); đổi ngân sách check rank (Quản trị → Dự án → Sửa).
- Sửa cam kết KPI, OKR.
- Local SEO: trả lời đánh giá (có mẫu theo số sao), đăng bài, sửa giờ lễ, đánh dấu tiêu chuẩn.
- Phân quyền, Cài đặt tích hợp.

### Cài đặt tích hợp

Màn **Quản trị → Cài đặt tích hợp** gồm:
- **Tài khoản Google:** xem tài khoản tool đang dùng, cấp lại quyền, đổi tài khoản.
- **Google Drive:** thư mục chứa file tool tạo (báo cáo xuất ra Sheets / PDF).
- **DataForSEO** (check rank, volume từ khóa):
  1. Đăng ký ở https://app.dataforseo.com/register và nạp tiền.
  2. Lấy **API login** và **API password** ở mục API Access (khác mật khẩu đăng nhập web), dán vào đây.

  Chưa có tài khoản này thì tool không check rank. Tool dừng check khi chạm ngân sách tháng đặt ở màn Dự án.
- **Đăng nhập bằng Google** (không bắt buộc): cho người dùng bấm "Đăng nhập bằng Google" thay cho mật khẩu. Cần thêm một OAuth client loại **Web application** trong project ở mục C; màn này hiện sẵn các redirect URI cần thêm.
- **Địa chỉ tool:** địa chỉ mở tool từ xa, để tin mời gửi Guest có link đúng.

---

## Mở tool từ xa

Tool chỉ nghe ở `127.0.0.1`, nên mặc định chỉ máy chạy tool mở được. Để Guest và Owner mở từ nơi khác, chọn một trong hai cách:

- **Cloudflare Tunnel.** Cần tên miền quản lý ở Cloudflare. Không cần mở cổng router hay IP tĩnh, có sẵn HTTPS.
  1. Cài cloudflared: `winget install --id Cloudflare.cloudflared`
  2. Vào Cloudflare → **Zero Trust → Networks → Tunnels → Create tunnel** (Cloudflared). Chép lệnh `cloudflared.exe service install <mã>` và chạy trong PowerShell *Run as administrator*. Mã này là khóa của tunnel: không gửi cho ai.
  3. Tab **Public hostname:** subdomain (ví dụ `seo.matkinhtamduc.com`) → Type `HTTP` → URL `localhost:8080`.
  4. Mở thử từ điện thoại (tắt Wi-Fi): phải thấy trang Đăng nhập. Điền địa chỉ này vào Cài đặt tích hợp → Địa chỉ tool.
- **Tailscale** (không cần tên miền): cài Tailscale, chạy `tailscale serve --bg 8080`, rồi mời người xem vào mạng Tailscale.

Người vào từ xa luôn phải đăng nhập. Sai mật khẩu 5 lần thì tài khoản bị khóa 15 phút. Một IP sai 20 lần trong 15 phút thì bị chặn 15 phút.

---

## Sao lưu

Mỗi sáng tool nén `data\*.db` và `config.toml` vào thư mục `backups\`, giữ 7 bản gần nhất. Nên chuyển nơi lưu sang ổ khác hoặc thư mục đồng bộ (OneDrive, Google Drive) bằng cách thêm vào `config.toml`:

```toml
[backup]
dir = "D:/Google Drive/SEO Report backup"
keep = 7
```

Bản sao lưu **không** gồm `secrets\`: tự giữ một bản `client_secret.json` ở nơi an toàn. Khôi phục: tắt tool, rồi giải nén file zip đè vào thư mục tool.

---

## Cập nhật tool

Khi có bản mới trên repo, chạy:

```powershell
git pull
```

```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
```

Rồi nhấp đúp `khoi_dong_lai.cmd`. Dữ liệu, `config.toml` và `secrets\` không bị đụng tới.

---

## Khi gặp lỗi

| Hiện tượng | Cách xử lý |
|---|---|
| "Token Google hết hạn hoặc bị thu hồi" | Chạy lại `.\.venv\Scripts\python -m seo_report login` |
| Local SEO báo "Tool chưa có quyền Google Business Profile" | Project chưa được Google duyệt API Business Profile (mục C.3), hoặc lúc `login` chưa tích quyền Business Profile |
| Không thấy số GA4 / Traffic từ AI | Tài khoản Owner chưa có quyền xem GA4 property 288379033. Kiểm tra bằng `.\.venv\Scripts\python -m seo_report ga4-check` |
| Màn KPI / OKR trống hoặc báo không đọc được sheet | Chưa điền `[okr] sheet` trong `config.toml`, tài khoản Owner chưa có quyền sửa sheet, hoặc màn KPI vẫn gắn sheet cũ của đơn vị SEO (mục D) |
| Thứ hạng không cập nhật | Chưa nhập DataForSEO, tài khoản DataForSEO hết tiền, hoặc đã chạm ngân sách tháng |
| Không mở được http://127.0.0.1:8080 | Nhấp đúp `mo_giao_dien.cmd`. Vẫn không được thì xem `data\web.log` |

---

## Lệnh dòng lệnh

Chạy trong `D:\seo-report`, dạng `.\.venv\Scripts\python -m seo_report <lệnh>`.

| Lệnh | Việc |
|---|---|
| `login` | Đăng nhập Google, liệt kê property GSC / GA4 |
| `web` | Mở giao diện (`--port`, `--no-open`) |
| `daily` | Việc hằng ngày (Task Scheduler tự chạy) |
| `sync` | Lấy số GSC |
| `backup` | Sao lưu dữ liệu |
| `rank`, `index` | Check rank đến hạn, check index |
| `stats`, `ga4-check`, `ai-summary` | Tóm tắt dữ liệu, kiểm tra GA4, số truy cập từ AI |

## Giới hạn

- GSC trả tối đa khoảng 50.000 dòng URL × query mỗi ngày, nên query đuôi dài có thể thiếu. Tổng theo URL không bị ảnh hưởng.
- Thứ hạng chỉ lấy từ DataForSEO. Position của GSC là số trung bình, không dùng làm thứ hạng.
- Token Google gắn với tài khoản Owner. Tài khoản mất quyền hoặc đổi mật khẩu thì chạy lại `login`.

## Kiểm tra mã nguồn

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -t .
```
