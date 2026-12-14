# USACO 2023 January Contest, Gold - Bài 3: Lộ trình của bò (Moo Route)

- Giới hạn thời gian: 2.0 giây
- Giới hạn bộ nhớ: 256 MB
- Điểm tối đa: 1000 (chấm từng test)
- Nguồn: USACO 2023 January Gold (Brandon Wang, Claire Zhang, Benjamin Qi)

## Đề bài

Bác nông dân Nhoj thả Bessie ở giữa cánh đồng trống! Tại thời điểm `t = 0`, Bessie đứng ở vị trí `x = 0` trên trục số vô hạn. Cô ấy đi tìm lối thoát bằng cách mỗi giây di chuyển sang trái hoặc sang phải đúng `1` đơn vị. Tuy nhiên không có lối thoát nào cả, và sau `T` giây, Bessie quay về vị trí `x = 0`.

Bác nông dân Nhoj theo dõi Bessie nhưng chỉ biết số lần Bessie đi qua các điểm `x = 0.5, 1.5, 2.5, ..., (N - 1).5`, được cho bởi mảng `A_0, A_1, ..., A_{N-1}` (`1 <= N <= 10^5`, `1 <= A_i <= 10^6`). Bessie không bao giờ đi tới `x > N` hoặc `x < 0`.

Lộ trình của Bessie có thể biểu diễn bằng một xâu độ dài `T = sum(A_i)` gồm các ký tự `'L'` (đi trái) và `'R'` (đi phải), trong đó ký tự thứ `i` cho biết hướng di chuyển của Bessie ở giây thứ `i`. Số lần đổi hướng được định nghĩa là tổng số lần xuất hiện xâu con `"LR"` cộng với tổng số lần xuất hiện xâu con `"RL"` trong xâu lộ trình.

Hãy giúp bác nông dân Nhoj đếm số lộ trình hợp lệ khớp với mảng `A` sao cho số lần đổi hướng là nhỏ nhất có thể. Dữ liệu đảm bảo luôn tồn tại ít nhất một lộ trình hợp lệ.

## Dữ liệu vào (stdin)

- Dòng đầu tiên chứa số nguyên `N`.
- Dòng thứ hai chứa `N` số nguyên `A_0, A_1, ..., A_{N-1}`.

## Kết quả ra (stdout)

- In ra số lượng lộ trình thỏa mãn theo modulo `10^9 + 7`.

## Ví dụ

### Input
```text
2
4 6
```

### Output
```text
2
```

### Giải thích ví dụ
Bessie phải đổi hướng ít nhất 5 lần. Có đúng 2 lộ trình đạt số lần đổi hướng tối thiểu là 5:
```text
RRLRLLRRLL
RRLLRRLRLL
```

## Giới hạn điểm (Subtasks)

- Các test 2-4: `N <= 2` và `max(A_i) <= 10^3`.
- Các test 5-7: `N <= 2`.
- Các test 8-11: `max(A_i) <= 10^3`.
- Các test 12-21: Không có ràng buộc bổ sung.
