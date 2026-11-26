> **Lỗi thời (2026-11-26).** Báo cáo này phân tích thiết kế cũ (CPU rồi I/O, pool 64 connection) và kết quả đo cũ, nay nằm ở `temp/old-phase2/`. Số đo cũ còn bị lỗi ghim core (launcher của `.venv`). Viết lại sau khi đo theo [dev-spec.md](dev-spec.md).

# Đánh giá hiệu năng ba cơ chế bất đồng bộ: event loop, kernel threads, virtual threads

CO3007 (HK261), giai đoạn 2. Kiến trúc, sơ đồ lớp và hướng dẫn chạy nằm ở [README.md](README.md). Số liệu đầy đủ nằm ở `results/analysis/results.md`.

## Bước 1. Mục tiêu và ranh giới hệ thống

**Mục tiêu.** Hệ thống là một service bất đồng bộ dùng event loop. Mỗi request có một phần tính toán và một phần chờ I/O. Bài này so sánh ba cách hiện thực service đó:
- cơ chế 1: event loop một luồng (Python asyncio);
- cơ chế 2: nhiều kernel thread (Python 3.14 free-threaded, bỏ GIL; bản có GIL dùng làm đối chứng);
- cơ chế 3: nhiều virtual thread (Java Loom).

Bài trả lời ba câu hỏi:
1. Cơ chế nào cho thời gian phản hồi thấp hơn và chịu được tải cao hơn, với workload nào?
2. Đặc trưng nào của cơ chế gây ra khác biệt đó?
3. Mô hình hàng đợi (lý thuyết và mô phỏng) có dự đoán đúng hệ thống thật không?

Câu hỏi 3 được trả lời trước, vì theo đề, công cụ mô phỏng phải được kiểm chứng rồi mới dùng để so sánh.

**Ranh giới.**
- **Hệ thống (SUT):** tiến trình server, tính từ lúc nhận một dòng request trên socket đến lúc gửi xong dòng response.
- **Bên ngoài hệ thống:** load generator và tài nguyên downstream. Downstream được giả lập bằng thời gian chờ I/O, vì vậy không có biến thiên do mạng hay đĩa thật.
- **Tham chiếu:** simulator `bkitevsim` (đã sửa lỗi, `IS_FIXED=1`) và công thức giải tích.

## Bước 2. Dịch vụ và kết quả

Hệ thống có một dịch vụ là xử lý một request, tức một đoạn CPU rồi một đoạn chờ I/O. Các kết quả có thể xảy ra:

| Nhóm | Kết quả | Cách đo |
|---|---|---|
| Làm đúng | Trả `OK`, với thời gian phản hồi R | `t_done − t_sched`, tính từ thời điểm *lập lịch* để tránh coordinated omission |
| Làm sai | Trả `OK` nhưng quá chậm (R > SLO) | Phân vị p95/p99 của R so với SLO |
| Không làm | (a) Bị từ chối do vượt giới hạn K (`REJ`); (b) client hết thời gian chờ; (c) lỗi kết nối | `p_reject`, `p_timeout` |

## Bước 3. Metric

| Metric | Loại | Lấy từ kết quả | Ghi chú |
|---|---|---|---|
| R mean: thời gian phản hồi trung bình | LB | làm đúng | tốc độ |
| R p95 | LB | làm sai (chậm) | độ biến thiên mà người dùng thấy |
| X: throughput (request OK/s) | HB | làm đúng | tốc độ / sức chứa |
| p_reject + p_timeout | LB | không làm | độ tin cậy |
| U: số core server dùng (CPU time / thời gian) | NB | tài nguyên | dùng để giải thích; tính ra được từ CPU/request × X nên không dùng làm tiêu chí |

**Lý do chọn tập metric:**
- **Không dư thừa:** N (số request trong hệ thống) suy ra được từ X·R theo định luật Little, nên chỉ dùng trong validation, không dùng làm tiêu chí so sánh.
- **Đầy đủ:** mọi kết quả ở bước 2 đều có metric tương ứng.

**Yêu cầu SMART** (dùng để kết luận ở bước 10). Với tải ρ1 = 0.6 (60% năng lực của một core), cấu hình đạt yêu cầu khi:
- R p95 ≤ 150 ms (workload I/O) hoặc ≤ 50 ms (workload CPU);
- tỉ lệ không làm ≤ 1%.

*Đính chính:* bản đầu đặt 100 ms cho workload I/O. Mức này không thể đạt (vi phạm chữ A, *achievable*), vì riêng thời gian I/O đã theo phân phối mũ với trung bình 40 ms, nên p95 của nó là 40·ln 20 ≈ 120 ms ngay cả khi không tải. Mức mới đặt bằng khoảng 1.25 lần mức sàn đó. Mức 50 ms của workload CPU vẫn giữ nguyên, vì mức sàn của nó khoảng 35 ms.

**Năng lực (capacity):**
- Năng lực danh định của từng cơ chế lấy từ mô hình: 1/s_cpu với c = 1; P/s_cpu với c = P; T/(s_cpu + s_io) với pool T thread.
- Knee capacity đọc từ đường cong R theo tải.

## Bước 4. Tham số

**Tham số hệ thống:**
- cơ chế;
- số core P mà server được dùng (CPU affinity);
- số kernel thread T của thread pool;
- giới hạn nhận request K;
- runtime: CPython 3.14 / 3.14t, JDK 25 Temurin;
- giao thức: TCP loopback, một request đang xử lý trên mỗi kết nối;
- độ phân giải timer của hệ điều hành;
- tần số CPU (turbo);
- tiến trình nền.

**Tham số workload:**
- tốc độ đến λ, phân phối thời điểm đến (Poisson);
- nhu cầu CPU trung bình s_cpu và nhu cầu I/O trung bình s_io (phân phối mũ);
- thời lượng chạy, thời gian warm-up;
- seed.

## Bước 5. Factor và mức

Các factor là những thứ người ra quyết định điều khiển được: chọn cơ chế, cấp bao nhiêu core, và đặt mức tải tối đa cho phép. Workload là factor mô tả hoàn cảnh sử dụng.

| Factor | Mức (pha 1) | Mức (pha 2) |
|---|---|---|
| Cơ chế | asyncio, loom | asyncio, threads-ft, threads-gil, loom |
| Số core P | 1, 4 | 4 |
| Workload | io (s_cpu 2 ms, s_io 40 ms), cpu (8 ms, 4 ms) | io, cpu |
| Tải ρ1 = λ·s_cpu | 0.3, 0.7 | 0.2, 0.4, 0.6, 0.8 |

**Tham số cố định** (không phải factor):
- T = 16 kernel thread; K = 200;
- 30 s phát request, trong đó 5 s đầu là warm-up và bị loại khỏi số liệu;
- 3 lần lặp, dùng seed 1–3 chung cho mọi cơ chế (common random numbers);
- load generator ghim vào CPU 8–11; server ghim vào CPU 0, 2, 4, 6 (mỗi core vật lý một luồng);
- `timeBeginPeriod(1)` bật ở mọi tiến trình;
- máy: i7-10750H, Windows 11.

## Bước 6. Kỹ thuật đánh giá

Bài kết hợp ba kỹ thuật và kiểm chứng chéo giữa chúng:

1. **Đo thật** trên 4 server. Đây là nguồn kết luận chính.
2. **Mô phỏng sự kiện rời rạc** trên `bkitevsim`, trong đó mỗi cơ chế là mạng Gate(K) → Pool(T)[CPU(c)] → Sink (README, mục 1). Mô phỏng xử lý được những gì công thức không giải được: pool có T thread dùng chung c < T core, và giới hạn K đặt trên toàn mạng.
3. **Giải tích:**
   - cơ chế 1 và 3 (T = ∞) là mạng Jackson nối tiếp M/M/c → M/M/∞, nên W = W_{M/M/c} + s_io là chính xác;
   - pool T thread với c ≥ T là M/G/T, dùng xấp xỉ Allen–Cunneen;
   - các trường hợp còn lại không có công thức đóng.

**"Chưa validate thì mọi kết quả đều đáng ngờ".** Vì vậy thứ tự làm là:
- (a) sửa và kiểm thử framework;
- (b) verify mô phỏng so với lý thuyết hàng đợi;
- (c) validate mô phỏng so với số đo thật;
- (d) sau đó mới so sánh các cơ chế.

**Hai hiệu ứng thật đã phát hiện trước khi đo, và cách xử lý:**
1. **Độ phân giải timer của Windows.** Mặc định, `asyncio.sleep(0.001)` mất 15.6 ms và `Thread.sleep(20)` trên virtual thread mất 31 ms; `time.sleep` thì chính xác. Nếu không xử lý, cơ chế 1 và 3 sẽ bị thiệt một cách sai lệch. Cách xử lý: mọi tiến trình gọi `timeBeginPeriod(1)` (Java gọi qua FFM của JDK 25), sau đó sai số còn khoảng +0.8 ms. Sai số này được đo và đưa vào mô hình.
2. **Overhead runtime.** CPU thực tế tiêu tốn cho mỗi request lớn hơn đoạn burst được yêu cầu, do parsing, scheduler và interpreter. Overhead này được đo bằng CPU time của tiến trình chia cho số request, rồi đưa vào mô hình (mô hình dựa trên số đo).

**Mô hình được sửa một lần sau validation (v1 → v2).** Mô hình v1 cho request trả lời ngay khi hết I/O. Kết quả validation (bước 9.4) cho thấy v1 dự đoán quá lạc quan cho asyncio và threads-gil. Số đo trong server asyncio chỉ ra lý do: thời gian `await asyncio.sleep` đo được dài hơn thời gian yêu cầu tới +69 ms (workload CPU, ρ1 = 0.8). Coroutine đã ngủ xong nhưng phải chờ luồng loop rảnh mới chạy tiếp được (head-of-line blocking).

Mô hình v2 thêm một lượt quay lại trạm CPU sau I/O (resume và gửi trả lời), xếp FIFO sau các burst khác. Lượt này được phục vụ bằng một nửa overhead đo được ([sim/model.py](../../sim/model.py) `Pool(resume=…)`, test `test_resume_visit_waits_behind_bursts`). Với cơ chế nhiều core, lượt này gần như không tốn gì; với cơ chế chỉ có một "token" thực thi (loop hoặc GIL), nó là thành phần chính của độ trễ.

## Bước 7. Workload

Workload tổng hợp, open-loop:
- Thời điểm đến theo Poisson (λ).
- Nhu cầu CPU và I/O của mỗi request lấy mẫu theo phân phối mũ, từ seed.
- Load generator lập lịch sẵn toàn bộ request, rồi gửi đúng thời điểm, không phụ thuộc vào việc response đã về hay chưa. Đây là giả định "M" của mô hình.
- Mọi cơ chế nhận **cùng một chuỗi request** (common random numbers). Nhờ vậy khác biệt giữa các cơ chế không bị lẫn với khác biệt mẫu.
- Hai workload đại diện cho hai kiểu service:
  - **I/O-heavy** (2 ms CPU, 40 ms I/O): API gọi database hoặc service khác;
  - **CPU-heavy** (8 ms CPU, 4 ms I/O): xử lý, mã hoá, render.
- **Kiểm tra load generator:** độ trễ khi gửi so với lịch được ghi lại cho từng lần đo (`send_late_p99_ms`).

## Bước 8. Thiết kế thí nghiệm

- **Pha 1: sàng lọc, 2⁴·r với r = 3 (48 lần đo).** Bốn factor A = cơ chế, B = P, C = workload, D = tải, mỗi factor 2 mức. Thiết kế đầy đủ nên không có confounding. Mục đích: xếp hạng ảnh hưởng của các factor và phát hiện tương tác (ví dụ AB: thêm core chỉ có ích cho Loom).
- **Pha 2: full factorial 4 × 2 × 4 × r = 3 (96 lần đo).** Cơ chế × workload × tải, với P = 4. Dùng cho phân tích chính và để validate mô phỏng.
- **Thứ tự chạy được xáo ngẫu nhiên** (seed 2026), để biến đổi chậm của máy (nhiệt độ, tiến trình nền) không trùng với một factor nào.
- **Không làm one-factor-at-a-time**, vì cách đó bỏ sót tương tác.

## Bước 9. Phân tích dữ liệu

Toàn bộ bảng nằm ở `results/analysis/results.md`. Mọi số liệu sinh lại được bằng `make simulate analyze`. Một số quy ước chung:
- CI 95% được tính từ r = 3 lần lặp độc lập, theo phân phối t.
- 5 s warm-up đầu mỗi lần đo bị loại (initial data deletion).
- Mọi lần đo đều đạt: 144/144, không lần nào lỗi. Độ trễ gửi của load generator có p99 ≤ 1.2 ms ở mọi lần đo, nên workload thực sự là open-loop đúng lịch.

### 9.1. Verify simulator so với lý thuyết hàng đợi

Phép thử: 6 queue × 4 mức ρ × 10 lần lặp, so W, L, P_block và U với công thức (Jain ch. 31; pe4).
- **92/92** giá trị lý thuyết nằm trong CI 95% của mô phỏng.
- Sai số định luật Little (L so với λW) ≤ 5·10⁻³.
- 16 test verification (`tests/test_sim.py`) đều qua: bảo toàn job, trace tất định, độc lập seed, suy biến, mạng Jackson nối tiếp.

Kết luận: simulator (đã sửa lỗi, `IS_FIXED=1`) hiện thực đúng mô hình.

![Simulator so với lý thuyết cho 6 queue](../../results/figures/validation_queues.png)

### 9.2. Pha 1: sàng lọc factor, 2⁴·3

Đầu tiên, mô hình cộng tính được fit trên y = R (ms). Kết quả không dùng được: sai số chiếm **54.5%** biến thiên, và độ lệch chuẩn tăng theo trị trung bình. Đây đúng là trường hợp Jain khuyên biến đổi log, vì các hiệu ứng ở đây có tính nhân. Với y = log10 R, sai số giảm còn **18.5%**. Phân bổ biến thiên (CI 90%, df = 32):

| Hiệu ứng | q (log10) | % biến thiên | Diễn giải (10^(2q) = tỉ số R giữa hai mức) |
|---|---|---|---|
| D (tải 0.3 → 0.7) | +0.278 | 32.9% | tải cao làm R tăng ×3.6 |
| B (P = 1 → 4) | −0.162 | 11.2% | thêm core làm R giảm ×0.47 (trung bình qua hai cơ chế) |
| A (asyncio → loom) | −0.141 | 8.5% | loom có R ×0.52 so với asyncio |
| BD | −0.105 | 4.7% | thêm core có ích nhiều hơn khi tải cao |
| AD | −0.101 | 4.4% | loom chịu tải cao tốt hơn |
| CD, C | ±0.09 | 3.6%, 3.5% | workload CPU nhạy với tải hơn |
| AB | −0.089 | 3.3% | **thêm core gần như chỉ có ích cho loom** |
| sai số | | 18.5% | s_e = 0.256 |

Tách tương tác AB ra cho từng cơ chế:
- **loom:** tăng P từ 1 lên 4 làm R giảm 10^(2(−0.162−0.089)) ≈ ×0.31;
- **asyncio:** chỉ giảm ×0.71. Phần cải thiện này không đến từ việc chạy song song, mà đến từ việc tiến trình không phải chia một core với các luồng phụ của chính nó.

Các tương tác bậc ba và bậc bốn còn lại đều nhỏ (≤ 2.3%) hoặc không có ý nghĩa thống kê.

**Vì sao sai số vẫn còn 18.5%?** Chi phí CPU thật của mỗi request dao động giữa các lần đo, từ 6.2 đến 11.8 ms cho cùng một burst yêu cầu 8 ms. Nguyên nhân là laptop thay đổi xung (turbo, nhiệt độ). Với cơ chế một core gần bão hoà, dao động đó bị khuếch đại rất mạnh. Ví dụ cấu hình asyncio, P = 4, CPU, ρ1 = 0.7:
- seed 1 đo được 6.2 ms/request, R = 29 ms;
- seed 2 đo được 10.6 ms/request, tức ρ thực ≈ 0.93, R = 474 ms.

Đây là một kết quả có thật về độ bền của cơ chế (xem bước 10), không phải lỗi đo.

**Kết luận pha 1:** tải là factor lớn nhất; cơ chế và số core đứng sau. Quan trọng nhất là hai factor này tương tác: lợi ích của core chỉ đến khi cơ chế có thể chạy song song. Vì vậy pha 2 giữ P = 4, cố định ở mức có lợi, và mở rộng sang cả 4 cơ chế với 4 mức tải.

### 9.3. Pha 2: 4 cơ chế × 2 workload × 4 mức tải × 3 lần lặp

![R mean theo tải: hệ thống thật và mô phỏng](../../results/figures/phase2_mean.png)

**ANOVA hai factor có lặp** (Jain ch. 22), trên y = log10 R mean, tính riêng cho từng workload:

| Nguồn | I/O-heavy: % biến thiên | F, p | CPU-heavy: % biến thiên | F, p |
|---|---|---|---|---|
| Cơ chế | 12.8% | 68.0, p < 10⁻¹³ | **43.6%** | 65.3, p < 10⁻¹³ |
| Tải ρ1 | **55.0%** | 291, p < 10⁻²² | 26.1% | 39.1, p < 10⁻¹⁰ |
| Tương tác | 30.2% | 53.3, p < 10⁻¹⁶ | 23.1% | 11.5, p < 10⁻⁷ |
| Sai số | 2.0% | | 7.1% | |

Hiệu ứng của từng cơ chế (log10, so với trung bình chung):

| Cơ chế | I/O-heavy | CPU-heavy |
|---|---|---|
| asyncio | −0.036 | +0.267 |
| threads-ft | +0.080 | −0.204 |
| threads-gil | +0.146 | +0.195 |
| loom | −0.190 | −0.258 |

Tương tác cơ chế × tải lớn (23–30%), nghĩa là không thể xếp hạng cơ chế mà không nói rõ ở mức tải nào. Bảng R mean (ms):

| | I/O ρ1 = 0.2 | 0.4 | 0.6 | 0.8 | CPU ρ1 = 0.2 | 0.4 | 0.6 | 0.8 |
|---|---|---|---|---|---|---|---|---|
| asyncio | 44.1 | 47.0 | 62.2 | 120.4 | 18.2 | 24.2 | 60.6 | 131.2 |
| threads-ft | 42.5 | 43.1 | 48.2 | **473.7** (5.6% từ chối) | 14.6 | 13.9 | 13.8 | 14.9 |
| threads-gil | 43.9 | 45.6 | 68.8 | **561.1** (13.1% từ chối) | 15.8 | 21.3 | 36.6 | 173.0 |
| loom | 42.8 | 43.2 | 43.4 | 43.4 | 11.7 | 12.2 | 13.6 | 13.2 |

![Throughput theo tải offered](../../results/figures/phase2_throughput.png)

**Năng lực danh định, dự đoán từ mô hình và kiểm tra bằng số đo** (s_cpu là CPU/request đo được ở ρ1 = 0.2; s_io = 40.3 ms):

| Cơ chế | Tài nguyên giới hạn | I/O-heavy | CPU-heavy |
|---|---|---|---|
| asyncio | 1 luồng loop: 1/s_cpu | 450/s | 119/s |
| threads-ft | pool 16 thread: T/(s_cpu+s_io); P core: P/s_cpu | **376/s** (pool) | 389/s (core) |
| threads-gil | pool 16 thread; GIL: 1/s_cpu | 376/s (pool) | 120/s (GIL) |
| loom | P carrier: P/s_cpu | 1786/s | 574/s |

Ở λ = 400/s, threads-ft hoàn thành **X = 378/s**, khớp với năng lực pool dự đoán (376/s). Pool 16 thread đã bão hoà: request xếp hàng tới giới hạn K = 200, rồi bị từ chối. Đây là xác nhận trực tiếp cho công thức T/(s_cpu+s_io). threads-gil chỉ đạt 348/s: GIL kéo dài thời gian mỗi thread bị giữ, nên năng lực thực tế còn thấp hơn.

**Kiểm tra yêu cầu SMART** (p95 ≤ 150 / 50 ms, tỉ lệ không làm ≤ 1%):

| | I/O ρ1 = 0.2 | 0.4 | 0.6 | 0.8 | CPU ρ1 = 0.2 | 0.4 | 0.6 | 0.8 |
|---|---|---|---|---|---|---|---|---|
| asyncio | ✓ | ✓ | ✗ 171 ms | ✗ | ✓ | ✗ 73 ms | ✗ | ✗ |
| threads-ft | ✓ | ✓ | ✓ 131 ms | ✗ 5.6% từ chối | ✓ | ✓ | ✓ | ✓ |
| threads-gil | ✓ | ✓ | ✗ 170 ms | ✗ 13% từ chối | ✓ | ✗ | ✗ | ✗ |
| loom | ✓ | ✓ | ✓ 124 ms | ✓ | ✓ | ✓ | ✓ | ✓ |

Tại mức yêu cầu ρ1 = 0.6, chỉ **loom và threads-ft** đạt ở cả hai workload. Tải lớn nhất mà mỗi cơ chế vẫn đạt yêu cầu (một cách đọc *usable capacity*):

| Cơ chế | I/O-heavy | CPU-heavy |
|---|---|---|
| asyncio | 0.4 | 0.2 |
| threads-gil | 0.4 | 0.2 |
| threads-ft | 0.6 | ≥ 0.8 |
| loom | ≥ 0.8 cho cả hai workload | |

### 9.4. Validate mô hình so với hệ thống thật

Mô phỏng chạy *trace-driven*: cùng thời điểm đến và cùng nhu cầu của từng request như lần đo thật. Mô hình chỉ được hiệu chuẩn ở ρ1 = 0.2, nên các mức tải cao hơn là dự đoán thật sự. Tiêu chí chấp nhận: sai số R mean ≤ ±10%.

| Cơ chế | v1: sai số TB / lớn nhất | v2: sai số TB / lớn nhất | v2, hiệu chuẩn theo từng lần đo |
|---|---|---|---|
| threads-ft | 2.1% / 5.3% | 2.1% / 5.3% | 1.2% / 3.0% |
| loom | 6.3% / 17.1% | 6.3% / 17.1% | 2.9% / 4.9% |
| threads-gil | 17.5% / 71.1% | 11.1% / 54.5% | 3.6% / 8.2% |
| asyncio | 29.9% / 59.1% | 16.9% / 36.1% | 19.0% / 40.9% |

Nhận xét:
- **v2 đạt ±10% ở 24/32 ô.** Các ô còn lại đều nằm ở vùng mà tài nguyên một token đã gần bão hoà.
- **Hiệu chuẩn theo từng lần đo** (dùng CPU/request đo được của chính lần đó) kéo sai số của loom, threads-ft và threads-gil về dưới 10% ở mọi ô. Như vậy phần sai số còn lại của ba cơ chế này đến từ việc chi phí CPU trôi theo tải (turbo, nhiệt độ), không phải do cấu trúc hàng đợi sai.
- **asyncio ở ρ1 ≥ 0.6 vẫn còn lạc quan khoảng 30%.** Mỗi request trong asyncio đi qua loop nhiều lần (nhận kết nối, đọc, chạy coroutine, resume, ghi, drain), nhưng v2 mới mô hình thêm một lượt. Thêm lượt nữa mà không có số đo riêng cho từng lượt thì chỉ là chỉnh tham số cho khớp đường cong, nên nhóm không làm.
- **Phạm vi đã validate:** asyncio đến ρ1 = 0.4, threads-gil đến 0.6, threads-ft và loom trên toàn miền. Ngoài phạm vi đó, kết luận chỉ dựa trên số đo thật.
- **Giải tích:** với asyncio và loom (mạng Jackson M/M/c → M/M/∞), công thức cho W khớp mô phỏng v1 với sai số vài phần trăm, ví dụ 58.1 so với 53.7 ms, chênh lệch do sai số mẫu của trace. Vì vậy chỗ lệch giữa mô hình và hệ thống thật nằm ở *giả định mô hình*, không nằm ở simulator.

## Bước 10. Trình bày và kết luận

**Trả lời câu hỏi 1 và 2: điểm mạnh, điểm yếu của từng cơ chế.**

| Cơ chế | Điểm mạnh (đã đo) | Điểm yếu (đã đo) | Đặc trưng gây ra |
|---|---|---|---|
| **1. asyncio** | Lúc chờ I/O không giữ thread nào (T = ∞), nên không bao giờ nghẽn pool. Workload I/O ở ρ1 ≤ 0.4 có R ≈ mức sàn (44 ms), không từ chối request nào kể cả ở ρ1 = 0.8. | Chỉ có **một token thực thi**. Burst CPU chặn loop, và request đã xong I/O cũng phải chờ (đo được tới +69 ms). Đạt yêu cầu chỉ đến ρ1 = 0.4 (I/O) và 0.2 (CPU). Thêm core không giúp gì. Rất nhạy với dao động tốc độ CPU khi gần bão hoà. | M/G/1 cho phần CPU, cộng lượt resume (head-of-line blocking) |
| **2. kernel threads, 3.14t (không GIL)** | Song song thật (c = P). Workload CPU giữ phẳng ở 14 ms đến ρ1 = 0.8. | **Thread bị giữ suốt lúc chờ I/O**, nên năng lực bị chặn ở T/(s_cpu+s_io) = 376/s. Ở 400/s, R = 474 ms và 5.6% request bị từ chối. Bản free-threaded tốn CPU/request nhiều hơn khoảng 23% (10.3 so với 8.4 ms). | M/G/T: pool là cổ chai |
| 2'. kernel threads có GIL | (đối chứng) | Mang cả hai điểm yếu: thread bị giữ lúc I/O *và* chỉ một token. Tệ nhất ở tải cao: 13% bị từ chối (I/O), R = 173 ms (CPU). | pool T, c = 1 |
| **3. Java virtual threads** | Kết hợp được điểm mạnh của cả hai: virtual thread nhả carrier khi chờ (T = ∞) *và* P carrier chạy song song (c = P). R phẳng ở mọi mức tải, đạt yêu cầu ở mọi ô. CPU/request thấp nhất nhờ JIT. | Không đo bộ nhớ, thời gian khởi động hay JIT warm-up. Dùng JDK thuần, không phải Spring. | M/M/P → M/M/∞ (Jackson), khớp lý thuyết trong 2–5% |

**Khuyến nghị cho người ra quyết định:**
1. **Service thiên về I/O, tải vừa:** asyncio là đủ và đơn giản. Cần giữ ρ1 ≤ 0.4 (khoảng 180 req/s mỗi tiến trình với 2 ms CPU/request), và *không bao giờ* chạy code CPU nặng hoặc gọi hàm blocking trên loop. Muốn tải cao hơn thì chạy nhiều tiến trình.
2. **Dùng thread pool:** chọn kích thước theo định luật Little, T ≥ λ·(s_cpu + s_io) cộng thêm dự phòng. Ví dụ 400 req/s × 42.5 ms = 17 thread, nên dùng khoảng 22 thread. Ở thí nghiệm này, T = 16 là nguyên nhân duy nhất khiến cơ chế 2 thua ở workload I/O.
3. **Khi cần cả I/O đồng thời lớn lẫn CPU song song:** virtual threads là lựa chọn bền nhất trong ba cơ chế.
4. **Đặt mục tiêu độ dùng theo token thực thi, không theo máy:** với cơ chế một token, độ dùng của *token đó* nên ≤ 0.5. Lý do: khi chi phí CPU dao động ±30% (đã đo trên laptop này), ρ thực có thể chạm 0.9 rất nhanh.

**Trả lời câu hỏi 3.** Mô hình hàng đợi dự đoán đúng hành vi định tính của cả ba cơ chế: điểm nghẽn ở đâu, có nghẽn hay không, và năng lực của pool (376 dự đoán so với 378 đo được). Về định lượng, mô hình đạt ±10% ở 24/32 cấu hình khi chỉ hiệu chuẩn ở tải thấp. Lần lặp validation đầu tiên (v1 → v2) phát hiện được một hiện tượng thật của event loop (head-of-line blocking khi resume), mà nếu chỉ đo thì khó thấy.

**Hạn chế:**
- Chỉ đo trên một laptop (i7-10750H). Xung CPU không bị khoá, đây là nguồn sai số lớn nhất (bước 9.2). Windows cần `timeBeginPeriod(1)`.
- Mỗi cấu hình chỉ lặp r = 3 lần, nên CI của asyncio và threads-gil ở tải cao rất rộng.
- Cơ chế 2 dùng Python 3.14t thay vì Bun; cơ chế 3 dùng JDK 25 thuần thay vì Spring.
- I/O được giả lập bằng sleep, không phải database hay mạng thật. Load generator và server chạy chung máy, nhưng ở các core riêng.
- Chỉ đo một kích thước pool (T = 16) và một giới hạn K. Phân tích độ nhạy theo T là bước tiếp theo hợp lý.
