# Đặc tả cho team Dev: hệ thống thực và mô hình mô phỏng

Bản đã chốt ngày 2026-11-26. Tài liệu này dựa trên bản mô tả của team Dev và bổ sung các quyết định A1–A9 đã thống nhất.

Có hai thứ khác nhau, đừng lẫn:
- **Hệ thống thực:** 3 server chạy thật trên máy, được đo bằng load generator.
- **Mô phỏng:** mô hình chạy trên DES `bkitevsim` của thầy (`IS_FIXED=1`), dựng lại hệ thống thực.

Simulation phải được verify (so với công thức) và validate (so với số đo thật) **trước**, rồi mới dùng để so sánh các cơ chế.

## 1. Hệ thống thực: một request làm gì

Ba server xử lý mỗi request **giống hệt nhau**:

1. Client mở **một TCP connection cho mỗi request** và gửi một dòng `req_id cpu_ms`.
2. Server đọc request (ghi `t_recv`).
3. **Chờ I/O cố định `d_io = 100 ms`.** Đây là thao tác chờ downstream (database, service khác) được giả lập.
4. **Chạy CPU `cpu_ms`.** Mỗi request mang theo số ms CPU của nó. Load generator bốc thăm số này theo **phân phối mũ, trung bình `s_cpu = 20 ms`** (ghi `t_cpu_start`, `t_cpu_end`).
5. Gửi kết quả (ghi `t_reply`), rồi **server đóng connection trước**.

Quy định về admission: nếu đã có `K = 200` request trong server thì request mới bị trả `REJ` ngay, không xếp hàng.

## 2. Ba cơ chế

| # | Cơ chế | Runtime | Chờ I/O | Chạy CPU | Tham số |
|---|---|---|---|---|---|
| 1 | Event loop một luồng | Python **3.14**, `asyncio.start_server`, `StreamReader`/`StreamWriter`, `asyncio.Runner` | `await asyncio.sleep`: **nhả** loop | trên loop: chặn loop | c thực tế luôn = 1 |
| 2 | Nhiều kernel thread | Python **3.14t** (free-threaded, không GIL) | `time.sleep`: **giữ thread** (A1) | trên thread của pool | pool **T = 16** thread; c = số core được ghim |
| 2' | Đối chứng: kernel thread có GIL | Python 3.14 bản thường | như cơ chế 2 | như cơ chế 2, nhưng GIL buộc chạy lần lượt | như cơ chế 2 |
| 3 | Nhiều virtual thread | **JDK 25**, `ServerSocket` + `Executors.newVirtualThreadPerTaskExecutor()` | `Thread.sleep`: **nhả** carrier | trên carrier | c = `-Djdk.virtualThreadScheduler.parallelism=c` |

Quy định chung cho cả ba:
- Server ghim vào **c core vật lý** bằng CPU affinity. Load generator ghim vào các core khác.
- Mọi tiến trình gọi `timeBeginPeriod(1)`. Không có nó, Windows làm tròn `sleep` lên 15.6 ms.
- Chọn cùng một phiên bản Python (3.14 / 3.14t) để không lẫn ảnh hưởng của phiên bản với ảnh hưởng của cơ chế (A4).
- Cơ chế 3 dùng JDK thuần, không dùng Spring. Lý do: Spring Boot với `spring.threads.virtual.enabled=true` phục vụ request trên đúng các virtual thread này. Bỏ Spring đi để loại phần overhead của framework ra khỏi số đo. Cần ghi lý do này trong báo cáo, hoặc hỏi lại thầy.

Lý do T = 16 cố định: mỗi request giữ thread khoảng 120 ms, nên pool nghẽn khi λ > T / 0.12 ≈ 133 req/s. Ở c = 4 với λ = 160 và 180, cơ chế 2 sẽ nghẽn **vì pool chứ không vì CPU**. Đây là điểm yếu cần thể hiện. Cách chọn T đúng theo định luật Little (T ≥ λ·(d_io + s_cpu)) được bàn ở phần khuyến nghị.

## 3. Load generator (client)

- **Open loop:** lập lịch trước toàn bộ thời điểm gửi theo Poisson(λ), rồi gửi đúng lịch, không chờ response.
- **Common random numbers:** cùng seed thì cùng chuỗi (thời điểm đến, `cpu_ms`) cho cả 3 cơ chế.
- Chạy **cùng máy** với server nhưng trên core riêng.
- **Đếm lỗi kết nối** cho mỗi lần đo. Có lỗi thì lần đo đó không hợp lệ.
- **Nghỉ 5 s giữa các lần đo.** Server đóng trước nên TIME_WAIT nằm phía server và không làm cạn 16.384 cổng tạm của client (A5).

## 4. Timestamp và file CSV

Mỗi tiến trình **chỉ tin đồng hồ của chính nó** (A6):
- Server đo các **khoảng** tính từ `t_recv` của nó: `io_start`, `io_done`, `cpu_start`, `cpu_end`, `reply`. Server gửi các khoảng này trong dòng trả lời. `io_done` là mốc danh nghĩa `io_start + 100 ms`, để `cpu_start − io_done` đúng bằng thời gian chờ người làm CPU.
- Client ghi `t_send` và `t_recv_client` bằng `time.perf_counter_ns()`. Các mốc phía server được dựng lại từ các khoảng trên. Phần chênh lệch `(t_recv_client − t_send) − (reply − 0)` là overhead mạng cộng accept, chia đều cho lượt đi và lượt về.
- Kiểm tra: nếu thời gian client thấy nhỏ hơn tổng thời gian server báo, dòng đó là lỗi đo.

Mỗi lần đo ghi một file CSV, mỗi request một dòng, đơn vị ms:

```
mechanism, c, lambda, rep, req_id, status, cpu_ms_req,
t_send, t_recv_server, t_io_start, t_io_done, t_cpu_start, t_cpu_end, t_reply, t_recv_client, net_overhead
```

Cột `t_io_start` được thêm khi viết code (2026-11-26). `t_io_start − t_recv_server` là thời gian chờ một thread rảnh, chỉ có ở cơ chế 2.

`status` có các giá trị:
- `OK`
- `REJ`
- `REFUSED`: backlog đầy, server không accept nổi. Đây là kết quả của hệ thống.
- `ERR`, `TIMEOUT`, `ERR_CLOCK`: lỗi đo.

Bảng summary của mỗi lần đo, chỉ tính trên phần sau warm-up:

| Đại lượng | Cách tính |
|---|---|
| Throughput X | số request `OK` / thời gian |
| R mean, R p95 | R = `t_recv_client − t_send` |
| Thời gian chờ trung bình | `t_cpu_start − t_io_done`, tức thời gian đứng chờ người làm CPU |
| Thời gian phục vụ trung bình | `t_cpu_end − t_cpu_start` |
| Tỉ lệ không làm | (`REJ` + `REFUSED` + lỗi) / số request đã gửi |
| CPU mỗi request | CPU time của tiến trình server / số request (dùng để hiệu chuẩn) |

## 5. Mô hình mô phỏng (A8, cách b)

Mô hình dựa trên `scenarios/coroutine_network_sim.py` (Socket LP và App LP). Phần App được tách thành từng tài nguyên. Mỗi LP là một tài nguyên:

| LP | Đại diện cho | Tham số |
|---|---|---|
| Client | load generator, gửi `NETWORK_DATA` | λ, cùng seed với lần đo thật |
| Socket | nhận `NETWORK_DATA`, kiểm tra K, gửi request vào CPU để đọc; nhận `APP_ACK` và trả về client | K |
| IOwait | chờ I/O, không giới hạn số request chờ cùng lúc | d_io |
| CPU | loop / core / carrier, hàng FIFO. Mỗi request vào **hai lần**: "read" và "compute" | c, `read_ms`, `cpu_scale` |
| ThreadPool (chỉ cơ chế 2) | T "vé": lấy vé trước IOwait, trả vé sau CPU | T |
| Collector | ghi các mốc thời gian, tính metric | không có |

Ánh xạ cơ chế vào tham số: cơ chế 1 dùng c = 1, không có ThreadPool. Cơ chế 2 dùng c = số core và có ThreadPool(T). Cơ chế 3 dùng c = số carrier, không có ThreadPool.

Lý do có lượt "read" (thêm khi viết code, 2026-11-26): ở server thật, việc đọc request cũng phải chờ loop/carrier rảnh. Số đo xác nhận điều này. Ở asyncio c=1 λ=10 (số đo 2026-12-03, phase 2, 3 replication), thời gian từ lúc gửi tới lúc server đọc xong (`t_recv_server − t_send`) như sau: request gửi lúc đang có một compute chạy chờ trung bình 34 ms (231 request), còn request gửi lúc CPU rảnh chỉ chờ khoảng 1 ms (749 request).

**Hiệu chuẩn:** tham số CPU của mô phỏng lấy từ **số đo thật ở mức λ thấp nhất** của mỗi c:
- `cpu_scale` = thời gian compute đo được / CPU yêu cầu
- `read_ms` = CPU mỗi request − thời gian compute
- độ trễ mạng = p10 của overhead / 2 Các mức λ cao hơn là **dự đoán**, không được chỉnh tham số cho khớp. Tiêu chí chấp nhận: sai số R mean ≤ ±10%.

## 6. Tham chiếu giải tích (dùng cho verify và validate)

- **Cơ chế 1 và 3:** IOwait cố định là trạm vô hạn người, nên dòng vào CPU vẫn là Poisson và CPU là M/M/c. Vì vậy W = d_io + Wq(M/M/c, Erlang C) + s_cpu, **chính xác** (bài giảng pe4; Jain chương 31).
- **Cơ chế 2:** pool là M/G/T với thời gian phục vụ d_io + cpu. Slide và Jain không có công thức đóng cho trường hợp này, nên pool được kiểm tra bằng bản cài đặt độc lập (`simulation/reference_queue.py`, so từng request) và bằng ca suy biến (T = 10 000 phải giống hệt không có pool).
- Đã kiểm tra độc lập bằng Monte Carlo (300k request × 5 seed): cả 6 trường hợp M/M/1, M/D/1 và tandem I/O → M/M/c đều có giá trị công thức nằm trong CI 95%.

## 7. Thiết kế thí nghiệm (A2, A3, A9)

Mức tải được chọn sao cho mọi dòng có cùng các mức ρ = λ·s_cpu / c = 0.2 / 0.5 / 0.8 / 0.9:

| c | λ (req/s) | Ghi chú |
|---|---|---|
| 1 | 10 / 25 / 40 / 45 | |
| 2 | 20 / 50 / 80 / 90 | |
| 4 | 40 / 100 / 160 / 180 | |
| 6 | 60 / 150 / 240 / 270 | **chỉ chạy khi máy có ≥ 8 core vật lý.** Script tự kiểm tra, không đủ thì bỏ qua và ghi log |

- **Cả 3 cơ chế chạy mọi mức λ** (A2). Asyncio vẫn chỉ có 1 loop. Khi quá tải, K = 200 bảo đảm lần đo kết thúc, và tỉ lệ `REJ` là kết quả cần báo cáo.
- **Pha 1, sàng lọc:** 2³ × r = 3, tổng 24 lần đo. Factor là cơ chế {asyncio, loom}, c {1, 4}, ρ {0.2, 0.8}. Thiết kế đầy đủ nên không có confounding.
- **Pha 2:** 3 cơ chế (+ đối chứng GIL) × các mức c × 4 mức ρ × r = 3.
- Mỗi lần đo: phát request 30 s, bỏ 5 s đầu (warm-up), nghỉ 5 s. Dùng seed 1–3 chung cho mọi cơ chế. Thứ tự các lần đo được xáo ngẫu nhiên.
- Phân tích: CI 95% theo phân phối t, phân bổ biến thiên bằng sign table và ANOVA trên log R.

## 8. Khác với code hiện có trong repo

| Chỗ | Repo hiện tại | Theo đặc tả này |
|---|---|---|
| Thứ tự | CPU rồi I/O | I/O rồi CPU |
| Thời gian | I/O mũ 40 ms; 2 workload | I/O cố định 100 ms; CPU mũ 20 ms; 1 workload |
| Connection | pool 64 kết nối giữ lâu | 1 kết nối mỗi request, server đóng trước |
| Tham số | P ∈ {1, 4}, ρ1 theo workload | c ∈ {1, 2, 4, 6}, bảng λ ở mục 7 |
| CSV | thời gian CPU và I/O | 8 mốc thời gian, status, overhead mạng |
| Mô phỏng | Source, Gate, Station, Pool, Sink | Client, Socket, IOwait, CPU, ThreadPool, Collector |
| Thư mục | `real/`, `sim/` | `real_system/`, `simulation/`, `evaluation/analysis/`, `evaluation/experiments/` (code cũ ở `temp/old-phase2/`) |
| Kiểm tra số core | không có | bỏ qua c = 6 nếu máy có < 8 core vật lý |
