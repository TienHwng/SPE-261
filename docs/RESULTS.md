# Kết quả lưới thí nghiệm c = 1, 2, 4 — SPE-CC-005, giai đoạn 2

Tổng hợp ngày 28/11/2026 từ `data/run_logs/real_all.log`, `data/real/` (140 CSV), `data/sim/` (140 CSV), `data/report/report.md`, `data/report/r_vs_rho.png`, cùng hai phép tính thêm ở mục 3 và 4.4. Bộ 9 hình đầy đủ (vẽ lại 29/11/2026) nằm ở mục 6.1. Đơn vị: ms, req/s.

**Đọc trước:** mục 1–7 là số trước khi sửa mô hình (bản lưu ở `data/report_before_fix/`). Mục 8 là kết quả sau khi thêm `SocketLP` và bước đọc chờ CPU (R3, 28/11), so sánh với số trước.

Cấu hình: `d_io` = 100 ms, `s_cpu` = 20 ms, 5 rep mỗi ô, cửa sổ đo `[10 s, 70 s)`, drain 10 s. Lưới thật chạy từ 23:53 ngày 27/11 tới 02:43 ngày 28/11 (khoảng 2 giờ 50 phút), trên máy và phiên bản ghi ở `docs/CODE_GUIDE.md` Phụ lục B: Python 3.12.5, Python 3.13.17 free-threaded, Java 21.0.13.1.

---

## 1. Log chạy (`data/run_logs/real_all.log`)

### 1.1 Cách đọc từng loại dòng

| Dòng | Nghĩa |
|---|---|
| `N cells to run in real mode, estimated ...` | đầu mỗi cơ chế: 20 ô (eventloop), 60 ô (Java), 60 ô (threads) |
| `[i/N] <file>.csv` | bắt đầu ô thứ i |
| `loadgen ... sent=S unfinished=U schedule lag mean=L ms max=M ms` | client đã gửi S request; U request chưa có trả lời khi hết drain; L là độ trễ trung bình giữa lịch gửi và lúc gửi thật. WARNING khi L > 2 ms |
| `sanity <file>: {lost, disorder, s_mean, max_cpu_overlap, capacity_per_s}` | tự kiểm một lần chạy thật (giải thích ở 1.2). INFO là đạt, WARNING là có điều kiện sai |

### 1.2 Kết quả tự kiểm của 140 ô

| Chỉ số | Kết quả | Đánh giá |
|---|---|---|
| `unfinished`, `lost` | 0 ở cả 140 ô | mọi request đều được trả lời trong thời gian drain |
| `s_mean` (CPU time trung bình) | 18,6–21,9 ms ở mọi ô. Theo cơ chế: eventloop 19,5–21,6; threads 18,6–21,9; Java 20,0–21,0 | `burn` được calibrate đúng ở cả 3 cơ chế, kể cả khi tải nặng |
| `max_cpu_overlap` | ≤ c ở 139/140 ô | c đúng là c đơn vị CPU (riêng ô `threads_py313_c2_l80_r2`, xem 1.3) |
| `capacity_per_s` | xấp xỉ c × 50 | khớp với `s_mean` |
| `schedule lag` | median 0,98 ms; 1 ô có WARNING (trung bình 3,06 ms, lúc 00:00:18, thuộc phần eventloop) | client không phải điểm nghẽn |
| `disorder` | 12 request ở 3 ô | xem 1.3 |

### 1.3 Ba ô có `disorder` > 0

| Ô | Chi tiết (đọc từ CSV) | Kết luận |
|---|---|---|
| `threads_py313_c2_l80_r2` | 10 request liên tiếp (req 4104–4113, quanh giây thứ 51,5) có `t_cpu_start` sớm hơn `t_io_end` từ 53 tới 80 ms; req 4104 có `t_cpu_end` sớm hơn `t_cpu_start` 65 ms. Sanity cũng báo `max_cpu_overlap = 3 > c = 2` | Đồng hồ hệ thống bị chỉnh **lùi** khoảng 65–80 ms giữa lúc server đọc `t_recv` và lúc đọc `t_cpu_start`. Server dùng wall-clock, và `t_io_end` được tính bằng `t_recv + d_io` chứ không đọc đồng hồ, nên khi đồng hồ lùi thì các mốc sau có vẻ đi ngược. Đây không phải lỗi cơ chế. **Đã chạy lại lúc 15:52 ngày 28/11:** `disorder` 0, `max_cpu_overlap` 2, `s_mean` 19,2 ms. Các bảng trong file này vẫn là số trước khi chạy lại (bản lưu ở `data/report_before_fix/`) |
| `virtual_java21_c1_l45_r3` | 1 request: `t_cpu_start` sớm hơn `t_io_end` 0,038 ms | chênh nhỏ của đồng hồ hoặc lúc thức dậy, không đáng kể |
| `threads_py313_c4_l40_r5` | 1 request: lệch 0,043 ms | như trên |

---

## 2. Kiểm transient (warm-up)

Dùng initial data deletion: với mỗi ô, lấy `r_server` theo thứ tự gửi, trung bình qua 5 rep, rồi tính relative change khi bỏ dần l request đầu.

| Chỉ số | Kết quả |
|---|---|
| Relative change lớn nhất trong 10 s đầu | ≤ 2 % ở 24/28 ô; 4 ô vượt 2 % là eventloop λ = 45 (5,6 %), Java c = 4 λ = 180 (4,6 %), Java c = 2 λ = 90 (2,6 %), Java c = 4 λ = 160 (2,2 %) |
| Dao động của đường cong sau 10 s | ≤ 3 % ở hầu hết các ô; lớn nhất là 11 % (eventloop, λ = 45), 7,9 % (eventloop, λ = 25), 6,0 % (Java, c = 2, λ = 90) |

**Sửa ngày 28/11:** câu trước đây "không ô nào có knee sau 10 s" là đọc bằng mắt. Khi đo bằng quy tắc `KNEE_TOL` = 2 % (`python3 -m analysis.compare --evidence`, số liệu ở `docs/CONSTANTS.md`):
- 25/28 ô có knee ≤ 4,7 s.
- 3 ô có knee 19–22 s: eventloop λ = 45, eventloop λ = 25 (do rep 1 lệch), Java c = 4 λ = 180.

Ở 3 ô này, trung bình tiếp tục tăng khi bỏ thêm dữ liệu đầu, nên giá trị báo cáo có thể thấp hơn giá trị ổn định vài phần trăm. Sim cũng bắt đầu từ hệ rỗng và dùng cùng cửa sổ, nên validation vẫn so cùng điều kiện. **Kết luận: giữ `warmup_s = 10`, ghi 3 ô này là giới hạn trong báo cáo.**

---

## 3. Bảng (a): tóm tắt từng ô

### 3.1 Cách đọc các cột

| Cột | Nghĩa |
|---|---|
| `m` | số rep (5) |
| `x ± h` | trung bình qua 5 rep ± nửa độ rộng CI 95 % (t với 4 bậc tự do vì máy có scipy) |
| `throughput` | request hoàn thành có `t_send` trong cửa sổ đo / 60 s |
| `r_server_mean`, `r_server_p95` | `t_reply − t_recv_server`: thời gian tính từ lúc server nhận được dòng request |
| `r_client_mean` | `t_recv_client − t_send`: thời gian client thấy. Trong sim, cột này bằng `r_server` theo giả định |
| `w_mean` | `t_cpu_start − t_io_end`: chờ CPU sau khi I/O xong |
| `s_mean` | `t_cpu_end − t_cpu_start`: CPU time |
| `utilization` | tỉ lệ thời gian CPU bận vì `burn`, chia cho c (trung bình theo thời gian) |
| `theory r` | d_io + M/D/1 khi c = 1; d_io + M/M/c (xấp xỉ) khi c > 1, tính với s = 20 ms đúng |

### 3.2 Hệ thật

Phần chung ở mọi ô:
- `utilization` ≈ `rho_offered`.
- `s_mean` ≈ 20 ms.
- Throughput bằng λ, vì đây là open loop dưới công suất.

Khác biệt nằm ở `w` và ở khoảng `r_client − r_server`.

| Cơ chế, c | ρ = 0,2 | 0,5 | 0,8 | 0,9 | Nhận xét |
|---|---|---|---|---|---|
| eventloop, c = 1: r / w | 125,0 / 4,6 | 169,9 / 49,5 | 344,8 / 224,8 | 716,5 / 596,4 | `w` tăng rất nhanh; `r_client` là 130 / 222 / 548 / 1 282 |
| threads, c = 1 | 130,0 / 9,8 | 136,9 / 16,8 | 165,9 / 46,0 | 202,5 / 82,9 | gần M/D/1 (122,5 / 130 / 160 / 210); `r_client` chỉ lớn hơn `r_server` khoảng 1–1,5 ms |
| Java, c = 1 | 128,1 / 7,1 | 142,5 / 22,1 | 201,9 / 81,7 | 302,9 / 182,8 | `r_client` là 133 / 158 / 273 / 475 |
| threads, c = 2 | 127,3 / 7,2 | 130,0 / 10,2 | 146,2 / 26,2 | 183,2 / 62,9 | |
| Java, c = 2 | 127,2 / 6,3 | 139,6 / 19,2 | 238,0 / 117,9 | 365,0 / 244,9 | CI rất rộng ở ρ ≥ 0,8 (±94, ±226) |
| threads, c = 4 | 127,1 / 6,6 | 127,0 / 7,3 | 133,0 / 13,3 | 149,3 / 29,2 | |
| Java, c = 4 | 124,9 / 4,3 | 128,3 / 8,0 | 281,7 / 161,6 | 466,4 / 346,3 | CI rộng (±79, ±207) |

Ở tải thấp (ρ = 0,2), `w` vẫn khác 0: 4–10 ms. Sim cho 0,04–3 ms. Phần chênh này là chi phí cố định của hệ thật mà mô hình không có. Với threads, đó là thời gian đưa việc sang thread pool và đánh thức thread; với cả ba cơ chế, còn có độ trễ thức dậy sau khi sleep.

### 3.3 Sim

- Sim của mọi cơ chế cho kết quả gần nhau ở cùng (c, λ). Lý do là sim chỉ khác nhau ở trace `s` và `d_io` lấy từ ô λ nhỏ nhất của từng cơ chế. Trên biểu đồ, các đường sim nét đứt gần như chồng lên nhau.
- **Ở c = 1, sim cao hơn M/D/1 một chút** (ví dụ 228,5 so với 210 ở ρ = 0,9). Lý do:
  - `s` trong trace có biến động, còn M/D/1 coi `s` là hằng số.
  - `s_mean` của trace là 20,3 ms chứ không phải 20 ms, nên tải thật của sim là 0,92 chứ không phải 0,90.
  - Gần bão hòa, `w` rất nhạy với một chênh nhỏ như vậy.
- **Ở c > 1, M/M/c cho số cao hơn sim**, vì nó giả định `s` có phân phối mũ, biến động hơn nhiều so với thực tế. Cột này chỉ để tham khảo, đúng như nhãn `approx.`.

---

## 4. Bảng (b): validation sim so với real

### 4.1 Cách đọc

| Cột | Nghĩa |
|---|---|
| `real` | trung bình qua 5 rep của hệ thật |
| `sim (95% CI)` | trung bình ± nửa độ rộng CI của sim |
| `rel. err` | (sim − real) / real. Âm nghĩa là sim **thấp hơn** thật |
| `real − sim (95% CI)` | CI của hiệu, tính theo quan sát không ghép cặp. Nếu 0 nằm ngoài CI thì khác biệt có ý nghĩa thống kê |
| `result` | PASS khi `real` nằm trong CI của sim **hoặc** \|rel. err\| ≤ 10 % (quy ước nhóm) |

### 4.2 Hai lưu ý quan trọng khi đọc

1. **Throughput PASS 28/28 là chuyện đương nhiên, không chứng minh gì.** Sim và client dùng cùng chuỗi thời điểm đến (cùng seed), và không request nào bị mất. Vì vậy số request hoàn thành trong cửa sổ ở sim và ở thật bằng nhau gần như tuyệt đối. Báo cáo không nên dùng dòng throughput làm bằng chứng validation.
2. **Phần lớn PASS của `r_server` là nhờ ngưỡng 10 %, không phải nhờ CI.** Trong 56 dòng `r_server` (mean và p95):
   - 6 dòng có `real` nằm trong CI của sim;
   - 26 dòng PASS chỉ vì lệch ≤ 10 %;
   - 24 dòng FAIL.

   Trong 32 dòng PASS, có 23 dòng mà CI của hiệu **không chứa 0**, tức sim và thật khác nhau có ý nghĩa, chỉ là lệch nhỏ. Báo cáo cần ghi rõ điều này khi nêu tỉ lệ PASS.

### 4.3 Kết quả theo cơ chế

| Cơ chế | r_server mean PASS | r_server p95 PASS | Các ô FAIL |
|---|---|---|---|
| threads_py313 | 10/12 | 10/12 | ρ = 0,9 ở c = 1 (sim **cao hơn** thật 11,5 %) và c = 2 (sim thấp hơn 12 %) |
| virtual_java21 | 6/12 | 4/12 | c = 1: λ = 40 (cả hai), λ = 25 (p95); c = 2: λ = 50, 80, 90; c = 4: λ = 160, 180, λ = 100 (p95) |
| eventloop_py312 | 1/4 | 1/4 | λ = 25, 40, 45: sim thấp hơn thật 23 %, 52 %, 68 % |

**Threads (cơ chế 2): mô hình khớp.**
- Ở mọi ô có ρ ≤ 0,8, sim thấp hơn thật đều khoảng 3–6 % (5–7 ms). Đây là chi phí cố định nêu ở 3.2.
- Hai ô FAIL ở ρ = 0,9 có CI rất rộng. Gần bão hòa, `w` rất nhạy với chênh lệch nhỏ của `s`: sim dùng `s` khoảng 20,3 ms (trace ở λ nhỏ nhất), trong khi `s` thật ở ô c = 1, λ = 45 là 19,6 ms.

**Event loop (cơ chế 1) và Java (cơ chế 3): mô hình thiếu một hàng chờ.** Đây là phép đo thêm, tính từ CSV: thời gian **trước** khi server ghi `t_recv_server`, tức `t_recv_server − t_send`.

| Cơ chế, c | ρ = 0,2 | 0,5 | 0,8 | 0,9 |
|---|---|---|---|---|
| eventloop, c = 1 | 4,9 | 48,5 | 198,7 | 526,8 |
| Java, c = 1 | 4,4 | 16,4 | 74,4 | 170,9 |
| Java, c = 2 | 2,1 | 15,1 | 97,5 | 210,3 |
| Java, c = 4 | 1,0 | 5,5 | 130,1 | 292,6 |
| threads, c = 1 / 2 / 4 | 0,7–2,0 ở mọi ô | | | |

`t_recv_client − t_reply` luôn khoảng 0,2–0,3 ms, nên phần chênh giữa `r_client` và `r_server` gần như toàn bộ nằm ở **trước** `t_recv_server`.

Giải thích theo code:
- **Event loop:** đọc dòng request (`await reader.readline()`) chạy trên chính thread của event loop. Khi thread đó đang `burn` 20 ms cho request khác, request mới phải chờ.
- **Java:** đọc dòng request (`in.readLine()`) chạy trên virtual thread. Virtual thread cần một carrier, và carrier đang bận `burn`.
- **Threads:** mỗi connection có kernel thread riêng, không bị giới hạn bởi c, nên đọc request ngay. Chỉ phần CPU mới đi vào pool c thread.

Như vậy, ở cơ chế 1 và 3, mỗi request **dùng đơn vị CPU hai lần**: một lần ngắn để đọc request, rồi một lần 20 ms cho `burn`. Mô hình DES coi việc đọc là tức thì: request vào nút I/O ngay khi đến. Phần chờ để được đọc (và mọi công việc ngoài `burn` mà thread hay carrier phải làm) vừa nằm ngoài `r_server`, vừa xen vào hàng chờ CPU làm `w` tăng. Đây là lý do sim thấp hơn thật, và chênh lệch tăng theo tải.

Còn lại một điểm **chưa giải thích được**: ở Java, kết quả từng rep chia hai nhóm.

| Ô | r_server / w của 5 rep |
|---|---|
| Java c = 2, λ = 80 | 326/206, 312/192, 173/53, 168/48, 211/90 |
| Java c = 2, λ = 90 | 587/467, 540/420, 246/126, 229/109, 222/102 |
| Java c = 4, λ = 160 | 169/49, 299/179, 321/201, 310/190, 309/189 |
| Java c = 4, λ = 180 | 464/344, 182/62, 605/485, 557/437, 523/403 |
| eventloop λ = 25 | 252/130, 146/26, 157/37, 144/25, 151/30 (rep 1 lệch hẳn) |
| threads c = 2, λ = 90 (để so sánh) | 184/63, 217/97, 171/51, 161/41, 183/62 |

Có rep gần với sim, có rep chậm gấp 2–3 lần. Nguyên nhân có thể là cách JDK cấp carrier cho virtual thread, hoặc nhiễu từ JIT, GC hay hệ điều hành. Đây là giả thuyết, chưa đo.

---

## 5. Bảng (c): so sánh cơ chế trên hệ thật

### 5.1 Cách đọc

- Cột `difference` = cơ chế trước − cơ chế sau. Âm nghĩa là cơ chế trước **nhanh hơn**.
- `significant = yes` khi 0 nằm ngoài CI 95 % của hiệu.
- c = 1 so cả 3 cơ chế; c = 2 và 4 chỉ so threads với Java.

### 5.2 Kết quả

| c, λ | Kết quả (r_server_mean) |
|---|---|
| c = 1, λ = 10 | event loop nhanh nhất: nhanh hơn threads 5,1 ms và Java 3,1 ms; threads chậm hơn Java 2,0 ms. Đều có ý nghĩa nhưng nhỏ |
| c = 1, λ = 25 | threads nhanh hơn Java 5,6 ms (có ý nghĩa); event loop so với hai cơ chế kia không có ý nghĩa vì CI rộng (rep 1 lệch) |
| c = 1, λ = 40 | threads < Java < event loop: event loop chậm hơn threads 178,8 ms và Java 142,9 ms; threads nhanh hơn Java 36,0 ms. Đều có ý nghĩa |
| c = 1, λ = 45 | như trên, chênh lớn hơn: event loop chậm hơn threads 513,9 ms; threads nhanh hơn Java 100,4 ms |
| c = 2, λ = 20 | không khác nhau (0,1 ms) |
| c = 2, λ = 50 | threads nhanh hơn Java 9,6 ms (có ý nghĩa) |
| c = 2, λ = 80, 90 | threads nhanh hơn 92–182 ms nhưng **không có ý nghĩa**, vì Java dao động mạnh giữa các rep |
| c = 4, λ = 40 | Java nhanh hơn 2,2 ms (có ý nghĩa, rất nhỏ) |
| c = 4, λ = 100 | không khác nhau |
| c = 4, λ = 160, 180 | threads nhanh hơn 148,7 ms và 317,1 ms (có ý nghĩa) |

Throughput giống nhau ở mọi cặp, vì cùng chuỗi đến. Dòng `r_client_mean` cho cùng kết luận, với chênh lệch lớn hơn, vì cộng thêm phần chờ trước `t_recv_server` ở mục 4.3.

**Tóm lại:**
- Ở tải thấp, ba cơ chế ngang nhau (chênh vài ms).
- Từ ρ = 0,8, kernel thread với GIL tắt cho response time thấp nhất và ổn định nhất.
- Virtual thread đứng thứ hai và dao động mạnh giữa các rep.
- Event loop một thread kém nhất, vì việc đọc request và CPU work dùng chung một thread.

---

## 6. Biểu đồ (d): `r_vs_rho.png`

- Mỗi ô là một mức c; trục x là `rho_offered`, trục y là `r_server` trung bình ± CI. Nét liền có chấm là hệ thật, nét đứt là sim; ô c = 1 có thêm đường chấm xám d_io + M/D/1.
- **c = 1:**
  - Threads (cam) bám sát sim và M/D/1.
  - Java (xanh lá) tách khỏi sim từ ρ = 0,8.
  - Event loop (xanh dương) tách từ ρ = 0,5 và lên tới khoảng 716 ms ở ρ = 0,9.
  - Các đường sim nét đứt của ba cơ chế gần như trùng nhau, nên đường sim xanh dương bị che.
- **c = 2 và c = 4:** threads thật trùng gần như hoàn toàn với sim. Java thật tách lên rất cao ở ρ = 0,8–0,9, với thanh CI rất dài.

Các ý ở trên đọc từ hình **trước khi sửa mô hình**. Hình hiện tại và toàn bộ các metric khác nằm ở mục 6.1.

### 6.1 Bộ biểu đồ đầy đủ (sau khi sửa mô hình, vẽ lại 29/11/2026)

`make analysis` vẽ 9 hình vào `data/report/` và nhúng chúng vào cuối `data/report/report.md` (phần (d)). Bảy hình
đầu mỗi hình là một metric của bảng (a) theo `rho_offered`: mỗi c một ô, màu theo cơ chế, nét liền là hệ thật, nét
đứt là sim, thanh lỗi là CI 95 %, nét chấm xám là đường tham chiếu (nếu có). Hai hình cuối vẽ bảng (b) và (c). Số
trong các ý dưới đây lấy từ bảng (a) và (c), không đọc bằng mắt trên hình.

**1. `r_server` trung bình**, tham chiếu d_io + M/D/1 khi c = 1.

![r_server mean](../data/report/r_vs_rho.png)

- c = 1, ρ = 0,9: event loop thật 716 ms, sim 309 ms. Threads thật 203 ms, sim 226 ms, M/D/1 210 ms. Java thật
  303 ms, sim 410 ms (sim cao hơn, xem ý 5).
- c = 4, ρ = 0,9: Java thật 466 ms, sim 178 ms; threads bám sim.

**2. `r_client` trung bình** (gồm cả thời gian chờ được đọc).

![r_client mean](../data/report/r_client_vs_rho.png)

- Cùng hình dạng với ý 1 nhưng khoảng cách lớn hơn: event loop c = 1, ρ = 0,9 thật 1 282 ms, sim 493 ms.
- Threads gần như bằng `r_server` (203 so với 203 ms): bước đọc của threads không chờ CPU.

**3. `r_server` p95.** Không có đường tham chiếu (slide không có công thức phân vị cho M/D/1).

![r_server p95](../data/report/r_p95_vs_rho.png)

- Event loop c = 1, ρ = 0,9: thật 1 535 ms, sim 626 ms. Java c = 4, ρ = 0,9: thật 831 ms, sim 290 ms.
- Đuôi phân phối lệch nhiều hơn trung bình, cùng hai cơ chế và cùng vùng tải như ý 1.

**4. `w`, thời gian chờ CPU**, tham chiếu w của M/D/1 khi c = 1.

![w mean](../data/report/w_vs_rho.png)

- Phần lớn khoảng lệch của `r_server` nằm ở đây: event loop c = 1, ρ = 0,9 có w thật 596 ms, sim 189 ms, M/D/1
  90 ms. Threads thật 83 ms, sát M/D/1.
- Java c = 4, ρ = 0,9: w thật 346 ms, sim 57 ms.

**5. `s`, thời gian CPU mỗi request**, tham chiếu s_cpu = 20 ms.

![s mean](../data/report/s_vs_rho.png)

- Mọi ô nằm trong 19,6–20,9 ms, tức trong ±5 % của 20 ms (trục y được phóng to nên trông có vẻ dao động lớn).
- Java thật giảm từ 20,9 ms (ρ = 0,2) xuống 20,1 ms (ρ = 0,9), còn sim giữ khoảng 20,9 ms ở mọi mức. Vì vậy ở c = 1,
  ρ = 0,9, sim của Java có tải 0,95 so với 0,91 của hệ thật, và cho `r_server` cao hơn hệ thật (ý 1).

**6. Throughput**, tham chiếu X = λ.

![throughput](../data/report/throughput_vs_rho.png)

- Mọi điểm nằm trên đường X = λ: không mất request ở bất kỳ ô nào. Throughput của sim bằng của hệ thật vì cùng
  chuỗi thời điểm đến, nên throughput PASS là hiển nhiên (đã ghi ở mục 7).

**7. Utilization mỗi đơn vị CPU**, tham chiếu U = ρ_offered (utilization law U = X·s/c).

![utilization](../data/report/utilization_vs_rho.png)

- Mọi điểm nằm sát đường U = ρ. Lệch lớn nhất là sim Java c = 1, ρ = 0,9 (0,95), cùng nguyên nhân với ý 5.

**8. Bảng (b) dạng hình:** sai số tương đối (sim − real)/real. Dải xám là ±10 %; chấm đặc là PASS (số đo nằm trong
CI 95 % của sim, hoặc lệch không quá 10 %), chấm rỗng là FAIL.

![validation](../data/report/validation_rel_err.png)

- Các điểm FAIL dồn vào hai vùng:
  - event loop c = 1 từ ρ = 0,5: sim thấp hơn 20–62 %;
  - Java c = 2 và c = 4 từ ρ = 0,8: sim thấp hơn 30–70 %.
- Threads chỉ FAIL ở ρ = 0,9 với c = 1 và c = 2.
- Java c = 1 ở ρ = 0,9 có sim cao hơn (+35 % `r_server`) nhưng vẫn PASS vì nằm trong CI rộng của sim.
- Hình này cho thấy ngay điều mục 8 kết luận: mô hình đúng cho threads, lệch có hệ thống cho event loop và Java ở
  tải cao.

**9. Bảng (c) dạng hình:** hiệu giữa các cặp cơ chế (hệ thật) ± CI 95 %. Chấm đặc là có ý nghĩa thống kê (0 nằm ngoài
CI).

![mechanism comparison](../data/report/mechanism_diff.png)

- c = 1:
  - event loop chậm hơn hẳn threads và Java từ ρ = 0,8. Ở ρ = 0,9, `r_server` chậm hơn 514 ± 132 ms so với threads
    và 414 ± 134 ms so với Java.
  - Threads nhanh hơn Java ở mọi mức từ ρ = 0,5.
- c = 4: threads nhanh hơn Java 149 ± 79 ms ở ρ = 0,8 và 317 ± 207 ms ở ρ = 0,9. c = 2 ở ρ = 0,9 thì không có ý
  nghĩa thống kê, vì CI của Java quá rộng.
- Throughput không có cặp nào khác nhau có ý nghĩa thống kê, đúng như dự đoán khi không mất request.

---

## 7. Kết luận và việc tiếp theo

**Kết luận chính:**
1. Hệ đo đáng tin: không mất request, `s` đúng 20 ms, c đúng bằng c đơn vị CPU, client không nghẽn, warm-up 10 s đủ. Riêng ô `threads_py313_c2_l80_r2` bị đồng hồ chỉnh lùi.
2. Mô hình tandem "I/O rồi c CPU FIFO" **validate được cho kernel thread** (lệch 3–6 % ở ρ ≤ 0,8).
3. Mô hình **không validate được cho event loop và virtual thread** từ tải trung bình. Số đo chỉ ra lý do: hai cơ chế này dùng đơn vị CPU cả cho bước đọc request, tạo một hàng chờ trước `t_recv_server` mà mô hình không có.
4. So sánh cơ chế: tải thấp như nhau; tải cao xếp hạng threads < Java < event loop (response time).

**Giả định cần ghi trong báo cáo:**
- Ngưỡng PASS 10 % (quy ước nhóm), và phần lớn PASS là nhờ ngưỡng này (mục 4.2).
- Throughput PASS là hiển nhiên do cùng chuỗi đến.
- 5 rep.
- Sim không có network và không có bước accept hay đọc request.
- Service time lấy từ trace ở λ nhỏ nhất.

**Việc nên làm:**
1. Chạy lại ô bị đồng hồ chỉnh lùi, rồi phân tích lại (khoảng 2 phút):
   ```
   rm data/real/threads_py313_c2_l80_r2.csv
   make real-matrix ARGS="--only threads_py313 --c 2"
   make analysis
   ```
2. Tùy chọn để làm báo cáo chắc hơn:
   - **Cải tiến mô hình cho cơ chế 1 và 3:** thêm bước đọc request dùng chung đơn vị CPU, rồi validate lại. Đây là thay đổi mô hình, cần duyệt trước.
   - **Kiểm giả thuyết về Java:** xem phân bố `w` theo thời gian trong các rep chậm.
   - **Chạy c = 8** (giới hạn phần cứng).

---

## 8. Sau khi sửa mô hình (R3, 28/11/2026)

Mô hình mới (phương án A, `docs/flow.md` mục "Thay đổi R3"):
- `SocketLP` thêm trễ `d_net` (khoảng 1 ms, lấy từ trace).
- Ở eventloop và Java, bước đọc request chờ trong hàng FIFO chung tới khi có đơn vị CPU rảnh, nhưng không giữ CPU.
- Threads đọc ngay.
- Sim sinh `r_client` riêng, không còn bằng `r_server`.

Số thật không đổi, trừ ô `threads_py313_c2_l80_r2` đã chạy lại.

### 8.1 Kiểm chạy

| Bước | Kết quả |
|---|---|
| `make test` | 26/26 OK (thêm 3 test của bước đọc), 277 s |
| `make sim-matrix ARGS="--force"` | 140/140 ô, mọi ô `jobs_left = 0 = inside`, `order_violations = 0`, `max_busy ≤ c`. Chạy 10 phút 52 giây, khớp tốc độ 1 150–1 270 jobs/s (dòng ước lượng in "1 min" vì `SIM_JOBS_PER_S` = 8 000) |
| Ô chạy lại | real `r_server` của threads c = 2 λ = 80 từ 146,2 xuống 142,7 ms; vẫn PASS |

### 8.2 Validation trước và sau (rel. err = (sim − real)/real của `r_server_mean`)

| Ô | Trước | Sau | `r_client_mean` sau | Nhận xét |
|---|---|---|---|---|
| eventloop λ = 10 | −1,4 % | −1,1 % | −2,2 % PASS | |
| eventloop λ = 25 | −23,0 % | −20,2 % | −32,6 % FAIL | real có rep 1 lệch (CI ±57) |
| eventloop λ = 40 | −51,7 % | −43,1 % | −51,1 % FAIL | |
| eventloop λ = 45 | −68,1 % | −56,8 % | −61,5 % FAIL | |
| Java c = 1 λ = 25 | −7,0 % (p95 FAIL) | −3,1 % (p95 PASS) | −3,0 % PASS | |
| Java c = 1 λ = 40 | −11,7 % FAIL | +7,4 % PASS (trong CI) | +12,2 % PASS (trong CI) | |
| Java c = 1 λ = 45 | −1,3 % | +35,2 % PASS (chỉ nhờ CI rộng ±112) | +46,1 % FAIL | sim **cao hơn** thật, xem 8.3 |
| Java c = 2 λ = 50 | −10,4 % FAIL | −9,5 % PASS (sát ngưỡng) | −14,6 % FAIL | |
| Java c = 2 λ = 80 / 90 | −38,8 / −47,4 % | −30,8 / −31,7 % | −38,7 / −35,6 % FAIL | real dao động mạnh giữa các rep |
| Java c = 4 λ = 160 / 180 | −53,9 / −68,0 % | −51,2 / −61,8 % | −63,1 / −69,9 % FAIL | như trên |
| threads (mọi ô) | không đổi | không đổi | lệch giống `r_server` (−5 % … +12 %) | đúng thiết kế: threads chỉ thêm d_net |

**Đếm PASS:**
- **`r_server` (56 dòng mean + p95):** FAIL giảm từ 24 xuống 20.
- **`r_server_mean` theo cơ chế:** threads 10/12 (không đổi), eventloop 1/4 (không đổi), Java tăng từ 6/12 lên 8/12. `r_server_p95` của Java tăng từ 4/12 lên 6/12.
- **`r_client_mean` (lần đầu được validate):** 17/28 PASS, gồm threads 10/12, Java 6/12, eventloop 1/4.

### 8.3 Đọc kết quả

**1. Mô hình mới đi đúng hướng nhưng chỉ giải thích được một phần.**
- Sim `r_server` của eventloop ở λ = 45 tăng từ 228 lên 309 ms; thật là 716. Khoảng cách giảm từ 488 xuống 407 ms, tức khoảng 17 %. Ở λ = 40, mức giảm cũng khoảng 17 % (178 xuống 149 ms).
- Nguyên nhân là bước đọc phải chờ: các request được đọc dồn ngay sau mỗi lần `burn` xong, rồi 100 ms sau lại đến CPU dồn dập, nên `w` tăng.

**2. Phần còn thiếu của eventloop nằm ở `w` và ở thời gian chờ được đọc.**
- Ở λ = 45, `w` thật là 596 ms, sim chỉ 189 ms.
- Thời gian chờ trước khi được đọc, tính bằng `r_client − r_server`: thật 565 ms, sim 184 ms. Ở λ = 40: thật 204 ms, sim 72 ms.
- Có hai giả thuyết:
  - **(H1)** Loop thread còn làm việc CPU khác ngoài `burn` cho mỗi request (accept, tạo task, write, close), mà mô hình coi là 0.
  - **(H2)** asyncio không phục vụ bước đọc và `burn` theo FIFO.

**Phép đo (28/11, chỉ đọc `data/real`, không sửa mô hình).**
- Xét các cặp `burn` liên tiếp a, b ở c = 1, chỉ khi có hàng đợi, tức `t_io_end` của b ≤ `t_cpu_end` của a.
- Đo khoảng trống `t_cpu_start(b) − t_cpu_end(a)`, và số request được đọc trong khoảng đó (có `t_recv_server` rơi vào khoảng).
- Threads và Java c = 1 dùng để đối chứng.

| Cơ chế | λ | số cặp | khoảng trống mean / p50 / p95 (ms) | số lần đọc trong khoảng trống | tải: burn → burn + khoảng trống |
|---|---|---|---|---|---|
| eventloop | 10 | 843 | 0,258 / 0,264 / 0,417 | 0,01 | 0,203 → 0,206 |
| eventloop | 25 | 5 983 | 0,285 / 0,123 / 0,465 (max 559) | 0,02 | 0,509 → 0,516 |
| eventloop | 40 | 13 492 | 0,155 / 0,098 / 0,519 | 0,00 | 0,796 → 0,802 |
| eventloop | 45 | 15 532 | 0,197 / 0,145 / 0,246 | 0,00 | 0,902 → 0,911 |
| threads | 10 / 25 / 40 / 45 | 961 – 14 607 | mean 0,66 → 0,11; p50 0,015–0,023; max khoảng 10 | 0,00–0,01 | 0,883 → 0,888 ở λ = 45 |
| Java | 10 / 25 / 40 / 45 | 911 – 15 248 | mean 0,41 → 0,18; p50 0,07–0,21 | **0,13 / 0,34 / 0,61 / 0,68** | 0,906 → 0,913 ở λ = 45 |

**H1 không được ủng hộ.**
- Khoảng trống giữa hai lần `burn` của eventloop chỉ 0,16–0,29 ms, cùng cỡ với Java và threads.
- Tính cả khoảng trống thì tải ở λ = 45 chỉ tăng từ 0,902 lên 0,911, xa mức khoảng 0,98 cần có để `w` thật lớn như đo được.
- Vậy loop thread không tốn đáng kể CPU ngoài `burn`.

**H2 được ủng hộ, gián tiếp.**
- Khi đang có `burn` chờ, eventloop **gần như không đọc request mới xen giữa hai lần `burn`**: 0,00–0,02 lần đọc mỗi khoảng trống.
- Java thì có đọc xen giữa (0,13–0,68 lần, tăng theo tải), đúng kiểu FIFO mà mô hình giả định.
- Như vậy, ở eventloop, request mới chỉ được đọc sau khi hàng `burn` đã sẵn sàng chạy hết. Bước đọc bị xếp sau **mọi** `burn` đang chờ, chứ không theo thứ tự đến. Việc này khớp với cách asyncio làm: accept, tạo task rồi `readline` cần nhiều vòng lặp, và mỗi vòng chạy hết mọi callback đã sẵn sàng, gồm các `burn` có timer đã đến hạn.
- Hệ quả: request bị đọc muộn hơn mô hình FIFO dự đoán (565 so với 184 ms), và được đọc dồn thành từng đợt. 100 ms sau, các đợt đó đến CPU cùng lúc, làm `w` tăng.
- Đây là bằng chứng gián tiếp: phép đo cho thấy thứ tự phục vụ, không đo trực tiếp hàng đợi bên trong asyncio. **Mô hình không sửa**, vì thí nghiệm đã chốt.

**Hai quan sát phụ.**
- **Ô eventloop λ = 25:** có một khoảng trống 559 ms, tức loop đứng gần 0,6 s. Chi tiết này phù hợp với việc rep 1 của ô này lệch hẳn (mục 4.3), nhưng chưa kiểm khoảng trống đó thuộc rep nào.
- **Threads:** p50 của khoảng trống chỉ khoảng 0,02 ms, nhưng p95 ở tải thấp là 4–5 ms, max khoảng 10 ms.
  - Ở threads, request "sẵn sàng theo lịch" (`t_io_end`) chỉ thật sự vào pool khi thread của connection thức dậy sau `time.sleep`.
  - Vậy khoảng trống lớn là độ trễ thức dậy. Điều này phù hợp với chi phí cố định khoảng 7 ms của `w` ở tải thấp (mục 3.2), nhưng chưa đo trực tiếp.

**3. Java c = 1 khớp tới ρ = 0,8, nhưng ở ρ = 0,9 sim lại cao hơn thật.**
- Lý do là đầu vào `s`: trace ở λ = 10 có `s_mean` = 20,9 ms, còn `s` thật ở λ = 45 là 20,1 ms.
- Vì vậy tải của sim là 0,95, so với 0,91 của hệ thật (cột `utilization`). Gần bão hòa, `w` rất nhạy với chênh lệch này.
- Threads c = 1 λ = 45 cũng bị như vậy (sim 0,92, thật 0,89). Đây là giới hạn của quy tắc lấy trace từ λ nhỏ nhất, không phải của bước đọc.

**4. Java c = 2 và c = 4 ở tải nặng vẫn FAIL.**
- `r_client` của sim tăng (ví dụ c = 4 λ = 180 từ 149 lên 235 ms), nhưng thật là 780 ms.
- Ở các ô này, kết quả thật chia hai nhóm giữa các rep (mục 4.3). Một mô hình FIFO có c đơn vị không tạo ra được sự chia nhóm đó.

**5. Ở tải thấp, `r_client` của sim chỉ thấp hơn thật 2–5 %.** Phần chênh này là chi phí cố định 4–7 ms đã nêu ở mục 3.2.

### 8.4 Kiểm 3 ô có knee 19–22 s: cửa sổ [22, 70) so với [10, 70)

Phân tích lại cùng dữ liệu, chỉ đổi cửa sổ: `warmup_s` = 22, `duration_s` = 48, dùng config tạm ở `/tmp/spe_w22` (đã xoá sau khi ghi kết quả; cách làm lại ở `docs/USER_MANUAL.md` mục 2.2).

| Kiểm | Kết quả |
|---|---|
| Bảng (b): số dòng đổi PASS/FAIL | 1/112: Java c = 2 λ = 50 `r_server_mean` từ PASS sang FAIL (dòng này đang sát ngưỡng 10 %) |
| Bảng (c): số dòng đổi `significant` | 0 |
| real `r_server_mean` của 3 ô | eventloop λ = 25: 169,9 → 174,5 (+2,7 %); eventloop λ = 45: 716,5 → 755,1 (+5,4 %); Java c = 4 λ = 180: 466,4 → 481,5 (+3,2 %) |
| real `r_client_mean` của 3 ô | +4,6 %, +5,9 %, +3,9 % |
| sim `r_server_mean` của 3 ô | 135,6 → 135,5; 309,4 → 318,6 (+3,0 %); 178,0 → 176,1 |

**Kết luận:** với `warmup_s = 10`, trung bình thật của 3 ô này thấp hơn khoảng 3–6 % so với khi bỏ tới 22 s đầu. Nhưng kết luận của bảng (b) và (c) gần như không đổi. Giữ `warmup_s = 10` và ghi con số 3–6 % này vào phần giới hạn.

### 8.5 Biểu đồ

- `r_vs_rho.png` và `r_client_vs_rho.png` đã vẽ lại: nét mảnh, x lệch theo cơ chế, một legend chung, thanh lỗi không còn chồng lên nhau.
- Ở c = 1, đường sim nét đứt của eventloop (xanh dương) và Java (xanh lá) đã tách khỏi threads (cam).
- Ở c = 2 và c = 4, khoảng cách giữa Java thật và Java sim vẫn lớn.

### 8.6 Kết luận cập nhật

1. Bước đọc chờ CPU có thật (`recv@busy` = 0 %) và đã được đưa vào mô hình. Nó giảm khoảng cách sim–thật nhưng không đóng được khoảng cách đó.
2. Threads (cơ chế 2) vẫn validate tốt, giờ cả với `r_client`. Lệch −5 % ở tải thấp là chi phí cố định.
3. Java (cơ chế 3) validate được ở c = 1 với ρ ≤ 0,8, và ở c = 2, c = 4 với tải thấp tới vừa. Tải nặng ở c ≥ 2 thì không, vì kết quả thật dao động mạnh giữa các rep.
4. Event loop (cơ chế 1) chỉ validate được ở ρ = 0,2. Đo khoảng trống giữa hai lần `burn` (mục 8.3) cho thấy loop không tốn thêm CPU đáng kể (H1 bị bác). Thay vào đó, asyncio đọc request mới sau mọi `burn` đang chờ, không theo FIFO (H2 được ủng hộ, gián tiếp). Mô hình FIFO hiện tại không có thứ tự ưu tiên này.
5. Kết luận so sánh cơ chế (mục 5) không đổi.

---

## 9. Phân bổ biến thiên và ANOVA (bước 9 trong 10 bước)

Chạy ngày 29/11/2026 bằng `make analysis ARGS="--factors"`. Toàn bộ bảng, kể cả bảng effect đầy đủ, nằm ở
`data/report/factors.md`. Code: `docs/flow.md` mục R8.

### 9.1 Phương pháp

- **Dữ liệu:** số đo thật đã có ở `data/real`, không đo thêm.
- **Quan sát:** y = log10 của `r_server_mean` mỗi rep. Dùng mô hình nhân (Jain §21.7), vì 2 lý do:
  - response time tăng rất nhanh khi gần bão hòa, và các factor tác động theo tỉ lệ chứ không cộng;
  - sai số tăng theo trung bình.

  Một effect e trên log tương ứng với hệ số nhân 10^e trên r.
- **Hai thiết kế full factorial, mỗi ô 5 rep:**
  - (1) c = 1: cơ chế (3 mức) × ρ (4 mức), Jain Ch. 22;
  - (2) threads, Java: cơ chế (2) × c (1, 2, 4) × ρ (4 mức), Jain Ch. 23.
- **Kết quả in ra:**
  - effect của từng mức và từng tổ hợp, với CI 95 % (t[0,975; df_e]);
  - % biến thiên SS/SST cho từng factor, từng tương tác và sai số;
  - bảng ANOVA: SS, df, MS, F, so với F[0,95; df, df_e].

### 9.2 Cách đọc

- **% biến thiên:** phần của tổng biến thiên (SST) mà mỗi factor hoặc tương tác giải thích. Phần của sai số là biến
  thiên giữa các rep của cùng một ô, tức phần các factor không giải thích được.
- **ANOVA:** F > F[0,95] thì factor hoặc tương tác có ý nghĩa thống kê. Có ý nghĩa thống kê chưa chắc đã quan trọng: một
  term có thể có ý nghĩa nhưng chỉ chiếm 1 % biến thiên. Vì vậy đọc F cùng với % biến thiên.
- **Effect:** CI không chứa 0 thì effect khác 0 có ý nghĩa thống kê.
- **`factors_c1.png`, `factors_c124.png`:** trục y là trung bình log r ± CI, mỗi đường là một cơ chế.
  - **Hai đường song song** nghĩa là tương tác nhỏ: đổi ρ thì r của các cơ chế thay đổi cùng một tỉ lệ.
  - **Hai đường tách xa dần khi ρ tăng** nghĩa là có tương tác cơ chế × ρ: khác biệt giữa các cơ chế chỉ lộ ra ở tải cao.
  - Ở `factors_c124.png`, so độ tách giữa threads và Java qua các ô c = 1, 2, 4. Độ tách thay đổi theo c nghĩa là có
    tương tác với c.
  - Dòng chữ dưới mỗi hình là % biến thiên lấy từ bảng ANOVA.
- **`residuals.png`** kiểm các giả định của ANOVA (Jain §20.6, "Visual Diagnostic Tests"):
  - **Phần dư theo giá trị dự đoán** không được có xu hướng, và độ trải không được tăng theo giá trị dự đoán. Nếu độ
    trải vẫn tăng dù đã lấy log, phải ghi vào phần giới hạn.
  - **Q-Q plot:** điểm nằm gần đường thẳng thì sai số gần phân phối chuẩn.
  - Phần dư lớn bất thường thường rơi vào các ô có các rep dao động mạnh, đã nêu ở mục 4.3: Java c = 2, 4 ở tải cao, và
    rep 1 của eventloop λ = 25.

### 9.3 Thiết kế (1): c = 1, cơ chế × ρ

N = 60 (12 ô × 5 rep). Trung bình nhân của r là 10^2,2937 = 196,7 ms; s_e = 0,0412; df_e = 48.

| Term | SS | df | MS | F | F[0,95] | % biến thiên |
|---|---|---|---|---|---|---|
| cơ chế | 0,5724 | 2 | 0,28618 | 168,32 | 3,19 | 19,7 % |
| ρ | 1,7601 | 3 | 0,58668 | 345,07 | 2,80 | 60,5 % |
| cơ chế × ρ | 0,4976 | 6 | 0,08293 | 48,78 | 2,29 | 17,1 % |
| sai số | 0,0816 | 48 | 0,00170 | | | 2,8 % |
| tổng | 2,9116 | 59 | | | | 100 % |

Main effect (hệ số nhân trên r, CI 95 % không chứa 0 ở cả 7 effect):
- **Cơ chế:** eventloop ×1,356, Java ×0,929, threads ×0,794 so với trung bình.
- **ρ:** 0,2 ×0,649; 0,5 ×0,752; 0,8 ×1,148; 0,9 ×1,784.

![factors_c1](../data/report/factors_c1.png)

**Đọc kết quả:**
- **Cả 3 term đều có ý nghĩa thống kê**, F lớn hơn F[0,95] từ 20 đến 120 lần. Sai số chỉ chiếm 2,8 %, nghĩa là 5 rep
  của cùng một ô rất gần nhau so với khác biệt giữa các ô.
- **ρ giải thích nhiều nhất (60,5 %)**, rồi đến cơ chế (19,7 %).
- **Tương tác cơ chế × ρ lớn (17,1 %)**, gần bằng main effect của cơ chế. Trên hình, ba đường trùng nhau ở ρ = 0,2 rồi
  tách xa dần. Nghĩa là khác biệt giữa các cơ chế chỉ xuất hiện khi tải cao, nên không thể nói "eventloop chậm hơn X %"
  mà không kèm mức tải.
  - ρ = 0,2: eventloop / threads = 10^((0,1324 − 0,1417) − (−0,1003 + 0,1083)) = 0,96, tức eventloop nhanh hơn khoảng
    4 %. Khớp với bảng (c): −5,06 ± 0,68 ms, có ý nghĩa thống kê.
  - ρ = 0,9: eventloop / threads = 10^((0,1324 + 0,1735) − (−0,1003 − 0,1412)) = 3,53; Java / threads = 1,50.
- **Kiểm chéo với số đo:** trung bình cộng thật ở ρ = 0,9 là 716 / 203 = 3,53 và 303 / 203 = 1,49, khớp với hai tỉ lệ
  trên.
- Tương tác của Java nhỏ: 2/4 effect cơ chế × ρ của Java có CI chứa 0. Đường Java gần song song với đường threads hơn
  so với đường eventloop.

### 9.4 Thiết kế (2): threads, Java: cơ chế × c × ρ

N = 120 (24 ô × 5 rep). Trung bình nhân 10^2,2235 = 167,3 ms; s_e = 0,0740; df_e = 96.

| Term | SS | df | MS | F | F[0,95] | Có ý nghĩa | % biến thiên |
|---|---|---|---|---|---|---|---|
| cơ chế | 0,4940 | 1 | 0,49397 | 90,22 | 3,94 | có | 14,8 % |
| c | 0,0011 | 2 | 0,00055 | 0,10 | 3,09 | không | 0,0 % |
| ρ | 1,6439 | 3 | 0,54798 | 100,09 | 2,70 | có | 49,3 % |
| cơ chế × c | 0,0784 | 2 | 0,03918 | 7,16 | 3,09 | có | 2,4 % |
| cơ chế × ρ | 0,4843 | 3 | 0,16143 | 29,48 | 2,70 | có | 14,5 % |
| c × ρ | 0,0116 | 6 | 0,00194 | 0,35 | 2,19 | không | 0,3 % |
| cơ chế × c × ρ | 0,0953 | 6 | 0,01589 | 2,90 | 2,19 | có | 2,9 % |
| sai số | 0,5256 | 96 | 0,00548 | | | | 15,8 % |
| tổng | 3,3342 | 119 | | | | | 100 % |

![factors_c124](../data/report/factors_c124.png)

**Đọc kết quả:**
- **ρ (49,3 %), cơ chế (14,8 %) và cơ chế × ρ (14,5 %) chiếm phần lớn**, giống thiết kế (1).
  - Ở ρ = 0,2, threads và Java gần như bằng nhau: Java / threads = 10^(2 × (0,0642 − 0,0666)) = 0,99.
  - Ở ρ = 0,9, Java chậm gấp 10^(2 × (0,0642 + 0,0855)) = 1,99 lần, tính trung bình qua 3 mức c.
- **c gần như không có main effect (0,0 %, F = 0,10)**, nhưng **cơ chế × c có ý nghĩa thống kê (2,4 %)**. Lý do là hai
  cơ chế phản ứng ngược chiều với c, nên khi lấy trung bình thì triệt tiêu nhau. Ở cùng ρ, đi từ c = 1 lên c = 4:
  - threads: r × 10^((−0,0007 − 0,0324) − (0,0040 + 0,0300)) = ×0,86, tức nhanh hơn 14 %. Đúng hướng lý thuyết hàng
    đợi: cùng ρ thì M/M/c với c lớn hơn có thời gian chờ thấp hơn (gộp tài nguyên).
  - Java: r × 10^((−0,0007 + 0,0324) − (0,0040 − 0,0300)) = ×1,14, tức chậm hơn 14 %, **ngược** với lý thuyết. Trên
    hình, khoảng cách giữa hai đường ở ρ = 0,8–0,9 tăng dần từ ô c = 1 sang c = 4.
- **Cơ chế × c × ρ (2,9 %)** có ý nghĩa thống kê nhưng nhỏ. Chỉ 6/24 effect có CI không chứa 0, đều ở c = 4. Nghĩa là
  mức tách của Java so với threads khi ρ tăng mạnh nhất ở c = 4.
- **Sai số chiếm 15,8 %** (s_e = 0,074, gần gấp đôi thiết kế (1)). Phần lớn đến từ các ô Java c = 2, 4 ở ρ ≥ 0,8, nơi các
  rep chia hai nhóm (mục 4.3); xem phần dư ở mục 9.5.

### 9.5 Kiểm giả định của ANOVA (`residuals.png`)

![residuals](../data/report/residuals.png)

- **Thiết kế (1):**
  - phần dư ở ρ = 0,2 rất nhỏ (|e| < 0,01), và lớn dần theo giá trị dự đoán;
  - có một điểm lệch hẳn (+0,18) ở ô eventloop ρ = 0,5 (λ = 25), ô có rep 1 lệch (mục 4.3);
  - Q-Q plot có dạng chữ S: phần giữa phẳng, hai đuôi dài hơn phân phối chuẩn.
- **Thiết kế (2):** độ trải của phần dư tăng rõ theo giá trị dự đoán. Các phần dư lớn nhất (−0,37 và +0,25) đều thuộc
  Java ở tải cao. Q-Q plot cũng có hai đuôi dài.
- **Kết luận:** lấy log đã giảm nhưng **chưa làm đều** phương sai, và sai số có đuôi dày hơn chuẩn. Giả định của ANOVA
  chỉ đúng gần đúng. Hệ quả:
  - Kết luận về ρ, cơ chế và cơ chế × ρ vững, vì F lớn hơn ngưỡng từ 10 đến 120 lần.
  - Cơ chế × c (F = 7,16 so với 3,09) và cơ chế × c × ρ (2,90 so với 2,19) gần ngưỡng hơn, nên kết luận về hai term này
    kém chắc chắn hơn.
  - CI của effect dùng chung một s_e cho mọi ô. Vì vậy CI quá rộng cho các ô tải thấp, và quá hẹp cho các ô Java tải
    cao.
  - Phải ghi các điểm trên vào phần giới hạn của báo cáo.

### 9.6 Kết luận

1. **Tải ρ là factor quan trọng nhất** (49–61 % biến thiên của log r).
2. **Cơ chế quan trọng thứ hai** (15–20 %), nhưng chỉ ở tải cao: tương tác cơ chế × ρ lớn ngang main effect của cơ chế
   (15–17 %). Ở ρ = 0,2 ba cơ chế gần như bằng nhau. Ở ρ = 0,9 với c = 1, eventloop chậm gấp 3,5 lần và Java chậm gấp
   1,5 lần so với threads.
3. **Số đơn vị CPU c, ở cùng ρ, không có main effect**, nhưng tác động ngược chiều lên hai cơ chế: threads hưởng lợi
   từ việc gộp tài nguyên (−14 % từ c = 1 lên c = 4), còn Java thì chậm hơn (+14 %). Cùng với độ dao động lớn giữa các
   rep của Java ở c ≥ 2 (sai số 15,8 %), đây là bằng chứng thứ hai sau validation (mục 8.3, ý 4) cho thấy virtual
   thread của Java không hành xử như một hàng M/M/c FIFO khi có nhiều carrier.
4. Kết luận này khớp với bảng (c), và ANOVA cho thêm tỉ lệ đóng góp của từng factor mà bảng (c) không có.
