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
                               check_warmup.py, validate_model.py, analyze_results.py
  results/                     raw/real/phase1|phase2/*.csv (đo), raw/sim/phase1|phase2/*.csv (mô phỏng), summary/, figures/
tests/                       test_bkitevsim_fixes.py, test_simulation.py, test_analysis.py, test_real_system.py
```

Code cũ (thứ tự CPU rồi I/O, pool 64 connection) được giữ ở `temp/old-phase2/` để tham khảo, cùng với kết quả cũ.

## 2. Cách chạy

Cần: `uv sync`; Python 3.14t (`uv python install 3.14t`); JDK 25 giải nén trong `temp/jdk/jdk-25*`.

```powershell
make test                     # 65 test, khoảng 20 s
make verify                   # bước 6a: mô hình so với công thức, khoảng 1 phút
make measure PHASE=1          # đo pha 1 (24 lần đo, khoảng 15 phút)
make measure PHASE=2          # đo pha 2 (khoảng 1.5 giờ). KHÔNG dùng máy trong lúc đo
make warmup PHASE=2           # kiểm tra warm-up: trung bình trượt qua các replication (pe7)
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
  - **Mỗi server phục vụ một việc tới khi xong** (asyncio, Loom): c worker task trong một `asyncio.TaskGroup`. Thứ tự là compute trước (`config.COMPUTE_FIRST`): một task vừa thức dậy vào hàng ready, còn kết nối mới phải chờ được accept. Bằng chứng: ở phase 1, 94–99% số lần đọc bị trễ xảy ra khi không có compute nào đang chờ.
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

  Thread cần cách riêng. Với thread, `cpu_end − cpu_start` là thời gian thực trong lúc hệ điều hành hoặc GIL chia CPU, nên gồm cả lúc chờ: ở threads c=1 nó bằng 1,0 lần CPU yêu cầu khi λ=10 nhưng 3,7 lần khi λ=45, trong khi CPU tiến trình (GetProcessTimes) vẫn khoảng 20 ms mỗi request. Bản cũ lấy tỉ số này làm `cpu_scale`, nên threads_gil c=4 bị hiệu chỉnh 2,87 và mô phỏng ra 10 647 ms so với 224 ms đo thật.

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

Kết quả lần chạy ngày 2026-11-27 (300 s × 5 replication mỗi ca):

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

Phase 2, 48 ô (`evaluation/results/summary/validation_phase2.csv`):

- **Ô dự đoán, chưa quá tải (22 ô):** 18/22 ô có 0 nằm trong CI 95% ghép cặp của (mô phỏng − đo) (Jain 13.4.1: lần mô phỏng và lần đo cùng seed nên là quan sát ghép cặp); 8/22 ô trong ±10% (ngưỡng do nhóm chọn); bản chẩn đoán đạt 18/22 ô trong ±10%. Với r = 3, CI ghép cặp rộng, nên "0 nằm trong CI" là phép thử yếu, vì vậy báo cáo thêm sai số tương đối.
- **Ô quá tải (14 ô):** thông lượng khớp trong ±10% ở 13/14 ô, tỉ lệ không được phục vụ khớp trong vài điểm phần trăm. R của threads_gil quá tải lệch −13% tới +25% (trước khi sửa: −35% tới −37%). R của asyncio quá tải vẫn thấp hơn thật khoảng 25%.

Việc còn mở:

1. **CPU laptop hạ xung khi chạy tải nặng lâu.** Dự đoán của asyncio và Loom ở tải cao thấp hơn thật 15–50%, nhưng bản chẩn đoán (đưa vào tốc độ CPU thật của từng lần đo) về trong ±10%. Phần chênh vì vậy do máy, không do cấu trúc mô hình.
2. **asyncio quá tải chờ trước khi đọc lâu hơn mô hình** (khoảng 4,9 s so với 3,3 s). Có lẽ asyncio cần nhiều vòng loop cho một lần đọc (accept, tạo task, callback đọc), mỗi vòng lại xếp sau các compute. Mô hình gộp tất cả vào một lần đọc 0,28 ms.
3. **threads không GIL ở tải cao chậm hơn cả hai kiểu mô hình.** Ở c=1 λ=40: thật 248 ms, processor sharing 167 ms, mỗi core một việc 216 ms (cùng hiệu chỉnh, chỉ đổi kiểu dùng CPU). Thời gian compute bị kéo dài 2–4 lần chứng tỏ hệ điều hành có xen kẽ các thread, nhưng quantum của Windows (cỡ vài chục ms, so với 20 ms CPU mỗi request) và việc ưu tiên thread vừa thức dậy làm nó không phải processor sharing lý tưởng. Chưa mô hình hóa.
4. **Mỗi ô chỉ có r = 3 lần lặp,** nên ở tải cao khoảng tin cậy rất rộng (ví dụ 1622 ± 1924 ms). "Nằm trong khoảng tin cậy" là một phép thử yếu.
5. **ρ được tính theo số core,** nhưng asyncio và threads_gil chỉ có một "quầy". Ở c = 2 và c = 4 chúng chạy ở ρ thật từ 1,0 tới 3,6, nên trong ANOVA yếu tố c và ρ bị trộn với cơ chế.
6. **Warm-up 5 s chỉ được kiểm chứng một phần** (`make warmup`, trung bình trượt qua các replication, pe7). R tăng từ lúc hệ thống rỗng tới khoảng giây thứ 5–6, nên 5 s bỏ đúng phần khởi động, và ở tải thấp đường cong phẳng ngay sau đó. Ở ρ ≥ 0.8 đường cong không đi ngang: các cơ chế lên xuống cùng nhịp vì dùng chung seed, tức dao động do workload, lớn hơn hiệu ứng transient, nên với 30 s và r = 3 không xác định được điểm gãy. Vài ô chưa tới 1% request không được phục vụ nhưng R tăng suốt lần đo (asyncio c = 2 λ = 50, threads_gil c = 2 λ = 50, threads c = 2 λ = 90): chúng không có trạng thái ổn định.
