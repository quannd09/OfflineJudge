# Hướng dẫn tạo Google Form nộp bài -> Google Sheet -> Chấm tự động trên GitHub

Quy trình cho phép gửi 1 đường link Google Form để học sinh/thí sinh nhập bài trực tiếp trên trình duyệt, dữ liệu tự đổ về Google Sheet và tự động đẩy sang GitHub Actions chấm điểm.

## Bước 1: Tạo Google Sheet và gắn Script (làm 1 lần, khoảng 2 phút)
1. Mở Google Drive và tạo một **Google Sheet** mới (đặt tên tùy ý, ví dụ `OfflineJudge - Nop bai`).
2. Trên thanh menu của Sheet, chọn **Tiện ích mở rộng -> Apps Script**.
3. Xóa code mẫu trong `Code.gs`, dán toàn bộ nội dung file `google_workspace/Code.gs` vào và bấm **Lưu** (`Ctrl + S`).
4. Ở thanh công cụ phía trên, chọn hàm `createSubmissionFormAndSheet` -> bấm **Chạy**.
5. Khi Google hỏi cấp quyền: chọn tài khoản Google của bạn -> **Nâng cao (Advanced) -> Đi tới ... (không an toàn) -> Cho phép (Allow)**.
6. Quay lại cửa sổ Google Sheet (bấm `F5` tải lại trang):
   - Bạn sẽ thấy tab **HuongDan** chứa sẵn **Link Google Form gửi cho thí sinh**.
   - Tab **Câu trả lời biểu mẫu** đã được liên kết tự động với Form đó.
   - Thanh menu trên cùng xuất hiện menu mới **OfflineJudge**.

## Bước 2: Kết nối Google Sheet với GitHub (`quannd09/OfflineJudge`)
1. Tạo một Fine-grained Personal Access Token tại `https://github.com/settings/personal-access-tokens/new`:
   - **Repository access**: chọn **Only select repositories** -> chọn `OfflineJudge`.
   - **Permissions -> Repository permissions -> Contents**: chọn **Read and write**.
   - Bấm **Generate token** và copy chuỗi `github_pat_...`.
2. Quay lại Google Sheet -> menu **OfflineJudge -> Cai dat GitHub Token & Repo**:
   - Repo mặc định: `quannd09/OfflineJudge`
   - Nhánh mặc định: `main`
   - Dán Token vừa tạo vào ô Token.

## Bước 3: Gửi Form cho mọi người nhập và chấm bài
1. Copy **Link Google Form** trong tab `HuongDan` gửi cho thí sinh nộp bài.
2. Khi mọi người nộp xong (hoặc bất cứ lúc nào):
   - Vào menu **OfflineJudge -> Day bai moi len GitHub cham ngay** (hệ thống gom các dòng chưa đồng bộ thành file `inbox/gsheet_<thoi_gian>.json` và đẩy lên GitHub).
   - Hoặc chọn **OfflineJudge -> Bat tu dong cham moi 5 phut** để tự động đẩy bài mới mà không cần bấm tay.
3. Sau khoảng 20-40 giây:
   - Xem bảng xếp hạng web: `https://quannd09.github.io/OfflineJudge/`
   - Hoặc trong Google Sheet chọn **OfflineJudge -> Cap nhat bang diem tu GitHub** để kéo toàn bộ điểm tổng hợp theo từng người dùng về tab `BangDiem` ngay trong Sheet.
