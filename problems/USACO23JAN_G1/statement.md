# USACO 2023 January Contest, Gold - Bài 1: Tìm và Thay thế (Find and Replace)

- Giới hạn thời gian: 2.0 giây
- Giới hạn bộ nhớ: 256 MB
- Điểm tối đa: 1000 (chấm từng test)
- Nguồn: USACO 2023 January Gold (Benjamin Qi)

## Đề bài

Bessie đang sử dụng tính năng tìm và thay thế mạnh mẽ trong trình soạn thảo văn bản miV! Tính năng này cho phép chọn một chữ cái tiếng Anh viết thường `c` và thay thế mọi lần xuất hiện của `c` trong xâu hiện tại bằng một xâu khác rỗng gồm các chữ cái thường `s`.

Ví dụ, với xâu ban đầu `"ball"`, nếu Bessie chọn `c = 'l'` và `s = "na"`, xâu sẽ biến đổi thành `"banana"`.

Bessie bắt đầu từ xâu chỉ có một ký tự `"a"` và thực hiện lần lượt một số phép tìm và thay thế, thu được xâu cuối cùng `S`. Vì `S` có thể rất dài, cho hai số nguyên `l` và `r` thỏa mãn `1 <= l <= r <= min(|S|, 10^18)`, hãy xác định xâu con `S[l..r]` (từ ký tự thứ `l` đến ký tự thứ `r`, đánh số từ 1).

Dữ liệu đảm bảo tổng độ dài `|s|` qua tất cả các thao tác không vượt quá `2 * 10^5`, và `r - l + 1 <= 2 * 10^5`.

## Dữ liệu vào (stdin)

- Dòng đầu tiên gồm 3 số nguyên: `l`, `r` và số lượng thao tác.
- Mỗi dòng trong các dòng tiếp theo mô tả một thao tác gồm ký tự `c` và xâu `s` (các ký tự đều thuộc `'a'..'z'`).

## Kết quả ra (stdout)

- In ra xâu `S[l..r]` trên một dòng duy nhất.

## Ví dụ

### Input
```text
3 8 4
a ab
a bc
c de
b bbb
```

### Output
```text
bdebbb
```

### Giải thích ví dụ
Quá trình biến đổi xâu qua 4 thao tác:
```text
a -> ab -> bcb -> bdeb -> bbbdebbb
```
Xâu con từ vị trí 3 đến vị trí 8 của `"bbbdebbb"` là `"bdebbb"`.

## Giới hạn điểm (Subtasks)

- Các test 2-7: `sum(|s|), r - l + 1 <= 2000`.
- Các test 8-15: Không có ràng buộc bổ sung.
