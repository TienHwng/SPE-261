# Phase 2: hệ thống thực, mô hình mô phỏng và pipeline thí nghiệm

Đặc tả đã chốt nằm ở [dev-spec.md](dev-spec.md). Tài liệu này mô tả code và cách chạy (user manual).

Có hai khái niệm khác nhau, đừng lẫn:
- **Hệ thống thực** (`real_system/`): 3 server chạy thật, đo bằng load generator.
- **Mô phỏng** (`simulation/`): mô hình trên DES `bkitevsim` của thầy (`IS_FIXED=1`), dựng lại hệ thống thực.

## 1. Cấu trúc thư mục

```
real_system/                 hệ thống thực
  servers/asyncio_server.py    cơ chế 1: event loop một luồng (Python 3.14)
  servers/thread_server.py     cơ chế 2: pool T kernel thread (3.14t không GIL; 3.14 có GIL = đối chứng 2')
  servers/LoomServer.java      cơ chế 3: virtual thread (JDK 25)
  protocol.py                  định dạng request/response (Java viết lại bằng tay, phải giữ khớp)
  cpu_work.py                  vòng lặp CPU đã hiệu chuẩn
  windows_helpers.py           timeBeginPeriod(1), ghim core, CPU time của tiến trình, đếm core
  load_generator.py            open loop, 1 connection mỗi request, dựng lại mốc thời gian phía server
  measure_one_run.py           chạy 1 lần đo -> 1 CSV + 1 JSON
simulation/                  mô hình mô phỏng (mỗi LP là một tài nguyên)
  event_types.py, client_lp.py, socket_lp.py, io_wait_lp.py, cpu_lp.py, thread_pool_lp.py, collector_lp.py
  build_model.py               ráp các LP, chạy 1 lần mô phỏng
  run_jobs.py                  chạy song song nhiều replication
  reference_queue.py           bản cài đặt độc lập (không dùng bkitevsim), chỉ để verify
analysis/                    công thức hàng đợi, CI, tóm tắt 1 lần đo, thiết kế 2^k và ANOVA, vẽ hình
experiments/                 config.py (mọi tham số), workload.py (dòng request dùng chung)
                             verify_simulator.py, run_measurements.py, run_simulations.py,
                             validate_model.py, analyze_results.py
tests/                       test_bkitevsim_fixes.py, test_simulation.py, test_analysis.py, test_real_system.py
results/                     raw/real/phase1|phase2/*.csv (đo), raw/sim/phase1|phase2/*.csv (mô phỏng), summary/, figures/
```

Code cũ (thứ tự CPU rồi I/O, pool 64 connection) được giữ ở `temp/old-phase2/` để tham khảo, cùng với kết quả cũ.

## 2. Cách chạy

Cần: `uv sync`; Python 3.14t (`uv python install 3.14t`); JDK 25 giải nén trong `temp/jdk/jdk-25*`.

```powershell
make test                     # 54 test, khoảng 10 s
make verify                   # bước 6a: mô hình so với công thức, khoảng 1 phút
make measure PHASE=1          # đo pha 1 (24 lần đo, khoảng 15 phút)
make measure PHASE=2          # đo pha 2 (khoảng 1.5 giờ). KHÔNG dùng máy trong lúc đo
make simulate PHASE=2         # hiệu chuẩn rồi mô phỏng mọi ô đã đo
make validate PHASE=2         # bước 6b: mô phỏng so với số đo
make analyze PHASE=2          # bước 9: bảng CI, hiệu ứng / ANOVA, hình
```

Đo lẻ 1 lần, hoặc chạy lẻ 1 mô phỏng:

```powershell
uv run python -m real_system.measure_one_run --mechanism loom --num-cores 4 --rate 160 --rep 1
uv run python -m simulation.build_model --mechanism loom --num-cores 4 --rate 160 --rep 1
```

`measure` bỏ qua các lần đo đã có CSV và JSON, nên bị ngắt thì chạy lại là đo tiếp. Lần đo nào có lỗi kết nối thì không hợp lệ: xóa file của lần đó rồi chạy lại.

## 3. Hệ thống thực

Một request: client mở connection và gửi `req_id cpu_us`. Server đọc request, chờ I/O 100 ms, chạy CPU `cpu_us`, trả lời, rồi **đóng connection trước**. Server có quá K = 200 request thì trả `REJ`.

| Cơ chế | Chờ I/O | Chạy CPU | Số người làm CPU |
|---|---|---|---|
| asyncio | `await asyncio.sleep`: nhả loop | trên loop | 1 |
| threads (3.14t) | `time.sleep`: **giữ thread** | trên thread | c core, nhưng tối đa T = 16 request cùng lúc |
| threads_gil (3.14) | như trên | GIL cho một thread chạy mỗi lúc | 1 |
| loom (JDK 25) | `Thread.sleep`: nhả carrier | trên carrier | c carrier |

Các điểm đã kiểm tra khi viết code:
- **Ghim core:** server dùng c core vật lý đầu tiên (mỗi core một logical CPU). Load generator dùng 2 core vật lý cuối. Máy 6 core chạy được c ∈ {1, 2, 4}; c = 6 cần ≥ 8 core nên tự bỏ qua.
- **Không dùng `python.exe` của `.venv` để chạy server.** Trên Windows file đó chỉ là launcher, nó sinh tiến trình Python thật làm tiến trình con, nên ghim core và đo CPU sẽ trúng launcher. `measure_one_run` dùng `sys._base_executable`. Code cũ trong `temp/old-phase2` bị lỗi này, nên số đo cũ không tin được về phần ghim core và CPU.
- **Mốc thời gian:** server gửi về các khoảng tính từ lúc nó đọc request. Client dựng lại mốc phía server trên đồng hồ của client, chia đều overhead cho lượt đi và lượt về (xem `load_generator.build_row`).
- **`t_io_done` là mốc danh nghĩa** (`t_io_start + 100 ms`). Vì vậy `t_cpu_start − t_io_done` chính là thời gian chờ người làm CPU: chờ loop, chờ carrier, chờ core.
- **`t_io_start − t_recv_server`** là thời gian chờ một thread rảnh. Chỉ cơ chế 2 có khoảng chờ này.
- **CPU mỗi request:** client đọc CPU time của tiến trình server (GetProcessTimes) lúc hết warm-up và lúc gửi xong.
- **Trạng thái của request:**
  - `OK`;
  - `REJ`: vượt K;
  - `REFUSED`: backlog đầy, server quá tải tới mức không accept nổi. Đây là kết quả của hệ thống, không phải lỗi đo;
  - `ERR`, `TIMEOUT`, `ERR_CLOCK`: lỗi đo, làm lần đo không hợp lệ.

CSV của mỗi lần đo, đơn vị ms, trên đồng hồ của client:

```
mechanism, c, lambda, rep, req_id, status, cpu_ms_req,
t_send, t_recv_server, t_io_start, t_io_done, t_cpu_start, t_cpu_end, t_reply, t_recv_client, net_overhead
```

## 4. Mô hình mô phỏng

```
ClientLP -> SocketLP (K) -> CpuLP "read" -> [ThreadPoolLP (T)] -> IoWaitLP (100 ms) -> CpuLP "compute"
         -> [ThreadPoolLP trả vé] -> SocketLP -> ClientLP -> CollectorLP
```

- **CpuLP:** c worker task trong một `asyncio.TaskGroup`, dùng chung một hàng FIFO (`wait_for` / `advance_time`). Cách này chỉ đúng khi bật `IS_FIXED` (F1, F4, F5).
- **Mỗi request vào CPU hai lần.** Lần "read" là đọc request: ở server thật, việc đọc cũng phải chờ loop/carrier rảnh. Số đo xác nhận điều này: ở asyncio c=1 λ=10, request đến lúc CPU đang bận phải chờ khoảng 47 ms mới được đọc, còn lúc CPU rảnh chỉ khoảng 4 ms. Lần "compute" là phần việc CPU.
- **CollectorLP** ghi CSV đúng định dạng của số đo thật, nên một script phân tích dùng chung cho cả hai.
- **Hiệu chuẩn** (`run_simulations.py`, chỉ dùng mức λ thấp nhất của mỗi cặp (cơ chế, c)):

  | Tham số | Cách tính |
  |---|---|
  | `cpu_scale` | thời gian compute đo được / CPU yêu cầu |
  | `read_ms` | CPU mỗi request − thời gian compute |
  | `network_delay_ms` | p10 của overhead / 2 |

  Các mức λ còn lại là dự đoán.

## 5. Verification (bước 6a): `make verify`

Kết quả lần chạy ngày 2026-11-26 (300 s × 5 replication mỗi ca):

| Ca | Công thức (ms) | Mô phỏng (ms) |
|---|---|---|
| d_io + M/M/1, ρ = 0.2 / 0.5 / 0.8 | 125.0 / 140.0 / 200.0 | 125.2 ± 1.5 / 140.4 ± 3.3 / 201.8 ± 16.3 |
| d_io + M/M/2, ρ = 0.8 | 155.6 | 154.1 ± 5.2 |
| d_io + M/M/4, ρ = 0.8 / 0.9 | 134.9 / 159.4 | 134.9 ± 1.8 / 160.7 ± 5.9 |
| d_io + M/D/1, ρ = 0.8 (suy biến: CPU cố định) | 160.0 | 157.6 ± 3.1 |
| M/M/1/K, K = 5, ρ = 0.9 (W và P_block) | 55.8 | 55.4 ± 2.5 |
| Pool M/G/16, xấp xỉ Allen–Cunneen | 125.9 | 126.1 ± 1.4 |

Các kiểm tra khác:
- **Bước read trên CPU:** không có công thức đóng, vì hai lần vào CPU của cùng một request tương quan với nhau. Vì vậy mô hình được so với một bản cài đặt độc lập (`reference_queue.py`): từng request lệch nhau ≤ 0.001 ms. Lúc đầu mình thử một công thức xấp xỉ W ≈ d_io + 2Wq + s. Công thức đó sai 5–15%, nên đã bỏ.
- **Bảo toàn:** sent = OK + REJ.
- **Định luật Little:** N có trọng số thời gian bằng X·R, sai lệch < 2%.
- **Suy biến:** pool có T = 10 000 cho ra đúng từng dòng như khi không có pool.

## 6. Việc còn mở (cần làm khi có số đo đầy đủ)

1. **Loom và asyncio ở tải cao chậm hơn mô hình FIFO rất nhiều.** Kết quả đo thử 30 s:
   - Loom c=4 λ=160 (tải thực khoảng 0.88 mỗi carrier): R = 844 ms. Hàng M/M/4 FIFO dự đoán khoảng 160 ms.
   - asyncio c=1 λ=40: R = 765 ms. Riêng phần chờ để được đọc đã khoảng 400 ms, lớn hơn phần chờ compute (243 ms).

   Giả thuyết cần kiểm chứng:
   - asyncio cần vài vòng loop mới đọc xong một request (accept → tạo task → callback đọc). Vì vậy request vào CPU nhiều hơn một lần.
   - Loom: thread nền của JVM (unparker, poller, JIT, GC) tranh core với carrier. Lịch của ForkJoinPool cũng không phải FIFO.

   Đây chính là việc của bước validate: mô hình sai ở đâu thì ghi lại và giải thích, không chỉnh tham số cho khớp.
2. **Cơ chế 2 dùng CPU theo kiểu processor sharing.** 16 thread chia nhau c core, nên thời gian phục vụ bị kéo dài. Mô hình dùng FIFO, nên với cơ chế 2 chỉ so R, không so riêng phần chờ và phần phục vụ.
3. **`report.md`** trong thư mục này vẫn là phân tích của thiết kế cũ. Phải viết lại sau khi đo xong.
