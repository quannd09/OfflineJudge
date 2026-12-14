# USACO 2023 January Contest, Gold - Bài 2: Tắt đèn (Lights Off)

- Giới hạn thời gian: 4.0 giây
- Giới hạn bộ nhớ: 256 MB
- Điểm tối đa: 1000 (chấm từng test)
- Nguồn: USACO 2023 January Gold (William Yue, Eric Yang, Benjamin Qi)

## Đề bài

Bessie muốn đi ngủ nhưng hệ thống đèn trong trang trại làm cô ấy thức giấc. Làm sao để tắt hết đèn?

Bessie có hai xâu nhị phân độ dài `N` (`2 <= N <= 20`), lần lượt biểu diễn trạng thái dãy đèn và dãy công tắc. Mỗi đèn đang bật (`1`) hoặc tắt (`0`). Mỗi công tắc đang kích hoạt (`1`) hoặc ngưng kích hoạt (`0`).

Một **bước thao tác** gồm đúng 3 hành động theo thứ tự sau:
1. Đảo trạng thái của đúng một công tắc tùy chọn (từ `0` sang `1` hoặc từ `1` sang `0`).
2. Với mỗi công tắc đang ở trạng thái kích hoạt (`1`), đảo trạng thái của đèn tương ứng ở cùng vị trí (đang bật thành tắt, đang tắt thành bật).
3. Xoay vòng phải dãy công tắc đi 1 vị trí. Cụ thể, nếu xâu công tắc ban đầu là `s_0 s_1 ... s_{N-1}` thì sau bước này trở thành `s_{N-1} s_0 s_1 ... s_{N-2}`.

Với `T` (`1 <= T <= 2 * 10^5`) bộ dữ liệu độc lập, hãy tìm số bước thao tác ít nhất để tắt toàn bộ đèn (đưa dãy đèn về toàn số `0`).

## Dữ liệu vào (stdin)

- Dòng đầu tiên chứa hai số nguyên `T` và `N`.
- `T` dòng tiếp theo, mỗi dòng gồm hai xâu nhị phân độ dài `N` (xâu thứ nhất là trạng thái đèn, xâu thứ hai là trạng thái công tắc).

## Kết quả ra (stdout)

- Với mỗi bộ dữ liệu, in ra trên một dòng số bước thao tác tối thiểu để tắt hết đèn.

## Ví dụ

### Ví dụ 1 - Input
```text
4 3
000 101
101 100
110 000
111 000
```

### Ví dụ 1 - Output
```text
0
1
3
2
```

### Giải thích ví dụ 1
- Bộ 1: Toàn bộ đèn đã tắt sẵn, cần 0 bước.
- Bộ 2: Ở bước 1, bấm đảo công tắc thứ 3 (dãy công tắc thành `101`, đảo đèn 1 và 3 thành `000`).
- Bộ 3: Lần lượt đảo công tắc thứ 1 ở bước 1, công tắc thứ 2 ở bước 2, và công tắc thứ 2 một lần nữa ở bước 3.
- Bộ 4: Đảo công tắc thứ 1 ở bước 1 và công tắc thứ 3 ở bước 2.

### Ví dụ 2 - Input
```text
1 10
1100010000 1000011000
```

### Ví dụ 2 - Output
```text
2
```
Cần tối thiểu 2 bước (đảo công tắc thứ 7 ở bước 1, sau đó đảo lại công tắc thứ 7 ở bước 2).

## Giới hạn điểm (Subtasks)

- Các test 3-5: `N <= 8`.
- Các test 6-13: `N <= 18`.
- Các test 14-20: Không có ràng buộc bổ sung.
