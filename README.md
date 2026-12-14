# OfflineJudge - Cham bai qua Excel va Server GitHub

He thong cham bai lap trinh (C, C++, Python) cho phep thi sinh/giao vien nop bai bang file Excel (`.xlsx`), tu dong dong goi va gui len server (chay truc tiep tren GitHub Actions hoac may chu HTTP noi bo), cham diem theo bo test va tong hop bang xep hang theo tung nguoi dung.

## Kien truc he thong

```text
+-----------------------+       +-------------------------------+       +-----------------------------+
| File Excel (.xlsx)    | ----> | CLI: python -m judge submit   | ----> | GitHub Repo (inbox/*.xlsx)  |
| - ma nguon truc tiep  |       | - goi file code ngoai vao     |       | hoac Local HTTP Server      |
| - hoac duong dan file |       |   o source_code               |       | (POST /api/submit-excel)    |
+-----------------------+       +-------------------------------+       +-----------------------------+
                                                                                      |
                                                                                      v
+-----------------------+       +-------------------------------+       +-----------------------------+
| GitHub Pages / Web UI | <---- | Job publish & deploy-pages    | <---- | Job grade (permissions: {}) |
| - Bang xep hang user  |       | - results/leaderboard.json    |       | - Bien dich & chay sandbox  |
| - Tai summary Excel   |       | - results/summary_by_user.xlsx|       | - Tinh diem IOI / ICPC      |
+-----------------------+       +-------------------------------+       +-----------------------------+
```

### Tan dung tai nguyen GitHub mien phi
- **Luu tru bai nop & ket qua**: Git repository (`inbox/*.xlsx`, `problems/`, `results/`).
- **Server cham bai (Compute)**: GitHub Actions (`ubuntu-latest`) tu dong chay moi khi co file `.xlsx` moi duoc day vao `inbox/`. Job cham bai (`grade`) chay voi `permissions: {}` (khong co quyen truy cap token hay ghi repo) de co lap ma nguon nguoi dung, sau do chuyen artifact ket qua sang job `publish` de commit.
- **Web Dashboard**: GitHub Pages phuc vu giao dien xem bang xep hang va tai file `summary_by_user.xlsx` ma khong can thue VPS.

## Cau truc thu muc

- `judge/`: ma nguon he thong cham bai (`cli.py`, `engine.py`, `checker.py`, `excel_io.py`, `aggregator.py`, `storage.py`, `github_client.py`, `server.py`, `security.py`).
- `problems/`: danh sach bai tap mau (`APLUSB`, `ARRAY_SUM`, `FLOAT_AVG`), moi bai co `problem.json` va thu muc `tests/*.in`, `*.out`.
- `templates/`: file Excel mau (`submissions_template.xlsx`).
- `inbox/`: noi chua cac dot nop bai `.xlsx`.
- `results/`: ket qua JSON (`leaderboard.json`, `submissions.json`) va bao cao Excel 3 sheet (`summary_by_user.xlsx`).
- `docs/`: giao dien Web tinh cho GitHub Pages va Local Server (dong bo du lieu tai `docs/data/`).
- `.github/workflows/judge.yml`: workflow 3 buoc (`grade` -> `publish` -> `deploy-pages`).

## Cai dat nhanh

Yeu cau: Python 3.10+, `openpyxl`, va trinh bien dich `g++` / `gcc` (neu cham C/C++).

```bash
cd OfflineJudge
pip install -r requirements.txt
```

## Cach 1: Chay 100% Offline hoac qua LAN Server

1. Tao file Excel mau (da co san 7 bai nop mau cho 3 thi sinh):

```bash
python -m judge init-template -o templates/submissions_template.xlsx
```

2. Cham truc tiep file Excel va xuat bang xep hang + bao cao tong hop:

```bash
python -m judge grade --excel templates/submissions_template.xlsx --problems problems --results results --docs-data docs/data
```

3. Mo Web Dashboard + API nop file Excel truc tiep qua trinh duyet:

```bash
python -m judge serve --host 127.0.0.1 --port 8000
```

Truy cap `http://127.0.0.1:8000`. Khi chay qua `serve`, giao dien tu dong hien khung chon file `.xlsx` de nop va cham ngay.

May tram khac trong mang LAN co the nop file Excel qua lenh:

```bash
python -m judge submit --excel bai_nop.xlsx --mode http --server http://<IP-MAY-CHU>:8000
```

## Cach 2: Trien khai Server cham bai tren GitHub (Serverless)

1. Tao mot repository moi tren GitHub va push toan bo thu muc `OfflineJudge/` len nhanh `main`.
2. Vao **Settings -> Pages -> Build and deployment -> Source**, chon **GitHub Actions**.
3. Tao Fine-grained Personal Access Token (chi cap quyen cho repo nay):
   - **Contents**: Read and write
   - **Actions**: Read-only (neu muon dung co `--wait`)
4. Nop file Excel tu may ca nhan len GitHub:

```bash
set GITHUB_TOKEN=github_pat_xxx
python -m judge submit --excel templates/submissions_template.xlsx --mode github --repo <owner>/<repo> --wait --download-summary results/downloaded_summary.xlsx
```

Hoac neu may da cau hinh `git push`, co the dung:

```bash
python -m judge submit --excel bai_nop.xlsx --mode git --branch main
```

Sau vai chuc giay, GitHub Actions se cham xong, cap nhat `results/summary_by_user.xlsx` va day bang diem len GitHub Pages (`https://<owner>.github.io/<repo>/`).

## Dinh dang cot trong file Excel nop bai

Sheet ten `Submissions` (hoac sheet dau tien):

| Cot | Bat buoc | Y nghia |
|---|---|---|
| `submission_id` | Khong | Ma bai nop duy nhat (neu de trong he thong tu sinh theo hash noi dung) |
| `user_id` | Co | Ma thi sinh (chi gom chu, so, `_`, `-`, `.`) |
| `full_name` | Khuyen nghi | Ho va ten thi sinh |
| `group` | Khong | Lop / nhom / don vi |
| `problem_id` | Co | Ma bai tap khop voi thu muc trong `problems/` |
| `language` | Co* | `cpp`, `c`, `py` (co the tu suy ra tu duoi `source_path`) |
| `source_code` | Co* | Ma nguon dan truc tiep trong o Excel |
| `source_path` | Khong | Duong dan tuong doi toi file code tren may; lenh `submit` se tu dong goi noi dung vao `source_code` |
| `submitted_at` | Khong | Thoi gian nop (`YYYY-MM-DD HH:MM:SS`) |

Cac ten cot tieng Viet tuong duong (`ma_hoc_sinh`, `ho_ten`, `lop`, `ma_bai`, `ngon_ngu`, `ma_nguon`, `duong_dan`, `thoi_gian_nop`) cung duoc ho tro tu dong.

## Them bai tap moi

Tao thu muc `problems/<PROBLEM_ID>/`:
- `problem.json`:

```json
{
  "problem_id": "MY_PROB",
  "title": "Ten bai tap",
  "time_limit_ms": 1000,
  "memory_limit_mb": 256,
  "max_score": 100,
  "scoring_mode": "ioi",
  "checker": "token",
  "float_epsilon": 0.0001
}
```

- `tests/`: dat cac cap file `01.in` / `01.out`, `02.in` / `02.out`, ...
- `scoring_mode`: `ioi` (tinh diem tung test) hoac `icpc` (chi co diem khi AC toan bo test).
- `checker`: `token` (bo qua khoang trang thua), `exact` (so khop tung dong), `float` (so khop so thuc voi sai so `float_epsilon`).

## Kiem thu tu dong

```bash
python -m unittest discover -s tests -v
```
