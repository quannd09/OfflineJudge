# OfflineJudge - Chấm bài qua Excel, Google Form/Sheets và Server GitHub

Hệ thống chấm bài lập trình (C, C++, Python) cho phép thí sinh/giáo viên nộp bài bằng file Excel (`.xlsx`) hoặc qua Google Form -> Google Sheets, tự động đóng gói và gửi lên server (chạy trực tiếp trên GitHub Actions hoặc máy chủ HTTP nội bộ), chấm điểm theo bộ test và tổng hợp bảng xếp hạng theo từng người dùng.

## Kiến trúc hệ thống

```text
+-----------------------+       +-------------------------------+       +-----------------------------+
| Excel (.xlsx) /       | ----> | CLI: python -m judge submit   | ----> | GitHub Repo (inbox/)      |
| Google Form -> Sheets |       | hoặc Google Apps Script       |       | hoặc Local HTTP Server      |
+-----------------------+       +-------------------------------+       +-----------------------------+
                                                                                      |
                                                                                      v
+-----------------------+       +-------------------------------+       +-----------------------------+
| GitHub Pages / Web UI | <---- | Job publish & deploy-pages    | <---- | Job grade (permissions: {}) |
| - Bảng xếp hạng user  |       | - results/leaderboard.json    |       | - Biên dịch & chạy sandbox  |
| - Tải summary Excel   |       | - results/summary_by_user.xlsx|       | - Tính điểm IOI / ICPC      |
+-----------------------+       +-------------------------------+       +-----------------------------+
```

### Tận dụng tài nguyên GitHub miễn phí
- **Lưu trữ bài nộp & kết quả**: Git repository (`inbox/` hỗ trợ `.xlsx`, `.json`, `.csv`, `problems/`, `results/`).
- **Server chấm bài (Compute)**: GitHub Actions (`ubuntu-latest`) tự động chạy mỗi khi có đợt nộp mới trong `inbox/`. Job chấm bài (`grade`) chạy với `permissions: {}` (không có quyền truy cập token hay ghi repo) để cô lập mã nguồn người dùng, sau đó chuyển artifact kết quả sang job `publish` để commit.
- **Web Dashboard**: GitHub Pages phục vụ giao diện xem bảng xếp hạng và tải file `summary_by_user.xlsx` mà không cần thuê VPS.

## Cấu trúc thư mục

- `judge/`: mã nguồn hệ thống chấm bài (`cli.py`, `engine.py`, `checker.py`, `excel_io.py`, `aggregator.py`, `storage.py`, `github_client.py`, `server.py`, `security.py`).
- `google_workspace/`: bộ Google Apps Script (`Code.gs`) và hướng dẫn (`HUONG_DAN_GOOGLE_FORM_SHEET.md`) để tạo Google Form nộp bài -> Google Sheet -> đẩy lên GitHub chấm tự động.
- `problems/`: danh sách bài tập mẫu (`APLUSB`, `ARRAY_SUM`, `FLOAT_AVG`), mỗi bài có `problem.json` và thư mục `tests/*.in`, `*.out`.
- `templates/`: file Excel mẫu (`submissions_template.xlsx`).
- `inbox/`: nơi chứa các đợt nộp bài `.xlsx`, `.json`, `.csv`.
- `results/`: kết quả JSON (`leaderboard.json`, `submissions.json`) và báo cáo Excel 3 sheet (`summary_by_user.xlsx`).
- `docs/`: giao diện Web tĩnh cho GitHub Pages và Local Server (đồng bộ dữ liệu tại `docs/data/`).
- `.github/workflows/judge.yml`: workflow 3 bước (`grade` -> `publish` -> `deploy-pages`).

## Cài đặt nhanh

Yêu cầu: Python 3.10+, `openpyxl`, và trình biên dịch `g++` / `gcc` (nếu chấm C/C++).

```bash
cd OfflineJudge
pip install -r requirements.txt
```

## Cách 1: Chạy 100% Offline hoặc qua LAN Server

1. Tạo file Excel mẫu (đã có sẵn 7 bài nộp mẫu cho 3 thí sinh):

```bash
python -m judge init-template -o templates/submissions_template.xlsx
```

2. Chấm trực tiếp file Excel và xuất bảng xếp hạng + báo cáo tổng hợp:

```bash
python -m judge grade --excel templates/submissions_template.xlsx --problems problems --results results --docs-data docs/data
```

3. Mở Web Dashboard + API nộp file Excel trực tiếp qua trình duyệt:

```bash
python -m judge serve --host 127.0.0.1 --port 8000
```

Truy cập `http://127.0.0.1:8000`. Khi chạy qua `serve`, giao diện tự động hiện khung chọn file `.xlsx` để nộp và chấm ngay.

Máy trạm khác trong mạng LAN có thể nộp file Excel qua lệnh:

```bash
python -m judge submit --excel bai_nop.xlsx --mode http --server http://<IP-MAY-CHU>:8000
```

## Cách 2: Chấm trên GitHub (Serverless) & Google Form / Sheets

1. Đưa thư mục `OfflineJudge/` lên GitHub repository, vào **Settings -> Pages -> Build and deployment -> Source** chọn **GitHub Actions**.
2. Nộp file Excel trực tiếp bằng Git đã cấu hình trên máy:

```bash
python -m judge submit --excel templates/submissions_template.xlsx --mode git --branch main
```

3. Hoặc nộp qua GitHub API bằng Fine-grained PAT (`Contents: Read & Write`, `Actions: Read-only`):

```bash
set GITHUB_TOKEN=github_pat_xxx
python -m judge submit --excel templates/submissions_template.xlsx --mode github --repo <owner>/<repo> --wait --download-summary results/downloaded_summary.xlsx
```

4. Nếu muốn gửi 1 link **Google Form** cho học sinh nhập bài -> đổ về **Google Sheet** -> tự động chấm trên GitHub, xem hướng dẫn tại [google_workspace/HUONG_DAN_GOOGLE_FORM_SHEET.md](google_workspace/HUONG_DAN_GOOGLE_FORM_SHEET.md).

## Định dạng cột trong file Excel / Google Sheets nộp bài

Sheet tên `Submissions` (hoặc sheet đầu tiên):

| Cột | Bắt buộc | Ý nghĩa |
|---|---|---|
| `submission_id` | Không | Mã bài nộp duy nhất (nếu để trống hệ thống tự sinh theo hash nội dung) |
| `user_id` | Có | Mã thí sinh (chỉ gồm chữ, số, `_`, `-`, `.`) |
| `full_name` | Khuyến nghị | Họ và tên thí sinh |
| `group` | Không | Lớp / nhóm / đơn vị |
| `problem_id` | Có | Mã bài tập khớp với thư mục trong `problems/` |
| `language` | Có* | `cpp`, `c`, `py` (có thể tự suy ra từ đuôi `source_path`) |
| `source_code` | Có* | Mã nguồn dán trực tiếp trong ô Excel |
| `source_path` | Không | Đường dẫn tương đối tới file code trên máy; lệnh `submit` sẽ tự động gói nội dung vào `source_code` |
| `submitted_at` | Không | Thời gian nộp (`YYYY-MM-DD HH:MM:SS`) |

Các tên cột tiếng Việt tương đương (`Mã học sinh`, `Họ và tên`, `Lớp`, `Mã bài tập`, `Ngôn ngữ`, `Mã nguồn`, `Đường dẫn`, `Dấu thời gian`) cũng được hỗ trợ tự động.

## Thêm bài tập và upload bộ test

Có 3 cách tạo bài tập mới (`problems/<PROBLEM_ID>/problem.json` + `tests/*.in`, `*.out`):

1. **Qua giao diện Web (khuyến nghị khi tạo trên máy)**:
   - Chạy `python -m judge serve --host 127.0.0.1 --port 8000`
   - Mở `http://127.0.0.1:8000`, chuyển sang tab **Bài tập**, điền thông tin bài (`problem_id`, thời gian, bộ nhớ, chế độ chấm `IOI`/`ICPC`, kiểu so khớp `token`/`exact`/`float`).
   - Chọn **Upload file .zip bộ test** (hỗ trợ cả `01.in/01.out`, `test1.inp/test1.ans` lẫn thư mục kiểu Themis `Test01/BAI.INP + BAI.OUT`) hoặc nhập nhanh Input/Output trực tiếp.
   - Tích **Tự động commit và push bài tập lên GitHub sau khi lưu** để đẩy thẳng lên GitHub.

2. **Qua dòng lệnh CLI**:

```bash
python -m judge add-problem --id TWO_SUM --title "Tìm hai số có tổng bằng K" --tests-zip bo_test.zip --time-limit 1000 --memory-limit 256 --scoring ioi --checker token --push
```

*(Hoặc dùng `--tests-dir duong/dan/thu_muc_test` thay cho `--tests-zip`.)*

3. **Tự động cập nhật vào Google Form**:
   - Sau khi bài mới đã lên GitHub, vào Google Sheet -> menu **OfflineJudge -> Đồng bộ danh sách bài tập vào Form** để thêm ngay mã bài mới vào dropdown của Google Form.

Cấu trúc file `problem.json`:

```json
{
  "problem_id": "MY_PROB",
  "title": "Tên bài tập",
  "time_limit_ms": 1000,
  "memory_limit_mb": 256,
  "max_score": 100,
  "scoring_mode": "ioi",
  "checker": "token",
  "float_epsilon": 0.0001
}
```

- `scoring_mode`: `ioi` (tính điểm từng test) hoặc `icpc` (chỉ có điểm khi AC toàn bộ test).
- `checker`: `token` (bỏ qua khoảng trắng thừa), `exact` (so khớp từng dòng), `float` (so khớp số thực với sai số `float_epsilon`).

## Kiểm thử tự động

```bash
python -m unittest discover -s tests -v
```
