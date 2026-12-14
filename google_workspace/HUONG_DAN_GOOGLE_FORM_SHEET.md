# Hướng dẫn tạo Google Form nộp bài -> Google Sheet -> Chấm tự động trên GitHub

Quy trình cho phép gửi 1 đường link Google Form để học sinh/thí sinh nhập bài trực tiếp trên trình duyệt, dữ liệu tự đổ về Google Sheet và tự động đẩy sang GitHub Actions chấm điểm.

## Bước 1: Tạo Google Sheet và gắn Script (làm 1 lần, khoảng 2 phút)
1. Mở Google Drive và tạo một **Google Sheet** mới (đặt tên tùy ý, ví dụ `OfflineJudge - Nộp bài`).
2. Trên thanh menu của Sheet, chọn **Tiện ích mở rộng -> Apps Script**.
3. Xóa code mẫu trong `Code.gs`, dán toàn bộ nội dung file `google_workspace/Code.gs` vào và bấm **Lưu** (`Ctrl + S`).
4. Ở thanh công cụ phía trên:
   - Nếu tạo mới lần đầu: chọn hàm `createSubmissionFormAndSheet` -> bấm **Chạy**.
   - Nếu bạn đã có sẵn Form cũ chưa có dấu: chọn hàm `updateExistingFormToVietnamese` -> bấm **Chạy** (giữ nguyên link Form cũ, chỉ đổi toàn bộ chữ sang tiếng Việt có dấu).
5. Khi Google hỏi cấp quyền: chọn tài khoản Google của bạn -> **Nâng cao (Advanced) -> Đi tới ... (không an toàn) -> Cho phép (Allow)**.
6. Quay lại cửa sổ Google Sheet (bấm `F5` tải lại trang):
   - Bạn sẽ thấy tab **Hướng dẫn** chứa sẵn **Link Google Form gửi cho thí sinh**.
   - Tab **Câu trả lời biểu mẫu** đã được liên kết tự động với Form đó.
   - Thanh menu trên cùng xuất hiện menu mới **OfflineJudge**.

## Bước 2: Kết nối Google Sheet với GitHub (`quannd09/OfflineJudge`)
1. Tạo một Fine-grained Personal Access Token tại `https://github.com/settings/personal-access-tokens/new`:
   - **Repository access**: chọn **Only select repositories** -> chọn `OfflineJudge`.
   - **Permissions -> Repository permissions -> Contents**: chọn **Read and write**.
   - Bấm **Generate token** và copy chuỗi `github_pat_...`.
2. Quay lại Google Sheet -> menu **OfflineJudge -> Cài đặt GitHub Token**:
   - Dán Token vừa tạo vào ô nhập rồi bấm **OK**. Hệ thống sẽ tự kiểm tra quyền ghi tới `quannd09/OfflineJudge` và báo kết quả ngay.
   - Có thể bấm **OfflineJudge -> Kiểm tra kết nối GitHub** bất cứ lúc nào để xác nhận Token đã được lưu trong Google Sheet.

## Bước 3: Gửi Form cho mọi người nhập và chấm bài
1. Copy **Link Google Form** trong tab `Hướng dẫn` gửi cho thí sinh nộp bài.
2. Khi mọi người nộp xong (hoặc bất cứ lúc nào):
   - Vào menu **OfflineJudge -> Đẩy bài mới lên GitHub chấm ngay** (hệ thống gom các dòng chưa đồng bộ thành file `inbox/gsheet_<thời_gian>.json` và đẩy lên GitHub).
   - Hoặc chọn **OfflineJudge -> Bật tự động chấm mỗi 5 phút** để tự động đẩy bài mới mà không cần bấm tay.
3. Sau khoảng 20-40 giây:
   - Xem bảng xếp hạng web: `https://quannd09.github.io/OfflineJudge/`
   - Hoặc trong Google Sheet chọn **OfflineJudge -> Cập nhật bảng điểm từ GitHub** để kéo toàn bộ điểm tổng hợp theo từng người dùng về tab `Bảng điểm` ngay trong Sheet.
4. Khi bạn thêm bài tập mới vào GitHub (`problems/<MA_BAI>`):
   - Vào menu **OfflineJudge -> Đồng bộ danh sách bài tập vào Form** để danh sách lựa chọn `Mã bài tập (problem_id)` trên Google Form tự động cập nhật bài mới.
