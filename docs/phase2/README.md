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
evaluation/                  công cụ đánh giá: phân tích, các bước thí nghiệm và kết quả
  analysis/                    công thức hàng đợi, CI, tóm tắt 1 lần đo, thiết kế 2^k và ANOVA, vẽ hình
  experiments/                 config.py (mọi tham số), workload.py (dòng request dùng chung)
                               verify_simulator.py, run_measurements.py, run_simulations.py,
                               check_warmup.py, check_compute_first.py, validate_model.py, analyze_results.py
  measurement/                 noise-on.ps1, noise-off.ps1, run-all.ps1: đo lại toàn bộ với ít nhiễu (Windows)
  results/                     raw/real/phase1|phase2/*.csv (đo), raw/sim/phase1|phase2/*.csv (mô phỏng), summary/, figures/
tests/                       test_bkitevsim_fixes.py, test_simulation.py, test_analysis.py, test_real_system.py
```

Code cũ (thứ tự CPU rồi I/O, pool 64 connection) được giữ ở `temp/old-phase2/` để tham khảo, cùng với kết quả cũ.

## 2. Cách chạy

Cần: `uv sync`; Python 3.14t (`uv python install 3.14t`); JDK 25 giải nén trong `temp/jdk/jdk-25*`.

```powershell
make test                     # 67 test, khoảng 20 s
make verify                   # bước 6a: mô hình so với công thức, khoảng 1 phút
make measure PHASE=1          # đo pha 1 (24 lần đo, khoảng 15 phút)
make measure PHASE=2          # đo pha 2 (khoảng 1.5 giờ). KHÔNG dùng máy trong lúc đo
make warmup PHASE=2           # kiểm tra warm-up: trung bình trượt qua các replication (pe7)
make compute-first PHASE=1    # bằng chứng cho thứ tự "compute trước" của asyncio và Loom (mục 4)
make simulate PHASE=2         # hiệu chuẩn rồi mô phỏng mọi ô đã đo
make validate PHASE=2         # bước 6b: mô phỏng so với số đo (CI ghép cặp, ±10%)
make analyze PHASE=2          # bước 9: bảng CI, hiệu ứng / ANOVA, so sánh từng cặp cơ chế, hình
```

Đo lẻ 1 lần, hoặc chạy lẻ 1 mô phỏng:

```powershell
uv run python -m real_system.measure_one_run --mechanism loom --num-cores 4 --rate 160 --rep 1
uv run python -m simulation.build_model --mechanism loom --num-cores 4 --rate 160 --rep 1
```

`measure` bỏ qua các lần đo đã có CSV và JSON, nên bị ngắt thì chạy lại là đo tiếp. Lần đo nào có lỗi kết nối thì không hợp lệ: xóa file của lần đó rồi chạy lại.

### Điều kiện đo và cách đo lại toàn bộ

Bộ số đo hiện tại được đo đêm 2026-12-03 (phase 1: 23:41–23:56, phase 2: 23:56–01:28) trên laptop i7-10750H (6 core vật lý), Windows 11, cắm sạc, trong các điều kiện sau:
- CPU khóa ở 99% khi cắm sạc (`PROCTHROTTLEMAX` = `PROCTHROTTLEMIN` = 99), tức là tắt Turbo Boost, nên tần số không lên xuống theo nhiệt;
- loại thư mục repo khỏi Microsoft Defender, để Defender không quét các CSV đang được ghi;
- tắt tay Windows Update, Wi-Fi, OneDrive và thông báo, không dùng máy trong lúc đo;
- như mọi lần đo: `timeBeginPeriod(1)`, server và load generator ghim core riêng (c + 2 ≤ 6 core vật lý, nên bỏ c = 6).

Bộ đo trước (2026-11-27, turbo bật) nằm trong lịch sử git và trong `temp/old/results-measured-2026-11-27/`. So sánh hai bộ ở mục 6.

Đo lại toàn bộ (PowerShell **chạy bằng quyền admin**, khoảng 2 giờ):

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File evaluation\measurement\run-all.ps1 -DryRun     # chỉ in kế hoạch
pwsh -NoProfile -ExecutionPolicy Bypass -File evaluation\measurement\run-all.ps1             # chạy
pwsh -NoProfile -ExecutionPolicy Bypass -File evaluation\measurement\run-all.ps1 -Shutdown   # chạy qua đêm, xong thì tắt máy
```

Script chạy test và verify trước, rồi chép `evaluation/results` sang `temp/old/results-before-remeasure-<giờ>` (kiểm tra SHA1), và dời số đo cũ đi để mọi lần đo được đo lại. Sau đó nó bật `noise-on.ps1`, đo phase 1 và phase 2, và luôn gọi `noise-off.ps1` khi xong, kể cả khi lỗi hoặc bị Ctrl+C. Cuối cùng là warm-up, kiểm tra compute trước, mô phỏng, validate, phân tích và build report. `noise-on.ps1` lưu giá trị cũ vào `temp/noise/saved-state.json` và lưu cả power plan (`power-plan-backup.pow`); `noise-off.ps1` trả lại đúng các giá trị đó và kiểm tra lại. Log nằm ở `temp/noise/run-all-<giờ>.log`. Nếu bị ngắt giữa chừng thì chạy lại lệnh cũ: script đo tiếp, không chép và không dời dữ liệu thêm lần nữa.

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

### Sơ đồ lớp của hệ thống thực

Python và Java là ba server khác nhau nhưng nói cùng một giao thức (`protocol.py`, `LoomServer.okLine`). `measure_one_run` khởi động một server, ghim nó vào c core rồi chạy load generator.

```mermaid
classDiagram
    class RunSettings {
        <<dataclass>>
        mechanism, num_cores, rate_per_s, rep
        duration_s, warmup_s, io_wait_ms
        cpu_mean_ms, max_in_system, num_threads
        file_stem() str
        csv_path() Path
    }
    class measure_one_run {
        <<module>>
        build_server_command(settings, port)
        start_server(command, logical_cpus)
        measure_one_run(settings) dict
    }
    class load_generator {
        <<module>>
        open loop, 1 connection per request
        build_row(request, status, ...)
    }
    class Request {
        <<dataclass, evaluation/experiments/workload.py>>
        req_id, send_at_s, cpu_ms
    }
    class CpuBurner {
        iterations_per_us
        burn_us(us) int
    }
    class AsyncioServer {
        io_wait_ms, max_in_system, in_system
        handle_connection(reader, writer)
    }
    class ThreadServer {
        io_wait_ms, max_in_system, num_threads
        lock, pool: ThreadPoolExecutor
        try_admit() bool
        leave()
        accept_forever(listener)
        handle_request(conn, req_id, cpu_us, t_recv)
    }
    class LoomServer {
        <<Java>>
        inSystem: AtomicInteger
        handleConnection(socket)
        burnUs(us)
    }
    class protocol {
        <<module>>
        format_request / parse_request
        format_ok / format_reject / parse_response
    }
    class windows_helpers {
        <<module>>
        use_1ms_timer()
        pin_process(handle, logical_cpus)
        get_process_cpu_s(handle)
    }
    measure_one_run ..> RunSettings
    measure_one_run ..> windows_helpers : ghim core, đo CPU
    measure_one_run ..> load_generator : chạy
    load_generator ..> Request : gửi theo
    load_generator ..> protocol
    AsyncioServer --> CpuBurner
    ThreadServer --> CpuBurner
    AsyncioServer ..> protocol
    ThreadServer ..> protocol
    LoomServer ..> protocol : viết lại bằng tay
    measure_one_run ..> AsyncioServer : tiến trình con
    measure_one_run ..> ThreadServer : tiến trình con
    measure_one_run ..> LoomServer : tiến trình con
```

## 4. Mô hình mô phỏng

```
ClientLP -> SocketLP (backlog B) -> CpuLP "read" -> SocketLP (K) -> [ThreadPoolLP (T)] -> IoWaitLP (100 ms)
         -> CpuLP "compute" -> [ThreadPoolLP trả vé] -> SocketLP -> ClientLP -> CollectorLP
```

- **SocketLP, cửa vào giống server thật:**
  1. Kết nối chờ trong backlog cho tới khi CPU đọc nó. Có quá B kết nối đang chờ thì hệ điều hành từ chối, ra `REFUSED`.
  2. Đọc xong mới kiểm tra K, đúng chỗ cả ba server thật kiểm tra. Đã có K request trong hệ thống thì trả `REJ`. Request bị REJ vẫn tốn một lần đọc.
- **CpuLP có hai kiểu dùng CPU** (`config.CPU_SHARING`):
  - **Mỗi server phục vụ một việc tới khi xong** (asyncio, Loom): c worker task trong một `asyncio.TaskGroup`. Thứ tự là compute trước (`config.COMPUTE_FIRST`): một task vừa thức dậy vào hàng ready, còn kết nối mới phải chờ được accept. Bằng chứng (`uv run python -m evaluation.experiments.check_compute_first --phase 1`): ở phase 1, 94–99% số lần đọc bị trễ (chờ quá 5 ms) xảy ra khi không có compute nào đang chờ. Ở phase 2, mọi ô có ρ ≥ 0.8 cho 95–99,8%. Ở tải thấp, ít khi có compute chờ nên thứ tự ít quan trọng và tỉ lệ thấp hơn: 89–96% với asyncio (mọi c) và Loom c = 1, 67–78% với Loom c > 1 (mỗi carrier có hàng đợi riêng, nên một compute chờ ở carrier này không chặn lần đọc ở carrier khác).
  - **Processor sharing** (kernel thread, 3.14t và 3.14): n việc đang chạy chia nhau c core, mỗi việc chạy ở tốc độ min(1, c/n). Với GIL thì c = 1; switch interval 5 ms nhỏ so với 20 ms CPU nên các thread gần như chia đều. Main thread là thread duy nhất đọc request, nên mỗi lúc chỉ có một lần đọc.
  - **GIL (convoy effect):** mỗi request, main thread nhả GIL 2 lần (`accept`, `recv`). Khi worker đang tính, nó chỉ lấy lại được GIL sau switch interval, nên mỗi lần đọc chờ thêm 2 × 5 ms (`config.read_gil_wait_ms`). Hai con số này lấy từ code server và từ `sys.getswitchinterval()`, không chỉnh cho khớp số đo.
- **Mỗi request vào CPU hai lần.** Lần "read" là đọc request: ở server thật, việc đọc cũng phải chờ loop, carrier hay main thread rảnh. Lần "compute" là phần việc CPU.
- **CollectorLP** ghi CSV đúng định dạng của số đo thật, nên một script phân tích dùng chung cho cả hai.
- **Hiệu chuẩn** (`run_simulations.py`, chỉ dùng mức λ thấp nhất của mỗi cặp (cơ chế, c)):

  | Tham số | asyncio, Loom | threads, threads_gil |
  |---|---|---|
  | `cpu_scale` | thời gian compute đo được / CPU yêu cầu | (CPU tiến trình mỗi request − `read_ms`) / CPU yêu cầu |
  | `read_ms` | CPU tiến trình mỗi request − thời gian compute | lấy `read_ms` của asyncio cùng c (cùng code Python đọc và parse) |
  | `network_delay_ms` | p10 của overhead / 2 | như bên trái |
  | backlog B | một giá trị cho cả máy: trung vị của (số kết nối được đọc mỗi giây × thời gian chờ trước khi đọc) trên các lần đo có REFUSED (định luật Little) | như bên trái |

  Thread cần cách riêng. Với thread, `cpu_end − cpu_start` là thời gian thực trong lúc hệ điều hành hoặc GIL chia CPU, nên gồm cả lúc chờ: ở threads c=1 nó bằng 1,25 lần CPU yêu cầu khi λ=10 nhưng 4,6 lần khi λ=45, trong khi CPU tiến trình (GetProcessTimes) vẫn khoảng 20–22 ms mỗi request. Bản cũ lấy tỉ số này làm `cpu_scale`, nên với số đo ngày 27/11, threads_gil c=4 bị hiệu chỉnh 2,87 và mô phỏng ra 10 647 ms so với 224 ms đo thật.

  Các mức λ còn lại là dự đoán. Bản chẩn đoán (`sim_runs_phase*_diagnostic.csv`) dùng tốc độ CPU của chính từng lần đo; nó không phải dự đoán, chỉ để tách lỗi do máy (CPU hạ xung) khỏi lỗi cấu trúc mô hình.

### Sơ đồ lớp của mô hình

Lớp có nhãn `<<bkitevsim>>` là framework của thầy. Mỗi LP của nhóm kế thừa `BkSysCoLogicalProcess`: `coroutine_run()` chạy trong một `asyncio.Task` của `BkSysCoEventLoop`, còn `handle_event()` nhận sự kiện. Mũi tên nét đứt ghi tên sự kiện (`ServerEventType`) mà một LP gửi sang LP kia. `ThreadPoolLP` chỉ có ở hai cơ chế kernel thread; ở asyncio và Loom, `SocketLP` gửi `APP_DATA` thẳng tới `IoWaitLP` và `CpuLP` trả `APP_ACK` thẳng về `SocketLP`.

```mermaid
classDiagram
    class BkSysCoEventLoop {
        <<bkitevsim>>
        current_time
        register_lp(lp)
        run() dict
    }
    class BkSysCoLogicalProcess {
        <<bkitevsim>>
        lp_id, state
        coroutine_run()
        handle_event(event)
        send_event(event)
    }
    class Event {
        <<bkitevsim>>
        timestamp, sender_id, receiver_id
        event_type, payload
    }
    class ClientLP {
        workload: list~Request~
        network_delay_ms
    }
    class SocketLP {
        max_in_system K
        backlog B
        read_on_cpu, network_delay_ms
        number_in_system: TimeWeightedCount
    }
    class TimeWeightedCount {
        change(now_ms, delta)
        mean(end_ms) float
    }
    class ThreadPoolLP {
        num_threads T
        waiting: deque
    }
    class IoWaitLP {
        io_wait_ms
    }
    class CpuLP {
        num_servers c
        cpu_scale, read_ms
        compute_first, sharing
        read_gil_wait_ms
        reads, computes: deque
        in_service
        compute_ms(record) float
        next_job()
    }
    class CollectorLP {
        rows: list~dict~
    }
    class ModelSettings {
        <<dataclass>>
        num_cpu_servers, num_threads
        cpu_scale, read_ms, backlog
        sharing, compute_first, read_gil_wait_ms
    }
    class build_model {
        <<module>>
        settings_for(mechanism, num_cores, **overrides)
        create_server_sim(settings, workload)
        run_simulation(settings, workload) SimulationResult
    }
    class SimulationJob {
        <<dataclass, run_jobs.py>>
        settings, rate_per_s, duration_s, rep
        run_job(job) dict
    }
    BkSysCoLogicalProcess <|-- ClientLP
    BkSysCoLogicalProcess <|-- SocketLP
    BkSysCoLogicalProcess <|-- ThreadPoolLP
    BkSysCoLogicalProcess <|-- IoWaitLP
    BkSysCoLogicalProcess <|-- CpuLP
    BkSysCoLogicalProcess <|-- CollectorLP
    BkSysCoEventLoop o-- BkSysCoLogicalProcess : điều phối
    BkSysCoLogicalProcess ..> Event
    SocketLP *-- TimeWeightedCount
    ClientLP ..> SocketLP : NETWORK_DATA
    SocketLP ..> CpuLP : CPU_WORK (read)
    CpuLP ..> SocketLP : READ_DONE
    SocketLP ..> ThreadPoolLP : APP_DATA
    ThreadPoolLP ..> IoWaitLP : APP_DATA
    IoWaitLP ..> CpuLP : CPU_WORK (compute)
    CpuLP ..> ThreadPoolLP : APP_ACK
    ThreadPoolLP ..> SocketLP : APP_ACK
    SocketLP ..> ClientLP : REPLY
    ClientLP ..> CollectorLP : RESULT
    build_model ..> ModelSettings
    build_model ..> BkSysCoEventLoop : tạo, IS_FIXED=True
    SimulationJob --> ModelSettings
    SimulationJob ..> build_model : run_simulation
```

## 5. Verification (bước 6a): `make verify`

Kết quả (300 s × 5 replication mỗi ca). Bước này không dùng số đo. Lần chạy ngày 2026-12-03 ra `evaluation/results/summary/verification.csv` giống từng byte với lần ngày 2026-11-27, vì mô phỏng chỉ phụ thuộc seed:

| Ca | Công thức (ms) | Mô phỏng (ms) |
|---|---|---|
| d_io + M/M/1, ρ = 0.2 / 0.5 / 0.8 | 125.0 / 140.0 / 200.0 | 125.2 ± 1.5 / 140.4 ± 3.3 / 201.8 ± 16.3 |
| d_io + M/M/2, ρ = 0.8 | 155.6 | 154.1 ± 5.2 |
| d_io + M/M/4, ρ = 0.8 / 0.9 | 134.9 / 159.4 | 134.9 ± 1.8 / 160.7 ± 5.9 |
| d_io + M/D/1, ρ = 0.8 (suy biến: CPU cố định) | 160.0 | 157.6 ± 3.1 |
| M/M/1/K, K = 5, ρ = 0.9 (W và P_block) | 55.8 | 55.4 ± 2.5 |
| d_io + M/M/1-PS, ρ = 0.8: s/(1−ρ) | 200.0 | 202.3 ± 17.1 |
| d_io + M/D/1-PS, ρ = 0.8 (PS không phụ thuộc phân phối: cùng công thức) | 200.0 | 195.2 ± 6.2 |
| d_io + M/M/2-PS, ρ = 0.8 (cùng chuỗi sinh–tử với M/M/2) | 155.6 | 153.9 ± 5.1 |

Các kiểm tra khác:
- **So với bản cài đặt độc lập** (`reference_queue.py`, không dùng bkitevsim, viết theo kiểu khác): từng request phải có cùng trạng thái (OK, REJ, REFUSED) và cùng thời gian phản hồi. Có 11 ca: FIFO và compute trước ở c = 1, 4; processor sharing kèm pool ở c = 1, 4; GIL chờ 10 ms; và quá tải ρ = 2, nơi cả K lẫn backlog cùng tác động. Lệch lớn nhất là 0.001 ms; riêng processor sharing quá tải là 0.023 ms, do sai số làm tròn số thực cộng dồn qua 120 s.
  - Ở ca quá tải, thời gian đọc là 0,37 ms chứ không phải 0,5 ms. Với 0,5 ms, các lần đọc nối tiếp nhau kết thúc đúng lúc một lần chờ I/O 100 ms kết thúc, và hai chương trình có thể xếp thứ tự hai sự kiện đồng thời khác nhau (cả hai đều đúng).
- **Bảo toàn:** sent = OK + REJ + REFUSED.
- **Định luật Little:** N có trọng số thời gian bằng X·R, sai lệch < 2%.
- **Suy biến:** pool có T = 10 000 cho ra đúng từng dòng như khi không có pool.

## 6. Kết quả validation và việc còn mở

Số đo đêm 2026-12-03 (`evaluation/results/summary/validation_phase<N>.csv`). Mỗi (cơ chế, c) được hiệu chuẩn ở mức λ thấp nhất; các ô còn lại là dự đoán. Một ô có hơn 1% request không được phục vụ là ô quá tải.

**Phase 2, 48 ô** (12 ô hiệu chuẩn, 20 ô dự đoán chưa quá tải, 16 ô quá tải):

- **Ô dự đoán, chưa quá tải (20 ô):** 19/20 ô có 0 nằm trong CI 95% ghép cặp của (mô phỏng − đo) (Jain 13.4.1: lần mô phỏng và lần đo cùng seed nên là quan sát ghép cặp). 9/20 ô trong ±10% (ngưỡng do nhóm chọn). Bản chẩn đoán đạt 15/20 ô. Với r = 3, CI ghép cặp rộng, nên "0 nằm trong CI" là phép thử yếu, vì vậy báo cáo thêm sai số tương đối.
  - asyncio và Loom: 6/11 ô dự đoán trong ±10%; bản chẩn đoán 11/11. Sai số dự đoán đi theo cả hai chiều: asyncio c = 1 λ = 40 là −51%, Loom c = 1 λ = 40 là +36%, asyncio c = 2 λ = 50 là +33%. Đây là việc còn mở #1.
  - threads và threads_gil: 3/9 ô trong ±10%, bản chẩn đoán 4/9. Đây là việc còn mở #3.
- **Ô quá tải (16 ô):** thông lượng khớp trong ±10% ở 12/16 ô. Bốn ô còn lại (asyncio c = 2 λ = 80 và 90, threads_gil c = 2 λ = 80, threads_gil c = 4 λ = 180) có thông lượng mô phỏng thấp hơn thật 13–17%, vì mô phỏng bỏ nhiều request hơn 4–10 điểm phần trăm. R của threads_gil quá tải lệch −13% tới +11%, trừ c = 1 λ = 45 (−71%; ô này chỉ có 2,2% không được phục vụ, sát ngưỡng). R của asyncio quá tải thấp hơn thật 14–26% (việc còn mở #2).

**Phase 1, 8 ô** (4 hiệu chuẩn, 3 dự đoán chưa quá tải, 1 quá tải): 3/3 ô dự đoán trong ±10%, 2/3 ô có 0 trong CI ghép cặp; ô quá tải (asyncio c = 4 λ = 160) có thông lượng khớp (−1,5%) nhưng R thấp hơn thật 24%, cùng hiện tượng với việc còn mở #2.

**So với bộ đo ngày 2026-11-27 (turbo bật).** Để kiểm tra điều kiện đo đã kiểm soát được những gì:

| | 2026-11-27 | 2026-12-03 |
|---|---|---|
| Tốc độ vòng đốt CPU lúc server khởi động, chênh giữa các lần đo (phase 2, theo cơ chế) | 23–35% | 8–13% |
| Thời gian compute / CPU yêu cầu (asyncio, Loom, phase 2), trung bình ở λ thấp nhất → λ cao nhất | 0,94 → 1,02 (tăng theo tải) | 1,07 → 1,05 (không tăng theo tải) |
| Phase 2, ô dự đoán chưa quá tải: trong ±10% / 0 trong CI ghép cặp / chẩn đoán trong ±10% | 8/22, 18/22, 18/22 | 9/20, 19/20, 15/20 |
| Ô quá tải: thông lượng trong ±10% | 13/14 | 12/16 |
| Trung vị nửa độ rộng CI 95% của R đo được, tương đối | phase 1: 35,5%, phase 2: 18,1% | phase 1: 26,7%, phase 2: 23,7% |

Không có lỗi kết nối nào; p99 độ trễ gửi của load generator ≤ 2,3 ms. Số ô dự đoán và ô quá tải khác nhau giữa hai bộ, vì một ô sát ngưỡng 1% có thể rơi về bên này hoặc bên kia.

Việc còn mở:

1. **Tốc độ CPU vẫn khác nhau giữa các lần đo, và hiệu chuẩn chỉ dùng 3 lần đo.** Khóa CPU ở 99% đã bỏ được việc chậm dần theo tải (bộ cũ, phase 2: 0,94 ở λ thấp, 1,02 ở λ cao). Nhưng ở phase 2, các lần đo chạy từ 00:15 tới 00:42 tốn CPU cho mỗi ms yêu cầu nhiều hơn các lần đo còn lại của cùng cơ chế 5–12%, bất kể tải. Lần chậm nhất cần 1,28 lần CPU yêu cầu. Cả 12/72 lần đo asyncio và Loom có tỉ số compute / CPU yêu cầu > 1,10 đều nằm trong khoảng này. Ngoài khoảng đó, tỉ số trung bình là 1,00 (asyncio) và 1,03 (Loom). Tốc độ đo lúc server khởi động không bắt được hiện tượng này (tương quan −0,08). Event log của Windows ghi lại, cùng lúc khoảng này bắt đầu:
   - 00:14:24: ASUS PC Assistant tự chạy;
   - 00:14:37: Windows Automatic Maintenance đổi trạng thái;
   - 00:14:38: tạo snapshot VSS;
   - 00:14:41: NTFS quét toàn bộ volume bitmap.

   Đó mới là trùng thời điểm, chưa chứng minh là nguyên nhân. Vì thứ tự đo được xáo trộn, khoảng chậm rơi ngẫu nhiên vào các ô. Khi nó rơi vào lần đo hiệu chuẩn (Loom c = 1 λ = 10: cả 3 lần; asyncio c = 2 λ = 20: 2/3 lần), mô hình nhận `cpu_scale` quá cao (1,12 và 1,17) và dự đoán dư (Loom c = 1 λ = 40: +36%; asyncio c = 2 λ = 50: +33%). Khi nó rơi vào lần đo được dự đoán, mô hình dự đoán thiếu (asyncio c = 1 λ = 40: −51%, rep 1 và rep 2 có tỉ số 1,20). Bản chẩn đoán, dùng tốc độ CPU của chính từng lần đo, đưa cả 11 ô asyncio và Loom về trong ±10%. Phần sai số này vì vậy do máy, không do cấu trúc hàng đợi của mô hình. Lần đo sau nên tắt Automatic Maintenance và các dịch vụ của hãng (ASUS) trong lúc đo.
2. **asyncio quá tải chờ trước khi đọc lâu hơn mô hình** (khoảng 4,6–5,3 s so với 3,2–3,5 s, ở mọi ô asyncio quá tải của cả hai phase). Có lẽ asyncio cần nhiều vòng loop cho một lần đọc (accept, tạo task, callback đọc), mỗi vòng lại xếp sau các compute, trong khi mô hình gộp tất cả vào một lần đọc 0,22–0,23 ms. Chưa kiểm chứng.
3. **Kernel thread: mô hình processor sharing không bắt được những lần đo mà pool 16 thread bị đầy.** Ở threads c = 1 λ = 40, R đo được của 3 replication là 2901 / 179 / 297 ms. Với cùng hiệu chuẩn, processor sharing cho 292 / 170 / 244 ms, còn "mỗi core một việc" cho 408 / 236 / 375 ms. Rep 2 và rep 3 nằm giữa hai kiểu mô hình. Rep 1 có thời gian compute bằng 10,8 lần CPU yêu cầu và chờ thread trong pool trung bình 2,4 s, trong khi mô hình chỉ chờ 39 ms. CPU tiến trình mỗi request vẫn chỉ 24,6 ms, nên bản chẩn đoán cũng không sửa được.
   - Ba lần lệch lớn nhất kiểu này đều nằm trong khoảng chậm của việc #1: threads c = 1 λ = 40 rep 1, threads c = 2 λ = 80 rep 3 và threads_gil c = 1 λ = 40 rep 3.
   - Ngoài khoảng đó, mô hình vẫn lệch theo cả hai chiều: threads c = 2 λ = 90 rep 1, thật 737 ms, mô hình 1348 ms; threads_gil c = 1 λ = 40 rep 1, thật 516 ms, mô hình 327 ms.

   Hệ điều hành có xen kẽ các thread (ở c = 1, compute kéo dài trung bình từ 1,25 lần CPU yêu cầu khi λ = 10 tới 4,6–5,9 lần ở λ = 40–45), nhưng quantum của Windows (cỡ vài chục ms, so với 20 ms CPU mỗi request) và việc ưu tiên thread vừa thức dậy làm nó không phải processor sharing lý tưởng. Phần này chưa được mô hình hóa.
4. **Mỗi ô chỉ có r = 3 lần lặp,** nên ở tải cao khoảng tin cậy rất rộng (ví dụ threads c = 1 λ = 40: 1126 ± 3823 ms). "Nằm trong khoảng tin cậy" là một phép thử yếu. Ở ρ ≥ 0.8, phần lớn dao động giữa các replication đến từ workload của từng seed. Rep 2 có CPU yêu cầu trung bình thấp nhất ở 46/48 ô (khoảng 18,4–19,3 ms, so với 20,4–21,1 ms ở rep 1). Ở 10/11 ô có ρ ≥ 0.8 mà chưa quá tải, R của rep 2 cũng thấp nhất. Ngoại lệ duy nhất là Loom c = 2 λ = 80, và rep 2 của ô này rơi vào khoảng chậm của việc #1.
5. **ρ được tính theo số core,** nhưng asyncio và threads_gil chỉ có một "quầy". Ở c = 2 và c = 4 chúng chạy ở ρ thật từ 1,0 tới 3,6, nên trong ANOVA yếu tố c và ρ bị trộn với cơ chế.
6. **Warm-up 5 s chỉ được kiểm chứng một phần** (`make warmup`, trung bình trượt qua các replication, pe7).
   - Ở tải thấp, đường cong phẳng ngay từ đầu.
   - Ở ρ = 0.8, R tăng từ lúc hệ thống rỗng tới khoảng giây thứ 6–7 rồi giảm lại. Mọi cơ chế lên đỉnh cùng lúc vì dùng chung seed, tức đỉnh này là của workload, lớn hơn hiệu ứng transient. Với 30 s và r = 3 vì vậy không xác định được điểm gãy.
   - Vài ô chưa tới 1% request không được phục vụ nhưng R tăng suốt lần đo, nên chúng không có trạng thái ổn định: asyncio c = 2 λ = 50 (trung bình 5–12 s: 1,6 s; 20–30 s: 3,6 s), threads c = 2 λ = 80 và λ = 90 (tăng khoảng 2 lần), Loom c = 2 λ = 80 (tăng 1,3 lần).
