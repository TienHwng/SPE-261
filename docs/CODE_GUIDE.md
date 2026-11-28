# Hướng dẫn hiểu code — SPE-CC-005, giai đoạn 2

Tài liệu này giúp Developer của nhóm đọc hiểu toàn bộ code giai đoạn 2 để tự giải thích cho người chấm.
Mọi tên hàm, tham số và giá trị mặc định đều lấy từ code thật. Lý thuyết chỉ lấy từ `THEORY.md`, ghi bằng
mã `[T-x.y]`. Đặc tả (giao thức, CSV, metric, seed) nằm ở [Phụ lục A](#phụ-lục-a-contract-thí-nghiệm); môi
trường đo ở [Phụ lục B](#phụ-lục-b-môi-trường-đo); bảng "ai gọi ai" và bảng đối chiếu yêu cầu nằm ở
[flow.md](flow.md); 4 lệnh chạy nằm ở đầu `README.md`. Tài liệu này giải thích **vì sao** code được viết như vậy.

Thư mục gốc dự án là thư mục chứa `bkitevsim/` và `Makefile`. Mọi đường dẫn dưới đây tính từ đó.

---

## 0. Mục lục

1. [Bức tranh tổng thể](#1-bức-tranh-tổng-thể-đọc-trong-5-phút)
2. [Cấu trúc thư mục](#2-cấu-trúc-thư-mục)
3. [Một request đi qua hệ thống thật](#3-một-request-đi-qua-hệ-thống-thật)
4. [Ba server (3 cơ chế)](#4-ba-server-3-cơ-chế)
5. [Client `client/loadgen.py`](#5-client-clientloadgenpy)
6. [Thư viện dùng chung `common/`](#6-thư-viện-dùng-chung-common)
7. [Simulator `scenarios/request_server_sim.py`](#7-simulator-scenariosrequest_server_simpy)
8. [Chạy thí nghiệm `experiments/`](#8-chạy-thí-nghiệm-experimentsrun_matrixpy-configjson)
9. [Phân tích `analysis/`](#9-phân-tích-analysis)
10. [Test `tests/`](#10-test-tests)
11. [Call graph toàn hệ thống](#11-call-graph-toàn-hệ-thống)
12. [Hướng dẫn đọc output](#12-hướng-dẫn-đọc-output)
13. [Câu hỏi người chấm có thể hỏi](#13-câu-hỏi-người-chấm-có-thể-hỏi-và-cách-trả-lời)
14. [Điểm cần lưu ý / giới hạn](#14-điểm-cần-lưu-ý--giới-hạn)
15. [Bảng thuật ngữ](#15-bảng-thuật-ngữ)
16. [Phụ lục A. Contract thí nghiệm](#phụ-lục-a-contract-thí-nghiệm)
17. [Phụ lục B. Môi trường đo](#phụ-lục-b-môi-trường-đo)

---

## 1. Bức tranh tổng thể (đọc trong 5 phút)

### 1.1 Bài toán

Ta có **một server nhận request**. Mỗi request gồm hai bước:

1. Chờ I/O `d_io` = 100 ms. Bước này không tốn CPU, nên các request khác vẫn chạy được trong lúc chờ.
2. Tính toán CPU `s_cpu` = 20 ms. Server chỉ có c "đơn vị CPU", nên tối đa c request được tính cùng lúc.

Server được viết theo **3 cơ chế đồng thời** (study factor `mechanism`):

| Cơ chế | Cách viết |
|---|---|
| `eventloop_py312` | 1 thread + asyncio event loop |
| `threads_py313` | nhiều kernel thread, Python 3.13 free-threaded (GIL tắt) |
| `virtual_java21` | Java 21 virtual threads, c carrier thread |

Mục tiêu là đo response time và throughput của 3 cơ chế khi thay đổi c và tải λ, rồi so sánh chúng.

Có **hai cách** để có số liệu:

| | Hệ thống thật | Mô phỏng DES |
|---|---|---|
| Thời gian | wall-clock, đo bằng đồng hồ máy | thời gian ảo (virtual time), do scheduler của DES điều khiển [T-9.6] |
| Thực thi | server chạy thật trên CPU thật; client bắn request qua TCP | các event có timestamp truyền giữa 5 LP trong `bkitevsim` [T-9.3] |
| Nhiễu | CPU đổi xung nhịp, OS, tiến trình khác | không có nhiễu ngoài mô hình |
| Ghi ra | `data/real/*.csv` | `data/sim/*.csv`, cùng schema |

### 1.2 Vì sao phải verify → validate → rồi mới so sánh

- **Verification** ("Are we building the system right?", [T-9.6], [T-10.1]): mô phỏng có được *cài* đúng
  không. Ví dụ: chạy tất định phải ra đúng `r = 120`; mô phỏng M/M/c phải khớp công thức. Phần này nằm trong
  `tests/`.
- **Validation** ("Are we building the right system?", [T-10.2]): mô hình có *đại diện* cho hệ thật không, tức
  sim phải khớp số đo thật ở mọi ô của lưới. Phần này nằm trong bảng (b) của `analysis/compare.py`.
- Chỉ khi hai bước trên đạt thì so sánh 3 cơ chế mới có nghĩa. Nếu mô hình sai, chênh lệch giữa các cơ chế có
  thể chỉ là lỗi đo hoặc lỗi cài đặt.

### 1.3 Kiến trúc tổng thể

```mermaid
flowchart LR
    RM["experiments/run_matrix.py"] -->|"bật / tắt server mỗi ô"| SRV
    RM -->|"chạy client"| LG["client/loadgen.py"]
    subgraph SRV["3 server, mỗi lần chỉ chạy 1"]
        S1["eventloop_py312/server.py"]
        S2["threads_py313/server.py"]
        S3["virtual_java21/Server.java"]
    end
    LG -->|"TCP, mỗi request một connection"| SRV
    LG -->|"write_csv, một lần ở cuối"| CR[("data/real/*.csv")]
    CR -->|"trace_values: s, d_io, d_net thật"| SIM["scenarios/request_server_sim.py"]
    RM -->|"--mode sim: simulate_cell"| SIM
    SIM -->|"write_csv"| CS[("data/sim/*.csv")]
    CR --> AN["analysis/compare.py"]
    CS --> AN
    TH["analysis/theory.py"] --> AN
    AN --> REP["data/report/report.md + 9 PNG (7 metric, bảng b, bảng c)"]
```

Sơ đồ chi tiết hơn, gồm luồng CSV và topology 5 LP, nằm ở `docs/diagrams/architecture.md`.

`run_matrix` điều phối cả hai nhánh: nhánh thật (server + client) ghi `data/real`, nhánh sim ghi `data/sim` và
lấy service time từ trace thật. `compare` đọc cả hai, cộng thêm công thức lý thuyết, để xuất báo cáo.

### 1.4 Yêu cầu → file code đáp ứng

Nguồn yêu cầu: **Đề** = `docs/assignment/hk261_BKsyspeEvsim.pdf` (theo tóm tắt ở THEORY §9.5–9.6); **Brief GĐ2** = yêu
cầu giai đoạn 2 nhóm nhận (3 cơ chế, lưới, quy tắc code, mail giảng viên 19/11 và 23/11); **Quy ước nhóm** =
quyết định nhóm chốt trước khi xem kết quả. Bảng đối chiếu đầy đủ ở [flow.md §0](flow.md).

| Yêu cầu | Nguồn | File / hàm đáp ứng |
|---|---|---|
| Arrival event theo phân phối | Đề tr.3 | `ClientLP._schedule`, `ExpSampler` |
| Server có tham số | Đề tr.3 | `CPULP(c, service)`, `IOWaitLP(io)`, `SocketLP(net, read_on_cpu)` |
| Processing event (log khi xử lý) | Đề tr.3 | `CollectorLP._on_app_ack`, `SimMonitor.trace` |
| Event, LP + State, Simulation, Dispatcher | Đề tr.4 | `Event` (framework), các lớp `*State`, `create_request_server_sim`, `BkSysCoEventLoop` |
| LadderQueue / priority queue theo timestamp | Đề tr.5 | `PriorityQueue` → `LadderQueue` (framework); né lỗi bằng `bucket_width` |
| 5 thành phần bất đồng bộ | Đề tr.8, [T-9.5] | bảng ở §7.7 |
| Verification, validation, virtual time tách wall-clock | Đề tr.9, [T-9.6] | `tests/`, `compare.validation_table`, `run_request_server_sim` |
| Sáu mô hình hàng đợi đơn | Đề tr.2 | `analysis/theory.py` hiện có M/M/1, M/M/c, M/M/∞, M/D/1; **chưa có** M/M/1/K, M/M/n/n, M/M/c/K (§14) |
| 3 server, cùng giao thức, cùng CPU work | Brief GĐ2 | `servers/*`, `common/spec.py` (`burn`, `calibrate`, `reply_line`) |
| Client open loop, seed theo rep, CSV một lần | Brief GĐ2 | `client/loadgen.py` |
| Lưới mechanism × c × ρ × rep | Brief GĐ2, [T-3.1] | `common/spec.grid`, `experiments/config.json` |
| Sanity check S4/S5 | Brief GĐ2 | `experiments/run_matrix.sanity` |
| Bảng kiểm tra verification | Quy ước nhóm | `tests/test_sim.py`, `tests/test_matrix.py` (bảng §10) |
| Tiêu chí PASS validation, 5 rep, CI 95 % | Quy ước nhóm | `compare.PASS_REL`, `compare.validation_table` |

---

## 2. Cấu trúc thư mục

```
.
├── bkitevsim/                  framework của thầy, KHÔNG sửa
│   ├── core/                   Event, BkSysLogicalProcess(State), BkSysCoEventLoop, BkSysCoLogicalProcess
│   ├── queues/                 PriorityQueue (bọc LadderQueue), LadderQueue
│   └── dispatchers/            SequentialEventDispatcher, DistributedEventDispatcher (code mới không dùng)
├── scenarios/
│   ├── coroutine_network_sim.py   kịch bản mẫu của thầy (socket LP + app LP)
│   └── request_server_sim.py      simulator của nhóm: 5 LP, Socket (IS d_net) → đọc → IOWait (IS d_io) → CPU (c server FIFO)
├── common/
│   ├── spec.py                 giao thức, CSV_FIELDS, seed, lưới, burn/calibrate
│   ├── rng.py                  Sampler: Const, Exp, Empirical
│   └── records.py              Row, write_csv/read_csv, quantile, summarize, max_overlap
├── servers/
│   ├── eventloop_py312/server.py   cơ chế 1
│   ├── threads_py313/server.py     cơ chế 2
│   └── virtual_java21/Server.java  cơ chế 3 (chạy single-file, không cần build)
├── client/loadgen.py           client open loop, ghi CSV
├── experiments/
│   ├── config.json             tham số thí nghiệm
│   └── run_matrix.py           chạy lưới real hoặc sim, sanity
├── analysis/
│   ├── theory.py               công thức đóng (M/M/1, M/M/c, M/M/∞, M/D/1, tandem)
│   ├── stats.py                CI, batch means, initial data deletion, CI hiệu
│   └── compare.py              report.md (bảng a–c) + 9 hình (d); --transient, --evidence
├── tests/                      29 test (S1–S6)
├── docs/                       README.md (mục lục và thứ tự đọc), CODE_GUIDE.md (file này), flow.md, USER_MANUAL.md,
│                               CONSTANTS.md, RESULTS.md, BKITEVSIM_GUIDE.md,
│                               diagrams/ (architecture, class, sequence), assignment/ (đề PDF), design/ (thiết kế cũ, không dùng)
├── data/                       real/, sim/, report/, run_logs/ (sinh ra khi chạy; smoke ghi vào /tmp/spe_smoke)
├── apps/                       ví dụ của thầy, code mới không dùng
└── Makefile                    target của thầy + target của nhóm (test, smoke, scenario-request-server, real-matrix, sim-matrix, analysis)
```

---

## 3. Một request đi qua hệ thống thật

### 3.1 Sequence diagram

```mermaid
sequenceDiagram
    participant C as Client (loadgen)
    participant S as Server
    participant P as CPU unit (1 trong c)
    Note over C: t_send = now_ms()
    C->>S: connect + "req_id\n"
    Note over S: t_recv_server = now_ms() sau readline
    Note over S: t_io_end = t_recv_server + d_io (mốc theo lịch)
    S-->>S: chờ I/O d_io, không giữ CPU
    S->>P: xin một CPU unit (có thể phải xếp hàng)
    Note over P: t_cpu_start
    P-->>P: burn(n) khoảng 20 ms
    Note over P: t_cpu_end
    P->>S: xong CPU
    Note over S: t_reply = now_ms() lúc tạo dòng trả lời
    S->>C: "req_id t_recv t_io_end t_cpu_start t_cpu_end t_reply\n" rồi đóng
    Note over C: t_recv_client = now_ms()
```

Server gửi 5 mốc trong dòng trả lời. Client tự đo thêm `t_send` và `t_recv_client`, rồi ghi đủ 7 mốc vào CSV
(định dạng ở [Phụ lục A](#phụ-lục-a-contract-thí-nghiệm)).

### 3.2 Timeline và các metric [T-2.1]

Ví dụ một request chờ CPU 15 ms (số giả định cho dễ đọc, đơn vị ms):

```
t_send   t_recv_server              t_io_end     t_cpu_start      t_cpu_end  t_reply  t_recv_client
  0.0        0.4                      100.4         115.4            135.4    135.5       135.8
   |---------|--------------------------|-------------|----------------|--------|----------|
   connect   |<------- d_io = 100 ----->|<- w = 15 -->|<---- s = 20 -->|
             |<--------------------------- r_server = 135.1 -------------->|
   |<---------------------------------- r_client = 135.8 ------------------------------->|
```

| Metric | Công thức (code: `common/records.py`) |
|---|---|
| waiting time `w` | `t_cpu_start − t_io_end` |
| service time `s` | `t_cpu_end − t_cpu_start` |
| `r_server` | `t_reply − t_recv_server` ≈ d_io + w + s, theo [T-5.5] r = w + s (ở đây cộng thêm d_io) |
| `r_client` | `t_recv_client − t_send` = r_server + connect + network |

`t_io_end` là **mốc theo lịch** `t_recv + d_io`, không phải lúc thread thức dậy. Lý do: ở cơ chế 1 và 3,
coroutine hoặc virtual thread chỉ thức dậy khi có CPU rảnh. Nếu lấy "lúc thức dậy" thì thời gian chờ CPU bị
tính vào I/O và `w` ≈ 0 (chi tiết ở [Phụ lục A](#phụ-lục-a-contract-thí-nghiệm)).

---

## 4. Ba server (3 cơ chế)

Ba server có chung giao thức, chung tham số dòng lệnh (`--port --d-io-ms --s-cpu-ms --c`, thêm `--host` mặc
định `127.0.0.1`) và chung vòng `burn`. Mỗi server calibrate xong thì in `READY` ra stdout; log (giá trị
calibrate) ghi ra stderr.

### 4.1 Cơ chế 1: `servers/eventloop_py312/server.py`

```mermaid
flowchart TD
    A["main: server_args"] --> B{"args.c == 1 ?"}
    B -- "không" --> X["sys.exit: mechanism 1 is single-threaded"]
    B -- "có" --> C["calibrate(s_cpu_ms) rồi log n"]
    C --> D["asyncio.run(serve)"]
    D --> E["asyncio.start_server(handle, backlog=4096), in READY"]
    E --> F["handle (một coroutine mỗi connection)"]
    F --> G["await reader.readline, t_recv, t_io_end = t_recv + d_io"]
    G --> H["await asyncio.sleep tới t_io_end: nhường event loop"]
    H --> I["t_cpu_start, burn(n_burn): CHẶN event loop, t_cpu_end"]
    I --> J["writer.write(reply_line), await drain, close"]
```

- **I/O không giữ CPU**: `await asyncio.sleep(...)` trả quyền cho event loop, nên các coroutine khác chạy được.
- **c**: luôn bằng 1. Chỉ có một thread, nên CPU chỉ có một đơn vị; `main` thoát nếu `--c` khác 1.
- **Hàng chờ CPU**: không có hàng đợi tường minh. Các coroutine đã hết hạn `sleep` nằm trong ready queue của
  event loop và lần lượt chạy `burn()`.
- **Hệ quả**: khi đang `burn()`, event loop không accept hay đọc được connection mới. Thời gian chờ này nằm
  **trước** `t_recv_server`, tức ngoài `r_server`.
  - Từ R3, mô hình có bước này: `READ_ON_CPU["eventloop_py312"] = True`, bước đọc chờ đơn vị CPU rảnh trong
    hàng FIFO (§7.2).
  - Đo trên `data/real` (`docs/RESULTS.md` mục 8.3): asyncio đọc request mới **sau** mọi `burn` đang chờ, không
    theo FIFO. Đây là giới hạn đã biết của mô hình (§14.1).

### 4.2 Cơ chế 2: `servers/threads_py313/server.py`

```mermaid
flowchart TD
    A["main: server_args"] --> B{"gil_enabled() ?"}
    B -- "có" --> X["sys.exit: GIL is enabled"]
    B -- "không" --> C["calibrate rồi log n và c"]
    C --> D["pool = ThreadPoolExecutor(max_workers=c)"]
    D --> E["socket.create_server(backlog=4096), in READY"]
    E --> F["vòng lặp accept: mỗi connection một threading.Thread(handle)"]
    F --> G["handle: readline, t_recv, t_io_end"]
    G --> H["time.sleep tới t_io_end: chỉ chặn thread của connection này"]
    H --> I["pool.submit(cpu_stage).result(): chờ một trong c thread của pool"]
    I --> J["cpu_stage: t_cpu_start, burn, t_cpu_end"]
    J --> K["conn.sendall(reply_line) rồi đóng"]
```

- **I/O không giữ CPU**: `time.sleep` chạy trong thread riêng của connection, không phải thread của pool, nên
  không chiếm slot CPU nào.
- **c**: số worker của `ThreadPoolExecutor(max_workers=c, thread_name_prefix="cpu")`.
- **Hàng chờ CPU**: hàng đợi công việc bên trong `ThreadPoolExecutor`, FIFO.
- **Kiểm tra lúc khởi động**: `gil_enabled()` trả True nếu build không có `Py_GIL_DISABLED` hoặc
  `sys._is_gil_enabled()` là True; khi đó server thoát. Nhờ vậy c thread chạy song song thật.

### 4.3 Cơ chế 3: `servers/virtual_java21/Server.java`

```mermaid
flowchart TD
    A["main: đọc --port --c --d-io-ms --s-cpu-ms"] --> B{"property parallelism == c ?"}
    B -- "không" --> X["System.exit(2)"]
    B -- "có" --> C["calibrate: warm-up JIT 30 lần rồi đo"]
    C --> D["ServerSocket bind backlog 4096, newVirtualThreadPerTaskExecutor, in READY"]
    D --> E["accept: ex.submit(handle) tạo một virtual thread"]
    E --> F["handle: readLine, tRecv, tIoEnd"]
    F --> G["Thread.sleep(ms, ns): virtual thread rời carrier"]
    G --> H["mount lại khi có carrier rảnh, tCpuStart, burn, tCpuEnd"]
    H --> I["ghi dòng trả lời, flush, đóng socket"]
```

- **I/O không giữ CPU**: `Thread.sleep` làm virtual thread *unmount* khỏi carrier thread, nên carrier rảnh cho
  virtual thread khác.
- **c**: số carrier thread, đặt bằng `-Djdk.virtualThreadScheduler.parallelism=c`. `run_matrix` thêm
  `maxPoolSize=c` để scheduler không bù thêm carrier.
- **Hàng chờ CPU**: các virtual thread sẵn sàng chờ carrier trong scheduler của JDK. Không có semaphore.
- **Đọc request**: `in.readLine()` chạy trên virtual thread, nên cũng cần một carrier. Đo được `recv@busy` =
  0 %, tức không request nào được đọc khi cả c carrier đang `burn`. Trong mô hình: `READ_ON_CPU = True`.
- **Kiểm tra lúc khởi động**: thoát nếu thuộc tính `parallelism` không có hoặc khác `c`.

### 4.4 So sánh 3 server

| | Cơ chế 1 | Cơ chế 2 | Cơ chế 3 |
|---|---|---|---|
| Ngôn ngữ | Python 3.12 | Python 3.13t, `-X gil=0` | Java 21 |
| Đơn vị thực thi | coroutine | kernel thread (connection) + c thread (pool) | virtual thread trên c carrier |
| Chờ I/O | `await asyncio.sleep` | `time.sleep` trong thread connection | `Thread.sleep` (unmount) |
| Giới hạn c | chỉ có 1 thread | `ThreadPoolExecutor(max_workers=c)` | `parallelism=c`, `maxPoolSize=c` |
| Hàng chờ CPU | ready queue của event loop | work queue của pool (FIFO) | scheduler của virtual thread |
| Đọc request | trên loop thread (chờ nếu đang `burn`) | thread riêng của connection, đọc ngay | trên virtual thread, cần carrier |
| Trong mô hình (`READ_ON_CPU`) | `True` | `False` | `True` |
| Kiểm tra khi khởi động | `--c` phải bằng 1 | GIL phải tắt | `parallelism` phải bằng c |

### 4.5 `burn` và `calibrate`

- `burn(n)` (`common/spec.py`, cùng vòng trong `Server.java`): n bước LCG
  `x = (x * 1103515245 + 12345) & 0x7FFFFFFF`. Đây là CPU work thật.
- **Vì sao không dùng sleep**: sleep không tốn CPU, nên c request "ngủ 20 ms" cùng lúc không tranh CPU, và ta
  không đo được giới hạn c. Cũng không spin theo đồng hồ ("chạy tới khi đủ 20 ms"), vì cách đó luôn ra đúng
  20 ms dù đang bị tranh CPU, nên che mất tranh chấp. Với n cố định, tranh chấp CPU thể hiện ra ở `s`.
- `calibrate(s_cpu_ms, rounds=5)`: bắt đầu `n = 10_000`, nhân đôi tới khi một lượt `burn(n)` mất ≥ 0,2 s (vừa
  làm nóng core), rồi thu 5 lượt đo ≥ 0,2 s, lấy trung vị, trả `n·s_cpu/median`. Giá trị n được log ra stderr.
- Java: `calibrate` chạy trước 30 lượt `burn(2_000_000)` để **JIT warm-up**, bắt đầu `n = 1_000_000`, rồi làm
  như Python. Biến `static volatile long sink` cộng dồn kết quả để JIT không xóa vòng lặp.

---

## 5. Client (`client/loadgen.py`)

```mermaid
flowchart TD
    A["main: đọc tham số, tạo Cell"] --> B["asyncio.run(run_load)"]
    B --> C["tau = ExpSampler(1000/lam, stream_seed arrival rep)"]
    C --> D["offset += tau()"]
    D --> E{"offset >= horizon ?"}
    E -- "có" --> H["asyncio.wait(tasks, timeout=drain_s)"]
    E -- "không" --> F["await asyncio.sleep tới start + offset, đo lag"]
    F --> G["create_task(one_request)"]
    G --> D
    H --> I["cancel các task chưa xong, log sent, unfinished, lag"]
    I --> J["tạo rows: task chưa xong ghi nan"]
    J --> K["write_csv một lần"]
```

- **Open loop**: client gửi theo lịch Poisson, không chờ request trước xong. Nhờ vậy λ là biến điều khiển
  thật sự, kể cả khi server chậm [T-5.6].
- **Lịch tuyệt đối**: mốc gửi thứ k là `start + Σ tau` (`offset += tau()`), không phải "ngủ tau sau lần gửi
  trước". Nếu một lần bị trễ, các lần sau không bị trễ dồn.
- **Seed theo rep** [T-6.2], [T-6.3]: `ExpSampler(1000.0 / cell.lam, stream_seed("arrival", cell.rep))` sinh
  inter-arrival bằng biến đổi ngược. Simulator dùng **cùng** seed, nên cùng rep thì chuỗi thời điểm đến giống
  hệt.
- **Schedule lag**: `lag = loop.time() − target`, tức client gửi trễ bao nhiêu so với lịch. Nếu lag trung bình
  vượt `LAG_WARN_MS = 2.0` ms thì log ở mức WARNING: lúc đó chính client là bottleneck.
- **Drain và cancel**: sau `warmup_s + duration_s`, client chờ tối đa `drain_s` để nhận nốt trả lời. Task chưa
  xong bị `cancel()` và dòng của nó ghi `nan`. Request không bị bỏ đi, để `sanity` đếm được `lost`.
- `one_request`: ghi `t_send` ngay trước `asyncio.open_connection`; lỗi `OSError` hoặc `ValueError` (sai
  `req_id`, thiếu mốc) trả về 6 giá trị `nan` và log WARNING `req N failed: ...`.
- **Vì sao client là nơi duy nhất ghi CSV, và ghi một lần ở cuối**: ghi file trong lúc đo sẽ tốn CPU và I/O,
  làm sai chính đại lượng đang đo (monitoring overhead, [Phụ lục A](#phụ-lục-a-contract-thí-nghiệm)). Server không ghi đĩa.
- Tham số mặc định: `--rep 1 --port 9000 --warmup-s 10 --duration-s 60 --drain-s 10 --host 127.0.0.1`;
  `--out` mặc định `data/real/<cell>.csv`.

---

## 6. Thư viện dùng chung `common/`

### 6.1 Class diagram

```mermaid
classDiagram
    class Sampler {
        +float mean
        +__call__() float
    }
    class ConstSampler {
        +__init__(value)
    }
    class _SeededSampler {
        -Random _rng
        +u() float
        +__init__(seed)
    }
    class ExpSampler {
        +__init__(mean, seed)
    }
    class EmpiricalSampler {
        -list _values
        +__init__(values, seed)
    }
    class Cell {
        +str mechanism
        +int c
        +float lam
        +int rep
        +rho_offered(mu) float
        +csv_name() str
    }
    class Row {
        <<namedtuple>>
        mechanism, c, lam, rep, req_id
        t_send, t_recv_server, t_cpu_start
        t_cpu_end, t_reply, t_recv_client, t_io_end
    }
    Sampler <|-- ConstSampler
    Sampler <|-- _SeededSampler
    _SeededSampler <|-- ExpSampler
    _SeededSampler <|-- EmpiricalSampler
```

Mọi sampler là một callable: gọi `sampler()` ra một giá trị, `sampler.mean` là kỳ vọng. Lớp có seed giữ một
`random.Random` riêng, nên mỗi biến ngẫu nhiên có một dòng số riêng [T-6.3]. `Cell` là `frozen` dataclass (dùng
làm khóa được); `Row` là namedtuple, cột CSV `lambda` đổi tên thành `lam` vì `lambda` là từ khóa Python.

### 6.2 `spec.py`

| Tên | Làm gì | Vì sao cần | Ai gọi |
|---|---|---|---|
| `ROOT`, `CONFIG_PATH`, `DATA_DIR`, `CSV_FIELDS` | đường dẫn và schema CSV chung | một nguồn duy nhất cho mọi thành phần | tất cả |
| `now_ms()` | epoch ms từ `time.time_ns()` | cùng đồng hồ với Java `Instant.now()` | server Python, client |
| `reply_line(req_id, *stamps)` | tạo dòng trả lời, mỗi mốc `" %.3f"` | giao thức dễ parse ở mọi ngôn ngữ | server Python |
| `parse_reply(line)` | tách `(req_id, [mốc])` | đọc trả lời | client |
| `server_args(description)` | argparse `--port --d-io-ms --s-cpu-ms --c` (bắt buộc) và `--host` | không lặp code giữa 2 server Python | server Python |
| `stream_seed(stream, rep)` | `2·(16·rep + k) + 1`, k = 1 arrival, 2 service, 3 io, 4 net | seed lẻ, khác 0, cố định, mỗi dòng một seed [T-6.3]. Ví dụ rep 1: 35, 37, 39, 41 | client, sim, test |
| `load_config(path)` | đọc `experiments/config.json` | | run_matrix, compare, test |
| `mu_per_s(cfg)` | µ = 1000 / `s_cpu_ms` = 50 req/s | [T-2.1] | `lam_of`, compare |
| `lam_of(cfg, c, rho)` | λ = ρ·c·µ, làm tròn 6 chữ số | [T-7.5] | `grid`, sim |
| `Cell.rho_offered(mu)` | λ / (c·µ) | | compare |
| `Cell.csv_name()` | `{mech}_c{c}_l{lam:g}_r{rep}.csv` | tên file chứa đủ thông tin ô | mọi nơi ghi/đọc CSV |
| `grid(cfg)` | duyệt mechanism × c × ρ × rep | full factorial [T-3.1] | run_matrix, test |
| `burn(n)`, `calibrate(s_cpu_ms, rounds=5)` | CPU work và hiệu chỉnh (§4.5) | | server Python |

### 6.3 `rng.py`

- `ConstSampler(value)`: luôn trả `value`. Dùng cho mô hình tất định (D trong Kendall [T-5.1]) và
  verification bằng deterministic model [T-10.1].
- `_SeededSampler(seed)`: từ chối seed chẵn hoặc 0 (`ValueError`). `u()` = `1.0 − random()` thuộc (0, 1] nên
  `log(u)` luôn hữu hạn.
- `ExpSampler(mean, seed)`: `−mean·ln(u)`, biến đổi ngược của phân phối mũ [T-6.1], [T-6.2].
- `EmpiricalSampler(values, seed)`: phân phối thực nghiệm của trace. Với n giá trị đã sắp, mỗi giá trị xác suất
  1/n, phần tử đầu tiên có CDF k/n ≥ u là chỉ số `ceil(u·n) − 1` (biến đổi ngược rời rạc [T-6.2]). Mỗi lần gọi
  là O(1); sắp xếp một lần lúc tạo là O(n log n).

### 6.4 `records.py`

- `write_csv(path, rows)`: ghi header và mọi dòng một lần; mốc thời gian định dạng `.3f`, λ định dạng `:g`.
- `read_csv(path)`: đọc dạng generator (stream), chuyển kiểu; ô `nan` đọc thành `float("nan")`.
- `quantile(values, alpha)`: phần tử thứ `[(n−1)·α + 1]` của dãy đã sắp, làm tròn tới số nguyên gần nhất,
  đúng nửa thì lấy số nhỏ hơn [T-10.5] (Jain tr.194). Code tính `k = ceil((n−1)α + 0.5 − 1e-9)` (chính là làm
  tròn nửa xuống của `(n−1)α + 1`; `1e-9` chống sai số float). Dãy rỗng trả `nan`. O(n log n) do sắp xếp.
- `summarize(rows, warmup_ms, duration_ms, t0=None)`: **một lượt** qua dữ liệu.
  - Cửa sổ đo `[lo, hi)` với `lo = t0 + warmup`, `hi = lo + duration`, `t0` mặc định là `t_send` của dòng
    đầu tiên.
  - Metric từng request (r, w, s, p95) chỉ lấy request **đã xong** có `t_send` trong cửa sổ.
  - `throughput` = số request đó / độ dài cửa sổ (giây) [T-4.3].
  - `n_mean` = diện tích "số request trong server theo thời gian" / độ dài cửa sổ. Mỗi request đóng góp đoạn
    `[t_recv_server, t_reply)` cắt vào cửa sổ; request chưa xong tính tới `hi`. Đây là trung bình theo thời
    gian [T-10.4], dùng kiểm tra Little E[n] = λ E[r] [T-5.2].
  - `utilization` = tổng đoạn `[t_cpu_start, t_cpu_end)` cắt vào cửa sổ / (c · độ dài cửa sổ), dùng kiểm tra
    utilization law U = X·S [T-8.4].
  - Độ phức tạp: O(n) cho lượt duyệt, cộng O(k log k) cho p95 (k request trong cửa sổ).
- `max_overlap(intervals)`: số khoảng `[start, end)` mở đồng thời lớn nhất. Thuật toán quét (sweep): tạo
  điểm `(start, +1)` và `(end, −1)`, sắp xếp, cộng dồn bằng `accumulate`, lấy max. Khi trùng thời điểm, `−1`
  đứng trước `+1`, nên khoảng kết thúc tại t không tính là chồng với khoảng bắt đầu tại t. O(n log n).
  Dùng trong `sanity` để kiểm tra không bao giờ có quá c CPU stage chạy cùng lúc.

---

## 7. Simulator (`scenarios/request_server_sim.py`)

Đây là phần quan trọng nhất. Simulator là **event-oriented DES** [T-9.2], [T-9.3]: không có bước thời gian cố
định; đồng hồ nhảy tới event kế tiếp. Đơn vị thời gian là ms.

### 7.1 Class diagram

```mermaid
classDiagram
    class BkSysLogicalProcess {
        <<abstract>>
        +int lp_id
        +float local_virt_time
        +BkSysLogicalProcessState state
        -dict _event_handlers
        +register_handler(event_type, handler)
        +send_event(event)
        +handle_event(event)
    }
    class BkSysCoLogicalProcess {
        <<framework>>
        -BkSysCoEventLoop _event_loop
        +set_event_loop(loop)
        +send_event(event)
        +wait_until(target_time)
        +coroutine_run()
    }
    class RequestServerLP {
        +SimMonitor monitor
        +int next_lp
        +handle_event(event)
        +emit(receiver, etype, ts, job)
        +start()
        +coroutine_run()
    }
    class ClientLP {
        +Sampler arrival
        +float arrival_end
        +start()
        -_schedule(now)
        -_on_arrival(event)
    }
    class SocketLP {
        +Sampler net
        +ReqEventType done_type
        -_on_network_data(event)
        -_on_net_done(event)
    }
    class IOWaitLP {
        +Sampler io
        -_on_read_done(event)
        -_on_io_done(event)
    }
    class CPULP {
        +int c
        +Sampler service
        -_offer(kind, job, now)
        -_serve(kind, job, now)
        -_on_read_request(event)
        -_on_app_data(event)
        -_on_cpu_done(event)
    }
    class CollectorLP {
        -_on_app_ack(event)
    }
    class BkSysLogicalProcessState {
        <<framework>>
        +float timestamp
        +dict data
    }
    class ClientState {
        +list jobs
    }
    class SocketState {
        +int in_net
    }
    class IOWaitState {
        +int in_io
    }
    class CPUState {
        +int busy
        +int max_busy
        +deque queue
    }
    class CollectorState {
        +int done
    }
    class Job {
        +int req_id
        +float t_arrive
        +float t_recv
        +float t_io_end
        +float t_cpu_start
        +float t_cpu_end
        +float t_reply
    }
    class SimMonitor {
        +float end_time
        +float last_ts
        +int order_violations
        +int handler_errors
        +int dropped_after_end
        +list trace
    }
    class ReqEventType {
        <<enumeration>>
        ARRIVAL
        NETWORK_DATA
        NET_DONE
        READ_REQUEST
        READ_DONE
        IO_DONE
        APP_DATA
        CPU_DONE
        APP_ACK
    }
    class BkSysCoEventLoop {
        <<framework>>
        +float end_time
        +current_time
        +register_lp(lp)
        +schedule_event(event)
        +run()
    }
    class PriorityQueue {
        <<framework>>
        +push(item, priority)
        +pop()
        +peek_priority()
    }
    class LadderQueue {
        <<framework>>
        +float bucket_width
        +int num_buckets
        +push(item)
        +pop()
    }
    BkSysLogicalProcess <|-- BkSysCoLogicalProcess
    BkSysCoLogicalProcess <|-- RequestServerLP
    RequestServerLP <|-- ClientLP
    RequestServerLP <|-- SocketLP
    RequestServerLP <|-- IOWaitLP
    RequestServerLP <|-- CPULP
    RequestServerLP <|-- CollectorLP
    BkSysLogicalProcessState <|-- ClientState
    BkSysLogicalProcessState <|-- SocketState
    BkSysLogicalProcessState <|-- IOWaitState
    BkSysLogicalProcessState <|-- CPUState
    BkSysLogicalProcessState <|-- CollectorState
    RequestServerLP --> SimMonitor : dùng chung một monitor
    ClientState o-- Job
    BkSysCoEventLoop o-- RequestServerLP : register_lp
    BkSysCoEventLoop *-- PriorityQueue : _event_queue
    PriorityQueue *-- LadderQueue : bọc cho Event
```

`RequestServerLP` gom phần chung của 5 LP: tra bảng handler, kiểm tra anti-bugging, gửi event có chặn
`end_time`. Mỗi LP con chỉ đăng ký handler và giữ State riêng. `BkSysCoEventLoop` giữ hàng đợi event là một
`PriorityQueue`; với đối tượng `Event`, `PriorityQueue` dùng `LadderQueue` bên trong.

### 7.2 Mạng hàng đợi tandem

```mermaid
flowchart LR
    SRC(("ClientLP: Poisson, tốc độ lam")) --> NET["SocketLP: nút IS, delay d_net"]
    NET -->|"threads: đọc ngay"| IS["IOWaitLP: nút IS, delay d_io, T-7.3"]
    NET -->|"eventloop, Java: READ (0 CPU time)"| Q[["CPUState.queue: một hàng FIFO cho READ và BURN"]]
    Q -->|"READ đi qua khi có đơn vị rảnh"| IS
    IS -->|"BURN"| Q
    Q --> CPU["c đơn vị CPU, service s, T-7.5"]
    CPU --> SINK(("CollectorLP"))
```

- **Nút IS** (infinite server): mọi request bị trễ độc lập, không ai phải chờ ai [T-7.3].
  - `SocketLP` là trễ mạng `d_net`, ứng với Socket LP của kịch bản mẫu và bước 1 của spec.
  - `IOWaitLP` là chờ I/O `d_io`, giống I/O không giữ CPU ở hệ thật.
- **Bước đọc** (R3):
  - Ở eventloop và Java (`READ_ON_CPU = True`), việc đọc dòng request cần chính đơn vị CPU (loop thread hoặc carrier). Vì vậy request xếp vào cùng hàng FIFO với các `burn`, chờ tới khi có đơn vị rảnh, rồi đi qua với **thời gian phục vụ 0**.
  - Ở threads, mỗi connection có thread riêng nên đọc ngay.

  Cơ sở số đo: `recv@busy` = 0 % ở 16/16 ô eventloop và Java; threads cũng mất khoảng 1 ms mà không dùng chung CPU, nên khoảng 1 ms đó nằm trong `d_net` (`docs/flow.md` R3).
- **Nút CPU** có c server chung một hàng FIFO. Nếu service có phân phối mũ và không có READ, nút này là M/M/c [T-7.5].
- **Giả định ngoài slide** (THEORY §12.5): coi luồng ra khỏi nút IS vẫn là luồng Poisson để cộng `d_io` vào kết quả M/M/c.

### 7.3 Chuỗi event của một request

```mermaid
sequenceDiagram
    participant CL as ClientLP (1)
    participant SO as SocketLP (2)
    participant IO as IOWaitLP (3)
    participant CPU as CPULP (4)
    participant CO as CollectorLP (5)
    Note over CL: start(): _schedule(0) đặt ARRIVAL đầu tiên
    CL->>CL: ARRIVAL t (Job.t_arrive = t_send)
    CL->>SO: NETWORK_DATA t (rồi _schedule ARRIVAL kế tiếp)
    Note over SO: in_net += 1
    SO->>SO: NET_DONE t + d_net
    Note over SO: in_net -= 1
    alt eventloop, Java (READ_ON_CPU = True)
        SO->>CPU: READ_REQUEST
        Note over CPU: _offer(READ): có đơn vị rảnh thì đi qua ngay, nếu không thì vào deque và chờ tới khi có CPU_DONE
        CPU->>IO: READ_DONE (0 CPU time)
    else threads (READ_ON_CPU = False)
        SO->>IO: READ_DONE
    end
    Note over IO: t_recv = thời điểm READ_DONE, in_io += 1
    IO->>IO: IO_DONE t_recv + d_io
    Note over IO: in_io -= 1
    IO->>CPU: APP_DATA
    Note over CPU: t_io_end; _offer(BURN): busy nhỏ hơn c thì _serve, nếu không thì vào deque
    CPU->>CPU: CPU_DONE t_cpu_start + s
    Note over CPU: t_cpu_end, busy -= 1; lấy deque theo FIFO, READ đi qua ngay, dừng khi một BURN chiếm đơn vị
    CPU->>CO: APP_ACK
    Note over CO: t_reply, done += 1
```

- Mỗi handler là O(1), và không có coroutine hay Future riêng cho từng request.
- Chuyển giữa các LP không cộng thêm thời gian. Thời gian chỉ tăng ở `net()`, `io()` và `service()`, cùng thời gian chờ trong deque.
- Ví dụ có số, với request phải chờ được đọc, nằm ở `docs/diagrams/sequence.md` mục 2. Ví dụ đó chính là ca của `TestReadStep.test_hand_computed_c1`.

**Ví dụ số:** `run_request_server_demo` chạy 3 request, mỗi 30 ms một request (`ConstSampler(30.0)`), `d_io` = 100, `s` = 20, c = 1, `arrival_end` = 100, `end_time` = 300. Demo dùng mặc định `net` = 0 và `read_on_cpu = False`, nên `NET_DONE` và `READ_DONE` xảy ra cùng thời điểm với `NETWORK_DATA`. Trace:

| req | ARRIVAL / NETWORK_DATA / NET_DONE / READ_DONE (= t_recv) | IO_DONE / APP_DATA (= t_io_end) | t_cpu_start | CPU_DONE / APP_ACK (= t_reply) | w | r |
|---|---|---|---|---|---|---|
| 0 | 30 | 130 | 130 | 150 | 0 | 120 |
| 1 | 60 | 160 | 160 | 180 | 0 | 120 |
| 2 | 90 | 190 | 190 | 210 | 0 | 120 |

Ba request cách nhau 30 ms > s = 20 ms nên không ai phải chờ CPU: w = 0 và r = d_io + s = 120 đúng tuyệt đối.
Lần đến thứ 4 sẽ ở t = 120 ≥ `arrival_end`, nên `_schedule` không tạo thêm job.

### 7.4 State diagram của `CPULP`

```mermaid
stateDiagram-v2
    state "Rảnh: busy = 0" as Idle
    state "Bận một phần: busy nhỏ hơn c" as Partial
    state "Đầy: busy = c, queue rỗng" as Full
    state "Đầy và có hàng chờ: busy = c, queue có (READ hoặc BURN, job)" as Queued
    [*] --> Idle
    Idle --> Idle : READ_REQUEST, READ đi qua ngay
    Partial --> Partial : READ_REQUEST, READ đi qua ngay
    Idle --> Partial : APP_DATA (BURN), c lớn hơn 1
    Idle --> Full : APP_DATA (BURN), c = 1
    Partial --> Partial : APP_DATA hoặc CPU_DONE
    Partial --> Full : APP_DATA làm busy = c
    Partial --> Idle : CPU_DONE làm busy = 0
    Full --> Queued : APP_DATA hoặc READ_REQUEST, append vào queue
    Full --> Partial : CPU_DONE, queue rỗng
    Queued --> Queued : append, hoặc CPU_DONE lấy tiếp tới khi một BURN chiếm đơn vị
    Queued --> Full : CPU_DONE, phần tử cuối là BURN
    Queued --> Partial : CPU_DONE, chỉ còn READ trong queue, c lớn hơn 1
    Queued --> Idle : CPU_DONE, chỉ còn READ trong queue, c = 1
```

- **Bất biến:** `busy ≤ c`, và queue chỉ có phần tử khi `busy = c`. Có bất biến này vì READ không bao giờ giữ đơn vị CPU.
- **Cách lấy queue:** `_on_cpu_done` giảm `busy`, rồi lấy queue theo FIFO (`while queue and busy < c`). Mỗi READ đi qua ngay và gửi `READ_DONE`. Vòng dừng khi một BURN làm `busy` quay lại c ngay tại cùng timestamp, hoặc khi queue rỗng.
- **`max_busy`** chỉ đếm BURN; `check_run` kiểm `max_busy ≤ c`.

### 7.5 Vòng lặp `BkSysCoEventLoop._run_async` và cách simulator dựa vào nó

```mermaid
flowchart TD
    A["run(): asyncio.run(_run_async)"] --> B["_create_lp_tasks: mỗi LP một asyncio.Task chạy coroutine_run"]
    B --> C["await asyncio.sleep(0): các LP chạy start() rồi wait_until(end_time)"]
    C --> D["đánh dấu TERMINATED cho task đã xong"]
    D --> E["_process_events_at_current_time: pop mọi event có timestamp không vượt đồng hồ, gọi handle_event"]
    E --> F{"có event được xử lý ?"}
    F -- "có" --> G["3 lần asyncio.sleep(0)"]
    G --> D
    F -- "không" --> H{"còn LP ở trạng thái READY ?"}
    H -- "có" --> G
    H -- "không" --> I["_advance_time_to_next_event: nhảy tới min của event kế tiếp và time waiter"]
    I --> J{"nhảy được ?"}
    J -- "có" --> G
    J -- "không" --> K["thoát vòng, rồi finally: cancel task còn sót, ghi wall_time"]
```

Simulator dùng vòng này như sau:

- `coroutine_run` của mỗi LP chỉ làm hai việc: `start()` (chỉ `ClientLP` đặt ARRIVAL đầu tiên) rồi
  `await self.wait_until(self.monitor.end_time)`. LP đăng ký một *time waiter* tại `end_time` và ngủ.
- Mọi công việc diễn ra trong `handle_event`, được vòng gọi ở `_process_events_at_current_time`.
- Khi không còn event trước `end_time`, `_advance_time_to_next_event` nhảy tới time waiter `end_time` và resolve
  Future của 5 LP; coroutine kết thúc; vòng kế tiếp không còn gì để làm nên thoát.
- Sau đó `run_request_server_sim` assert `event_loop.current_time == end_time`.

**Thời gian ảo tách khỏi wall-clock** (Đề tr.9, [T-9.6]): mọi thời điểm là timestamp của event; không có
`sleep` thật nào, `asyncio.sleep(0)` chỉ nhường quyền chạy. Một ô 80 giây ảo chạy xong trong vài giây thật (tốc độ
đo được 1 150–1 270 request/s, `docs/CONSTANTS.md`; cả lưới 140 ô sim mất khoảng 11 phút). Ngược lại, server thật
chạy theo wall-clock. `scenarios/request_server_sim.py` không import `time` hay `asyncio`.

### 7.6 So sánh với `scenarios/coroutine_network_sim.py` của thầy

| Ý tưởng | Kịch bản mẫu | `request_server_sim.py` |
|---|---|---|
| Enum loại event | `SocketEventType`: NETWORK_DATA, APP_DATA, APP_ACK | `ReqEventType`: giữ 3 tên đó, thêm ARRIVAL, NET_DONE, READ_REQUEST, READ_DONE, IO_DONE, CPU_DONE |
| State | `SocketState`, `AppState` kế thừa `BkSysLogicalProcessState` | giữ phong cách: `ClientState`, `SocketState`, `IOWaitState`, `CPUState`, `CollectorState` |
| Lớp LP | `BkSysCoSocketLP`, `BkSysCoAppLP` kế thừa `BkSysCoLogicalProcess` | giữ: 5 LP qua lớp cha chung `RequestServerLP`; `SocketLP` nhận `NETWORK_DATA` như Socket LP mẫu |
| Phân phối event | `if/elif` theo `event_type` trong `handle_event` | bảng `register_handler` → `_event_handlers[...]`, O(1), thêm anti-bugging |
| `coroutine_run` | vòng `while` gọi `advance_time(0.1)` định kỳ (polling) | `start()` rồi một lần `wait_until(end_time)`, không polling |
| Lần đến | danh sách cố định `add_arrival(...)` lập lịch trước | Poisson sinh dần: mỗi ARRIVAL đặt ARRIVAL kế tiếp |
| Trễ giữa LP | cộng `_lookahead = 0.001` mỗi lần chuyển | 0; trễ chỉ đến từ `net()` (SocketLP), `io()`, `service()` và chờ trong deque |
| Buffer | `max_buffer_size = 10`, đầy thì drop | `deque` không giới hạn (buffer vô hạn, khớp M/M/c), không drop |
| Bước xử lý | socket → app → ack | socket (d_net) → đọc (chờ CPU ở eventloop, Java) → I/O (IS) → CPU c server → ack |
| Ghi thời gian | log text | `Job` ghi `t_arrive`, `t_recv`, `t_io_end`, `t_cpu_start`, `t_cpu_end`, `t_reply` [T-9.4] |
| Hàm tạo / demo | `create_bksys_network_sim` (`bucket_width=0.001`), `run_network_demo` | `create_request_server_sim` (`bucket_width` tính từ `end_time`), `run_request_server_demo` |

### 7.7 Năm thành phần bất đồng bộ (Đề tr.8, [T-9.5])

| Thành phần | Trong framework | Trong code nhóm |
|---|---|---|
| Event queue | `PriorityQueue` → `LadderQueue`, sắp theo (timestamp, thứ tự push) | mọi `emit` → `send_event` → `schedule_event` |
| Asynchronous task scheduler | mỗi LP một `asyncio.Task` (`_create_lp_tasks`); `_run_async` nhường bằng `asyncio.sleep(0)` | 5 task, mỗi task một `coroutine_run` |
| Completion notification | `BkSysFuture` trong `wait_until_time` / `wait_for_event` | `wait_until(end_time)` của mỗi LP |
| Synchronization & causality | chỉ pop event có timestamp ≤ đồng hồ; `_advance_time_to_next_event` | thêm `order_violations` trong `handle_event` |
| Task lifecycle | `register_lp`, `BkSysCoLPStatus`, cancel task còn sót trong `finally` | LP kết thúc khi `wait_until(end_time)` trả về |

Ở mức request, sim **không có** timeout, cancel hay communication failure. Đây là quyết định của nhóm (28/11/2026):
hệ thật có `lost = 0` ở 140/140 ô, và mức chi tiết của mô hình được chọn theo hành vi thật cần tái hiện (Jain §2.1,
tr.22). Outcome "cannot do" (pe3 s.9) được báo bằng số đo `lost` của hệ thật.

### 7.8 LadderQueue quay vòng

`LadderQueue._get_bucket_index` tính `int(timestamp / bucket_width) % num_buckets` với `num_buckets = 1024`, và
`pop` luôn lấy bucket có **chỉ số** nhỏ nhất. Nếu timestamp ≥ 1024 · `bucket_width`, chỉ số quay vòng về số nhỏ,
nên event muộn bị pop **trước** event sớm hơn. Ví dụ với `bucket_width = 1` (mặc định): event ts = 1030 vào
bucket 6, bị pop trước event ts = 500 ở bucket 500.

Cách né (không sửa framework):

1. `create_request_server_sim` đặt `bucket_width = end_time · 1.1 / 1024` (hằng `LADDER_BUCKETS = 1024`) và
   `assert` điều kiện. Khi đó chỉ số lớn nhất là `int(1024 / 1.1)` = 930 < 1024, còn dư 10 %.
2. `emit` bỏ mọi event có timestamp > `end_time` (đếm vào `dropped_after_end`), nên không event nào chạm ngưỡng
   quay vòng.

Test `test_ladder_guard_and_jobs_left` kiểm tra assert báo lỗi khi cố dùng `bucket_width = 1.0` với
`end_time = 5000`.

### 7.9 Anti-bugging trong `check_run` [T-10.1]

Sau mỗi lần chạy, `check_run` assert:

- `generated − done == inside`, với `inside = in_net + in_io + busy + len(queue)`. Đây đúng là ví dụ "jobs left =
  generated − serviced" của slide. `queue` có thể chứa cả READ lẫn BURN. Event bị bỏ vì quá `end_time` vẫn để
  job nằm trong `in_net`, `in_io` hoặc `busy`, nên đẳng thức vẫn đúng.
- `order_violations == 0`: timestamp không bao giờ giảm.
- `handler_errors == 0`: framework chỉ `logger.error` rồi nuốt exception trong `handle_event`, nên
  `RequestServerLP.handle_event` tự đếm rồi raise lại.
- `max_busy ≤ c`.

`check_run` trả về dict `checks` (in ra ở demo và log của `simulate_cell`).

### 7.10 Simulator lấy service time từ trace thật (trace-driven)

`make_sampler(kind, cell, cfg, metric, real_dir)` dùng bảng `SAMPLED`, ánh xạ metric → (khóa giá trị trung bình trong config, dòng seed):

| metric | kind lấy từ | trung bình dự phòng | dòng seed | giá trị trace |
|---|---|---|---|---|
| `"s"` | `cfg["sim_service"]` | `s_cpu_ms` | `service` | `t_cpu_end − t_cpu_start` |
| `"io"` | `cfg["sim_io"]` | `d_io_ms` | `io` | `t_io_end − t_recv_server` |
| `"net"` | `cfg["sim_net"]` | `d_net_ms` (1,0) | `net` | `t_recv_server − t_send`, chỉ lấy request mà trong `[t_send, t_recv_server]` có ít hơn c lần `burn` đang chạy (đếm bằng `bisect`), tức không phải chờ CPU |

- `"exp"`: `ExpSampler(mean, seed)`. `"const"`: `ConstSampler(mean)`.
- `"empirical"`: `trace_values(real_dir, mechanism, c, lam_of(cfg, c, min(rho_offered_levels)), metric)` đọc mọi file `<real_dir>/{mech}_c{c}_l{lam}_r*.csv` ở **λ nhỏ nhất** cùng cơ chế và c, rồi tạo `EmpiricalSampler`.
  - `real_dir` là thư mục `real/` cạnh thư mục đầu ra của sim, nên `--data /tmp/spe_smoke` lấy trace của chính lần smoke đó.
  - Nếu không có trace thì log WARNING và dùng `ConstSampler`.
- `trace_values` có `lru_cache`, nên mỗi trace chỉ đọc một lần.
- Lấy trace ở λ nhỏ nhất vì lúc đó gần như không có tranh chấp, nên đo được giá trị "thuần".
- Giới hạn đã biết: `s` ở λ nhỏ nhất có thể lớn hơn `s` ở tải cao (Java: 20,9 so với 20,1 ms), làm tải của sim ở ρ = 0,9 cao hơn thật (`docs/RESULTS.md` mục 8.3).

`simulate_cell(cell, cfg, out_dir)` ghép mọi thứ (`real_dir = out_dir/../real`):
- dòng arrival giống client thật;
- `arrival_end = (warmup_s + duration_s)·1000`, `end_time = arrival_end + drain_s·1000`;
- `net`, `io`, `s` từ `make_sampler`; `read_on_cpu = READ_ON_CPU[cell.mechanism]`;
- `job_rows` ghi CSV cùng schema: `t_send = t_arrive`, `t_recv_server = t_recv` (lúc đọc xong), `t_recv_client = t_reply`. Chiều trả lời coi là 0 ms; đo được 0,18–0,26 ms.

---

## 8. Chạy thí nghiệm (`experiments/run_matrix.py`, `config.json`)

### 8.1 Luồng chạy

```mermaid
flowchart TD
    A["main: đọc tham số, load_config"] --> B["ghi đè reps nếu có --reps, rho_offered_levels nếu có --rho-offered"]
    B --> C["cells = grid(cfg) lọc theo --only, c trong (--c hoặc c_default), bỏ file đã có trừ khi --force"]
    C --> D["in số ô và ước lượng thời gian, WARNING nếu c + 1 vượt physical_cores"]
    D --> E{"--estimate ?"}
    E -- "có" --> Z["dừng"]
    E -- "không" --> F{"--mode"}
    F -- "sim" --> S["simulate_cell(cell, cfg, out_dir)"]
    F -- "real" --> R1["run_real_cell: Popen(server_cmd), stderr vào logs/*.server.log"]
    R1 --> R2{"đọc stdout thấy READY ?"}
    R2 -- "không" --> RX["RuntimeError: server exited before READY"]
    R2 -- "có" --> R3["subprocess.run(client_cmd, check=True)"]
    R3 --> R4["finally: srv.terminate, wait(timeout=10)"]
    R4 --> R5["sanity(file, cfg)"]
```

Mỗi ô thật dùng **một server mới** để các ô không ảnh hưởng nhau. `server_cmd` dựng lệnh theo cơ chế (Java
thêm `-Djdk.virtualThreadScheduler.parallelism=c` và `maxPoolSize=c`); `client_cmd` thêm `taskset -c
<client_cpu>` nếu `client_cpu` khác `null`.

### 8.2 Lưới thí nghiệm

- Lưới full factorial [T-3.1]: mechanism × c × ρ × rep, với λ = ρ·c·µ, µ = 1000 / `s_cpu_ms` = 50 req/s.
- Cơ chế 1 chỉ có c = 1 (`config.json`: `"eventloop_py312": [1]`). Lý do: một thread thì chỉ có một CPU unit,
  nên c > 1 không có nghĩa (điểm dừng 6.1).
- Lưới thiết kế (`mechanisms` trong `config.json`, `spec.grid`): (1 + 4 + 4 mức c) × 4 mức ρ = 36 ô mỗi rep;
  `test_grid_matches_prompt` giữ con số này.
- Lần chạy mặc định chỉ lấy `c_default = [1, 2, 4]` (28 ô mỗi rep). c = 8 chạy riêng bằng `--c 8` sau khi xong
  c = 1, 2, 4. Máy đo có `physical_cores = 6` (Phụ lục B), mà c = 8 cần 9 core (server + client), nên kết quả
  c = 8 được đánh dấu `⚠hw`, ghi là "giới hạn phần cứng" và không dùng làm bằng chứng validation.

| c | ρ = 0,2 | 0,5 | 0,8 | 0,9 |
|---|---|---|---|---|
| 1 | λ = 10 | 25 | 40 | 45 |
| 2 | 20 | 50 | 80 | 90 |
| 4 | 40 | 100 | 160 | 180 |
| 8 | 80 | 200 | 320 | 360 |

Tham số dòng lệnh:

| Tham số | Ý nghĩa |
|---|---|
| `--mode real\|sim` | bắt buộc: chạy hệ thật hay mô phỏng |
| `--only <mech> ...` | chỉ chạy các cơ chế này |
| `--c <c> ...` | chỉ chạy các mức c này (mặc định `c_default`) |
| `--rho-offered <x> ...` | thay `rho_offered_levels` |
| `--reps N` | thay `reps` |
| `--force` | ghi đè CSV đã có (mặc định bỏ qua, nên chạy lại được sau khi ngắt) |
| `--estimate` | chỉ in ước lượng thời gian rồi dừng |
| `--config`, `--data` | file config khác; thư mục gốc dữ liệu (mặc định `data/`) |

Ước lượng thời gian:
- mỗi ô thật tốn `SERVER_START_S (8) + warmup_s + duration_s + 1` giây;
- mỗi ô sim tốn `lam · run_s / SIM_JOBS_PER_S (8000)` giây.

Tốc độ sim đo được trên máy này chỉ 1 150–1 270 job/s, nên ước lượng sim thấp khoảng 6,5 lần. Nhóm quyết định giữ giá trị 8 000 (`docs/CONSTANTS.md`).

### 8.3 Dòng `sanity`

`sanity(path, cfg)` là anti-bugging cho mỗi lần chạy thật [T-10.1]:

| Trường | Ý nghĩa | Giá trị đúng |
|---|---|---|
| `lost` | số request không có `t_recv_client` (lỗi hoặc không kịp trả lời trong `drain_s`) | 0 |
| `disorder` | số request có 7 mốc không tăng dần (cho phép lệch 0,002 ms do làm tròn) | 0 |
| `s_mean` | service time trung bình đo được | trong khoảng ±10 % của `s_cpu_ms`, tức 18–22 ms |
| `max_cpu_overlap` | số CPU stage chạy cùng lúc lớn nhất (`max_overlap`) | ≤ c |
| `capacity_per_s` | `c · 1000 / s_mean`, công suất thật suy ra | ≈ c · 50 |

Dòng in ở mức WARNING khi một trong các điều kiện sau đúng: `lost > 0`, `disorder > 0`,
`max_cpu_overlap > c`, hoặc `|s_mean / s_cpu_ms − 1| > 0,1`. Ngược lại in ở mức INFO.

### 8.4 Các thư mục dữ liệu

| Thư mục | Sinh bởi | Dùng để |
|---|---|---|
| `/tmp/spe_smoke/` | `make smoke` | 1 ô ngắn mỗi cơ chế (ρ = 0,2) + sim + phân tích; kiểm tra hệ đo, không đụng `data/` |
| `data/real/` | `make real-matrix` | số đo chính thức; cũng là nguồn trace của simulator |
| `data/sim/` | `make sim-matrix` | kết quả mô phỏng chính thức |
| `data/report/` | `make analysis` | `report.md` (hình nhúng ở phần (d)), 9 file `*.png` |
| `data/run_logs/` | lệnh `nohup ... > file` (không do code tạo) | log chạy lưới; `--evidence` đọc `real_all.log` |

- Không có bước pilot riêng: chạy thẳng lưới với `warmup_s = 10`, rồi kiểm transient trên `data/real` [T-10.3].
- Kết quả kiểm (`--evidence`, `docs/CONSTANTS.md`): 25/28 ô có knee ≤ 4,7 s. 3 ô tải nặng có knee 19–22 s; phân tích lại với cửa sổ [22, 70) chỉ đổi 1/112 dòng bảng (b) (`docs/RESULTS.md` mục 8.4).
- `make analysis` chỉ đọc `data/real` và `data/sim`; smoke không vào báo cáo.

---

## 9. Phân tích (`analysis/`)

### 9.1 `theory.py`

Mọi hàm trả dict `{rho_offered, utilization, n, n_q, r, w}` (kỳ vọng E[n], E[n_q], E[r], E[w]). Đơn vị tùy ý,
miễn λ, µ và thời gian cùng đơn vị (simulator và compare dùng "mỗi ms").

| Hàm | Mô hình | THEORY |
|---|---|---|
| `_stable(lam, c, mu)` | ρ = λ/(cµ), báo lỗi nếu ρ ≥ 1 | [T-5.5], §12.1 |
| `mm1(lam, mu)` | M/M/1: E[r] = (1/µ)/(1−ρ), E[w] = ρ(1/µ)/(1−ρ) | [T-7.1] |
| `erlang_c(c, lam, mu)` | C = P(cả c server bận) | [T-7.5] |
| `mmc(lam, mu, c)` | M/M/c: E[w] = C/(cµ(1−ρ)), E[r] = E[w] + 1/µ | [T-7.5] |
| `mminf(lam, mu)` | M/M/∞: E[r] = 1/µ, E[n] = λ/µ | [T-7.3] |
| `md1(lam, mu)` | M/D/1: E[r] = 1/µ + ρ/(2µ(1−ρ)) | [T-7.7] |
| `tandem_delay_then(node, lam, d_io)` | E[r] = d_io + E[r] của nút CPU, E[n] = λE[r] | [T-7.3], [T-5.2], giả định §12.5 |
| `is_covered(c, deterministic_service)` | False nếu service tất định và c > 1 | [T-7.7], §11 |
| `reference(lam, mu, c, d_io, deterministic_service)` | M/D/1 (tất định, c = 1) hoặc M/M/c, cộng d_io; None nếu §11 | [T-7.5], [T-7.7] |

`compare.summary_table` gọi `reference(..., deterministic_service = (c == 1))`: c = 1 dùng M/D/1; c > 1 dùng M/M/c
(Erlang C, pe4 s.67), ghi nhãn `M/M/c approx.`. Với service gần như tất định, M/M/c chỉ là **xấp xỉ, không đúng
giả định** (THEORY §11 không có công thức cho c > 1), nên cột này không bao giờ là tiêu chí PASS.

**Erlang C trong O(c)**: thay vì tính giai thừa, vòng lặp nhân dần `term *= a/(k+1)`, nên sau bước k thì
`term = a^(k+1)/(k+1)!` với a = cρ. `head` cộng các số hạng k < c, `tail = a^c/(c!(1−ρ))`, và
`C = tail / (head + tail)` (tức tail · p_0) [T-7.5].

Ví dụ số (cũng là số trong demo): λ = 0,08/ms, µ = 0,05/ms, c = 2. Khi đó ρ = 0,8, a = 1,6, head = 1 + 1,6 =
2,6, tail = (1,6²/2)/0,2 = 6,4, C = 6,4/9 = 0,711. E[w] = 0,711/(2·0,05·0,2) = 35,56 ms; cộng s = 20 và
d_io = 100 được E[r] = 155,56 ms.

### 9.2 `stats.py`

- `mean_var(xs)`: trung bình và phương sai mẫu chia m − 1 [T-10.6].
- `crit(p, df)`: quantile t khi `df < 29` (tức m < 30, cần `scipy`) [T-10.5], ngược lại quantile z. Nếu thiếu
  `scipy` thì dùng z và cảnh báo một lần (CI sẽ hẹp hơn thực tế).
- `ci_mean(xs, alpha=0.05)`: CI của independent replications **x̿ ± q·√(Var(x̄)/m)**. Đây là quyết định của
  THEORY §12.2 vì công thức trên slide thiếu căn. q = t[1−α/2; m−1] khi m < 30 [T-10.5], [T-10.6]. Trả
  `(mean, half_width)`; m < 2 thì half width là `nan`.
  - Ví dụ: 5 rep có `r_server_mean` = 150, 152, 148, 151, 149. Trung bình 150, phương sai 2,5,
    √(2,5/5) = 0,707, t[0,975; 4] = 2,776, nên CI = 150 ± 1,96.
- `batch_means(xs, m)`: chia một lần chạy thành m batch bằng nhau, trả trung bình từng batch [T-10.6].
  - Ví dụ: `batch_means([1..12], 3)` = [2,5; 6,5; 10,5].
- `ci_diff_unpaired(a, b, alpha=0.05)`: CI của hiệu mean(a) − mean(b) với quan sát không ghép cặp, bậc tự do
  hiệu dụng ν = (e_a + e_b)² / (e_a²/(n_a+1) + e_b²/(n_b+1)) − 2 với e = s²/n. **Không có trong THEORY.md**
  (Jain §13.4, do brief yêu cầu; ghi rõ trong docstring). Nếu 0 nằm trong CI thì hai bên không khác nhau có ý
  nghĩa.
  - Ví dụ: a như trên (mean 150, var 2,5), b = 140, 142, 138, 141, 139 (mean 140, var 2,5). e_a = e_b = 0,5,
    ν = 1/(0,25/6 · 2) − 2 = 10, t[0,975; 10] = 2,228, nên hiệu = 10 ± 2,23: khác nhau có ý nghĩa.
- `initial_data_deletion(reps)`: [T-10.3]. Tính x̄_j trung bình qua m replication; x̿_l = trung bình của
  x̄_{l+1..n}; relative change = (x̿_l − x̿)/x̿, với l = 0..n−1. Dùng tổng hậu tố nên O(m·n). Trả list
  `(l, x̿_l, relative change)`. Knee của đường cong là độ dài transient.
  - Ví dụ: `reps = [[10, 6, 5, 5], [8, 6, 5, 5]]` cho x̄ = [9, 6, 5, 5], x̿ = 6,25. Kết quả: l = 0 → 6,25 (0 %),
    l = 1 → 5,33 (−14,7 %), l = 2 → 5,0 (−20 %), l = 3 → 5,0 (−20 %). Đường cong phẳng từ l = 2, nên bỏ 2 quan
    sát đầu.

### 9.3 `compare.py`

`load(folder, cfg)` gọi `summarize` cho mọi file, với cửa sổ lấy từ `cfg["warmup_s"]` và `cfg["duration_s"]`,
rồi nhóm theo khóa `(mechanism, c, lam)`. Mỗi rep là một phần tử trong nhóm. `parse_name` tách tên file bằng
`rsplit("_", 3)` vì tên cơ chế có dấu `_`.

| Bảng | Hàm | Đọc thế nào |
|---|---|---|
| (a) Real system / Simulation | `summary_table` | mỗi ô một dòng: `mean ± half width` (CI 95 %) cho throughput, r_server mean và p95, r_client mean, w, s, utilization; `m` là số rep; cột `theory r` = d_io + M/D/1 khi c = 1, d_io + M/M/c ghi `M/M/c approx.` khi c > 1 (chỉ để đối chiếu); cột c có `⚠hw` nếu c + 1 vượt `physical_cores` |
| (b) Validation sim vs real | `validation_table`, mỗi ô gọi `check` | với throughput, r_server mean, r_server p95, r_client mean (từ R3, sim sinh `r_client` riêng, gồm `d_net` và chờ được đọc): real mean, sim CI, sai số tương đối (sim − real)/real, CI của real − sim, PASS/FAIL; cuối bảng liệt kê mọi ca FAIL |
| (c) Mechanism comparison (real) | `mechanism_table` | mọi cặp cơ chế ở cùng (c, λ): CI của hiệu r_server mean, r_client mean, throughput; `significant = yes` nếu 0 nằm ngoài CI |
| (d) 7 hình metric: `r_vs_rho.png`, `r_client_vs_rho.png`, `r_p95_vs_rho.png`, `w_vs_rho.png`, `s_vs_rho.png`, `throughput_vs_rho.png`, `utilization_vs_rho.png` | `plot(plt, ..., metric)`, gọi một lần cho mỗi metric trong `PLOTS` (metric → tên file, nhãn trục y, loại đường tham chiếu) | mỗi c một ô nhỏ; trục x là ρ_offered, trục y là trung bình ± CI; màu theo cơ chế, real nét liền chấm đặc, sim nét đứt chấm rỗng; x lệch theo cơ chế (`OFFSET` ±0,008, sim thêm `SIM_SHIFT` 0,003); một legend chung (`save`). Đường chấm xám do `reference_curve` tính: d_io + M/D/1 cho r và w của M/D/1 cho w (chỉ c = 1, vì c > 1 với service cố định không có công thức), s = s_cpu, X = λ, U = ρ_offered (utilization law); p95 không có đường tham chiếu |
| (d) `validation_rel_err.png` | `plot_validation` | bảng (b) dạng hình: hàng = 4 metric của `VALIDATE`, cột = c; trục y là (sim − real)/real (%); dải xám ±`PASS_REL`; chấm rỗng = FAIL theo đúng `check` của bảng (b) |
| (d) `mechanism_diff.png` | `plot_mechanisms` | bảng (c) dạng hình: hàng = 3 metric của `COMPARE`, cột = c; mỗi cặp cơ chế một màu (`PAIR_COLORS`, các ô 4, 5, 7 của bảng màu) và một hình marker (`PAIR_MARKERS`), để phân biệt được cả khi in đen trắng; chấm rỗng = 0 nằm trong CI |

`figures_section` ghi phần (d) vào cuối `report.md`, nhúng 9 hình bằng cú pháp ảnh Markdown, nên mở `report.md`
trong VS Code (Markdown preview) là thấy bảng và hình cạnh nhau. Thiếu `matplotlib` thì `pyplot()` trả `None`,
không vẽ hình và không ghi phần (d).

**Tiêu chí PASS** (`PASS_REL = 0.10`): PASS nếu real mean nằm trong CI 95 % của sim, **hoặc** lệch không quá
10 %. Đây là quy ước nhóm (chốt trước khi xem kết quả), **không** đến từ slide hay giáo trình. Validation so
với số đo thật là một trong ba nguồn của [T-10.2]. Cột `theory r` không tham gia tiêu chí này.

`transient(folder)` (lệnh `--transient`): với mỗi ô, lấy `r_server` từng request theo thứ tự gửi ở mỗi rep, gọi
`initial_data_deletion`, rồi in khoảng 20 dòng của nửa đầu đường cong.

`evidence(data, cfg)` (lệnh `--evidence`) in số liệu cho `docs/CONSTANTS.md`:
- knee của từng ô, tính bằng `knee(curve)`: l đầu tiên có relative change nằm trong ±`KNEE_TOL` (2 %) của mức ổn định, tức trung vị đường cong trên [n/4, n/2];
- `r_client` lớn nhất so với `drain_s`, và tổng `lost`;
- h/mean của CI `r_server_mean`, liệt kê các ô vượt `PRECISION` (10 %);
- khoảng `s_mean` mỗi run;
- phân bố lag của client, đọc từ `data/run_logs/real_all.log` bằng regex `LAG_LINE`.

---

## 10. Test (`tests/`)

Chạy bằng `make test` (`python3 -m unittest discover -s tests -t .`), 26 test, khoảng 4,5 phút trên máy đo. Kỹ thuật
verification lấy theo THEORY §10.1; so với lý thuyết là validation theo [T-10.2].

| Test | Kỹ thuật | Kiểm tra gì | Kỳ vọng |
|---|---|---|---|
| `test_common.TestSamplers.test_exp_mean` | component testing | trung bình 200 000 mẫu `ExpSampler(20)` [T-6.1], [T-6.2] | 20 ± 0,2 |
| `test_common.TestSamplers.test_seed_rules` | seed policy [T-6.3] | 147 seed khác nhau, đều lẻ, khác 0; seed chẵn/0 bị từ chối; cùng seed ra cùng dãy | đúng hết |
| `test_common.TestGrid.test_grid_matches_prompt` | component testing | số ô, bảng λ, `rho_offered`, `csv_name` | 36·reps ô; c=2 → [20,50,80,90] |
| `test_common.TestRecords.test_quantile` | component testing [T-10.5] | quy tắc làm tròn nửa xuống | median của 1..10 là 5; p95 là 10 |
| `test_common.TestRecords.test_csv_roundtrip` | component testing | ghi rồi đọc lại giống hệt, `nan` giữ nguyên | bằng nhau |
| `test_common.TestRecords.test_summarize_hand_computed` | deterministic model | `summarize` so với số tính tay, có request ngoài cửa sổ | r = 125, w = 5, n_mean = 0,25, U = 0,04 |
| `test_theory.test_mm1_slide_example` | validation với số slide | M/M/1 λ = 5, µ = 8 (pe6 s.44–45) [T-7.1] | E[w] = 0,2083 |
| `test_theory.test_mmc_degenerates_to_mm1` | degeneracy | M/M/c với c = 1 phải bằng M/M/1; C = ρ | bằng nhau tới 12 chữ số |
| `test_theory.test_mm2_by_hand` | deterministic, tính tay | λ = µ = 1, c = 2 [T-7.5] | C = 1/3, E[w] = 1/3 |
| `test_theory.test_little_everywhere` | consistency | Little [T-5.2] và r = w + s [T-5.5] cho mọi mô hình | đúng tới 9 chữ số |
| `test_theory.test_md1_below_mm1_and_tandem` | consistency | M/D/1 chờ bằng nửa M/M/1 [T-7.7]; tandem cộng d_io; §11 trả None | đúng |
| `test_theory.test_unstable_rejected` | anti-bugging | ρ ≥ 1 bị từ chối [T-5.5] | `ValueError` |
| `test_sim.TestDeterministic.test_single_request` | deterministic model, run simplified case | một request, hằng số | r = 120 đúng tuyệt đối, jobs_left = 0 |
| `test_sim.TestDeterministic.test_hand_computed_queue` | deterministic + trace | đến mỗi 5 ms, 4 request; thứ tự trace | c=1: w = 0/15/30/45; c=2: 0/0/10/10 |
| `test_sim.TestDeterministic.test_ladder_guard_and_jobs_left` | anti-bugging | assert chống LadderQueue quay vòng; jobs_left = inside khi cắt ở end_time, với `read_on_cpu` False và True, `d_net` = 1 | `AssertionError`; jobs_left > 0 và bằng inside |
| `test_sim.TestReadStep.test_hand_computed_c1` | deterministic, tính tay | c = 1, gửi 55/110/165/220, d_net = 1; request 2 và 3 sẵn sàng được đọc lúc đơn vị CPU đang `burn` | eventloop/Java: t_recv − t_send = [1, 1, 11, 11], r_client = [121, 121, 131, 131]; threads: [1]×4, r_client = 121; r_server = 120 ở cả hai |
| `test_sim.TestReadStep.test_hand_computed_c2` | deterministic, tính tay | c = 2, gửi 10/20/125; cả 2 đơn vị bận trong khoảng 121–131 | eventloop/Java: [1, 1, 6], r_client = [121, 121, 126]; threads: [1]×3 |
| `test_sim.TestReadStep.test_net_trace_skips_queued_reads` | component testing | `trace_values(..., "net")` bỏ request phải chờ `burn` | (1,0, 1,5) |
| `test_sim.TestAgainstTheory.test_mm1_and_mmc` | validation với lý thuyết [T-10.2] | d_io = 0, ρ = 0,7, c = 1, 2, 4, 8 [T-7.1], [T-7.5] | E[r], E[w] lý thuyết nằm trong CI 95 % của 5 rep |
| `test_sim.TestAgainstTheory.test_mminf_without_cpu` | validation | chỉ nút I/O với delay exp(100) là M/M/∞ [T-7.3] | E[r] = 100, E[n] = 20 trong CI |
| `test_sim.TestAgainstTheory.test_tandem` | validation | d_io = 100 + M/M/2 (giả định §12.5) | trong CI |
| `test_sim.TestAgainstTheory.test_little_and_utilization` | consistency | n_mean = X·r [T-5.2]; U = X·S/c [T-8.4] | lệch ≤ 3 % |
| `test_sim.TestConsistency.test_continuity` | continuity test | tăng tải 1 % với cùng seed | E[r] đổi < 5 % |
| `test_sim.TestConsistency.test_degeneracy` | degeneracy test | λ rất nhỏ, hoặc c = 64 | w < 0,5; r = 120 + w |
| `test_sim.TestConsistency.test_seed_independence` | seed independence | cùng seed ra giống hệt (so bằng `repr`, vì từ Python 3.13 `nan != nan` trong `__eq__` của dataclass); 5 seed cho CI batch means chồng nhau từng cặp [T-10.6] | đúng |
| `test_matrix.TestSanity.test_detects_overlap_and_disorder` | anti-bugging | `sanity` bắt được 3 CPU stage chồng nhau với c = 2 và một request sai thứ tự | overlap 3, disorder 1 |

`test_sim.py` hạ mức log của `bkitevsim` xuống ERROR, vì framework in một WARNING sai khi kết thúc bình thường.

---

## 11. Call graph toàn hệ thống

```mermaid
flowchart TD
    MT["make test"] --> UT["unittest discover"]
    UT --> TC["tests/test_*.py"]
    TC --> RS
    TC --> THF
    TC --> SAN

    MD["make scenario-request-server"] --> DEMO["run_request_server_demo"]
    DEMO --> RS["run_request_server_sim"]
    RS --> CR["create_request_server_sim"]
    RS --> RUN["BkSysCoEventLoop.run → _run_async"]
    RUN --> PE["_process_events_at_current_time"]
    PE --> HE["RequestServerLP.handle_event"]
    HE --> HD["_on_arrival / _on_network_data / _on_net_done / _on_read_request / _on_read_done / _on_io_done / _on_app_data / _on_cpu_done / _on_app_ack"]
    HD --> EM["emit → send_event → schedule_event"]
    EM --> PQ["PriorityQueue.push → LadderQueue.push"]
    RS --> CK["check_run"]

    MSK["make smoke"] --> RMM
    MSK --> CM
    MRM["make real-matrix"] --> RMM["run_matrix.main"]
    MSM["make sim-matrix"] --> RMM
    RMM --> GR["spec.grid"]
    RMM --> RRC["run_real_cell"]
    RRC --> SC["server_cmd → servers/*"]
    RRC --> CC["client_cmd → loadgen.main → run_load → one_request"]
    CC --> WC["records.write_csv"]
    RMM --> SAN["sanity → read_csv, max_overlap"]
    RMM --> SIMC["simulate_cell"]
    SIMC --> MS["make_sampler × 3 (net, io, s) → trace_values → read_csv"]
    SIMC --> RS
    SIMC --> JR["job_rows → write_csv"]

    MR["make analysis"] --> CM["compare.main"]
    CM --> LD["load → summarize"]
    CM --> ST["summary_table → ci_mean, reference"]
    CM --> VT["validation_table → ci_mean, ci_diff_unpaired"]
    CM --> MTB["mechanism_table → ci_diff_unpaired"]
    CM --> PL["plot × 7 metric → reference_curve; plot_validation; plot_mechanisms"]
    ST --> THF["theory.reference → md1 / mmc → tandem_delay_then"]
    MTR["make analysis ARGS=--transient"] --> TR["compare.transient → initial_data_deletion"]
    MEV["python3 -m analysis.compare --evidence"] --> EVF["compare.evidence → knee, load, ci_mean, LAG_LINE"]
```

Đọc từ trên xuống: mỗi lệnh `make` đi tới hàm sâu nhất mà nó dùng. Nhánh simulator luôn kết thúc ở
`LadderQueue.push` của framework; nhánh thật luôn kết thúc ở `write_csv` của client.

---

## 12. Hướng dẫn đọc output

### 12.1 `make test`

```
test_grid_matches_prompt (tests.test_common.TestGrid) ... ok
test_quantile (tests.test_common.TestRecords)
[T-10.5] element [(n-1)a+1], half rounds down. ... ok
...
Ran 26 tests in 2xx.xxxs

OK
```

Mỗi dòng là một test, ghi `(module.Class)`. Dòng thứ hai (nếu có) là docstring của test, cho biết mục THEORY đang
kiểm tra. Kết thúc phải là `OK`; nếu có `FAIL` hoặc `ERROR` thì dừng lại, không chạy bước sau.

### 12.2 `make scenario-request-server`

```
... - bkitevsim.core.logical_coProcess - WARNING - No events or timers left before end_time; stranded LPs: {}
--- Deterministic trace (3 requests, d_io=100, s=20, every 30 ms) ---
  t= 30.000  req 0  ARRIVAL
  ...
  t=210.000  req 2  APP_ACK
  checks: {'generated': 3, 'done': 3, 'jobs_left': 0, 'inside': 0, 'max_busy': 1, 'order_violations': 0, ...}

--- d_io=100 + M/M/2, lam=80/s, s=exp(20) ---
  sim:    r=158.80 ms  w=38.68  U=0.809  X=80.22/s
  theory: r=155.56 ms  w=35.56  U=0.800  (time-shift assumption)
```

Số `sim` ở trên chỉ là ví dụ. Phần trace giờ có thêm `NET_DONE` và `READ_DONE` cho mỗi request; với demo, hai event này cùng thời điểm với `NETWORK_DATA`.

- Dòng WARNING "stranded LPs: {}" là log ngược nghĩa của framework khi kết thúc bình thường; dict rỗng nghĩa là
  không có LP nào bị kẹt.
- Phần trace: đọc như bảng ở §7.3.
- `checks`: kết quả `check_run` (§7.9).
- Phần M/M/2: `r`, `w` (ms), `U` (utilization), `X` (throughput) của một lần chạy sim, đặt cạnh lý thuyết. Một
  lần chạy lệch vài ms so với lý thuyết là bình thường. Kiểm tra chặt (trong CI của 5 rep) nằm ở `test_tandem`.

### 12.3 `run_matrix` (`make smoke`, `make real-matrix`)

```
11 cells to run in real mode, estimated 0.24 h (14 min)
... - run_matrix - WARNING - c=8 needs 9 cores (server + client), machine has 6 physical: hardware limit, results flagged
... - run_matrix - INFO - [1/11] threads_py313_c4_l160_r1.csv
... - loadgen - INFO - sent=11200 unfinished=4528 schedule lag mean=1.872 ms max=80.044 ms
... - loadgen - INFO - wrote 11200 rows to data/real/threads_py313_c4_l160_r1.csv
... - run_matrix - WARNING - sanity threads_py313_c4_l160_r1.csv: {'lost': 4528, 'disorder': 0, 's_mean': 47.72, 'max_cpu_overlap': 4, 'capacity_per_s': 83.82}
```

| Dòng | Nghĩa |
|---|---|
| `N cells to run ..., estimated ...` | số ô còn phải chạy (đã trừ file có sẵn) và ước lượng thời gian |
| `c=8 needs 9 cores ...` | máy không đủ core vật lý cho server + client; các ô đó có `⚠hw` trong báo cáo |
| `[i/N] <file>` | đang chạy ô thứ i |
| `req N failed: ...` (WARNING) | một request lỗi, ví dụ `Connection reset by peer` khi server quá tải |
| `sent=... unfinished=... schedule lag mean=... max=...` | số request đã gửi, số chưa xong sau drain, độ trễ lịch gửi; mức WARNING **chỉ** khi lag trung bình > 2 ms (`LAG_WARN_MS`). `unfinished > 0` vẫn có thể in ở mức INFO, nên phải đọc số này, không chỉ nhìn mức log |
| `wrote N rows to ...` | file CSV đã ghi |
| `sanity ...: {...}` | bảng ở §8.3; INFO nếu đạt, WARNING nếu có điều kiện sai |

Ví dụ trên là một ô quá tải: `s_mean = 47,7 ms` (không phải 20), nên công suất thật chỉ 84 req/s trong khi λ =
160; 4528 request không xong. Một ô sạch trông như sau (Java, c = 2, ρ = 0,2):

```
sanity virtual_java21_c2_l20_r1.csv: {'lost': 0, 'disorder': 0, 's_mean': 18.54, 'max_cpu_overlap': 2, 'capacity_per_s': 107.86}
```

### 12.4 `make analysis ARGS="--transient"`

Định dạng in (từ `compare.transient`):

```
('eventloop_py312', 1, 10.0)  m=5  l (requests) -> mean_l, relative change; knee = transient length
  l=     0 (≈   0.0 s)     xxx.xx  +0.0000
  l=    35 (≈   3.5 s)     xxx.xx  -0.00xx
  ...
```

- Dòng đầu: khóa ô `(mechanism, c, lam)` và số rep `m`.
- Mỗi dòng sau: `l` = số request đầu bị bỏ, `≈ ... s` = l / λ đổi ra giây, `mean_l` = x̿_l (ms), cột cuối là
  relative change [T-10.3].
- Cách chọn: tìm l mà từ đó relative change gần như không đổi nữa (knee). `warmup_s` phải ≥ giá trị giây tương
  ứng, lấy ô có knee muộn nhất.

### 12.5 `make analysis`

In ra màn hình nội dung `data/report/report.md` (các bảng Markdown (a), (b), (c) ở §9.3), rồi dòng
`written to data/report`. 9 biểu đồ nằm trong `data/report/*.png` và được nhúng vào cuối `report.md`. Thiếu
`matplotlib` thì có WARNING `matplotlib missing: plots skipped`. Cách đọc bảng và các giới hạn: `docs/USER_MANUAL.md`
mục 3, `docs/RESULTS.md`.

---

## 13. Câu hỏi người chấm có thể hỏi và cách trả lời

1. **Vì sao `t_io_end` là mốc theo lịch `t_recv + d_io`?**
   Ở cơ chế 1 và 3, coroutine hoặc virtual thread chỉ thức dậy khi có CPU rảnh. Lấy "lúc thức dậy" sẽ đẩy thời
   gian chờ CPU vào I/O và làm `w` ≈ 0. Dùng mốc theo lịch thì `w` đo đúng thời gian chờ CPU ở cả 3 cơ chế
   (§3.2).
2. **Validate `r_server` hay `r_client`?**
   Cả hai, từ R3. Mô hình có `SocketLP` (trễ `d_net` lấy từ trace) và bước đọc chờ CPU ở eventloop và Java, nên
   sim sinh `r_client` riêng (§7.2, §7.10). `r_client` cho thấy hàng chờ đọc mà `r_server` không thấy
   (`docs/RESULTS.md` mục 8).
3. **Vì sao không dùng một Future cho mỗi request trong simulator?**
   Mỗi request chỉ là chuỗi event với handler O(1). Một Future cho mỗi request thì mỗi request tốn một lần
   tạo, await và resolve trong asyncio, chậm hơn nhiều mà không thêm thông tin. Future vẫn có, nhưng chỉ cho
   `wait_until(end_time)` của 5 LP (§7.5, §7.7).
4. **LadderQueue có lỗi gì, nhóm xử lý ra sao?**
   Chỉ số bucket quay vòng sau 1024 · `bucket_width`, nên event muộn bị pop trước. Nhóm không sửa framework mà
   chọn `bucket_width = end_time · 1.1 / 1024` có assert và bỏ event sau `end_time` (§7.8).
5. **Vì sao CPU work là `burn` mà không phải `sleep`?**
   Sleep không tốn CPU nên không bao giờ bộc lộ giới hạn c. `burn` với n cố định là CPU work thật; khi tranh
   CPU thì `s` tăng (§4.5).
6. **Vì sao cơ chế 1 chỉ chạy c = 1?**
   Một thread thì chỉ có một CPU unit; server từ chối `--c` khác 1 (§4.1, §8.2).
7. **Làm sao biết c thật sự là c?**
   Lúc khởi động: cơ chế 2 kiểm tra GIL tắt, cơ chế 3 kiểm tra `parallelism == c`. Sau khi chạy: `sanity` đo
   `max_cpu_overlap ≤ c` và `capacity_per_s ≈ c·50` (§8.3).
8. **Sim và hệ thật có cùng luồng đến không?**
   Có. Cả hai dùng `ExpSampler(1000/λ, stream_seed("arrival", rep))`, nên cùng rep thì cùng chuỗi thời điểm đến
   [T-6.3] (§5, §7.10).
9. **I/O có giữ CPU không?**
   Không, ở cả 3 cơ chế: `await asyncio.sleep`, `time.sleep` trong thread riêng, `Thread.sleep` làm unmount.
   Trong mô hình, I/O là nút IS [T-7.3] (§4, §7.2).
10. **CI tính thế nào, vì sao dùng t?**
    x̿ ± t·√(Var(x̄)/m) theo THEORY §12.2; m = 5 < 30 nên dùng t[1−α/2; m−1] [T-10.5] (§9.2).
11. **Warm-up chọn thế nào?**
    Chạy lưới với `warmup_s = 10`, rồi initial data deletion trên `data/real` [T-10.3] (§9.2, §12.4).
    - Theo quy tắc `KNEE_TOL`: 25/28 ô có knee ≤ 4,7 s. 3 ô tải nặng có knee 19–22 s.
    - Phân tích lại với cửa sổ [22, 70): trung bình thật của 3 ô đó tăng 3–6 %, chỉ 1/112 dòng bảng (b) đổi
      kết luận (`docs/RESULTS.md` mục 8.4).
12. **Tiêu chí PASS lấy từ đâu?**
    Quy ước nhóm: real mean trong CI 95 % của sim hoặc lệch ≤ 10 %. Nhóm chốt trước khi xem kết quả; slide
    không cho ngưỡng cụ thể (§9.3).
13. **Service gần như tất định với c > 1 thì so với lý thuyết nào?**
    Nguồn không có công thức (THEORY §11). Bảng (a) ghi d_io + M/M/c (Erlang C, pe4 s.67) với nhãn "M/M/c
    approx.", tức xấp xỉ không đúng giả định service tất định; tiêu chí validation vẫn là sim so với real. Với
    c = 1 có M/D/1 [T-7.7] (§9.1).
14. **Thời gian mô phỏng tách khỏi wall-clock thế nào?**
    Mọi thời điểm là timestamp event do `BkSysCoEventLoop` quản lý; không có sleep thật [T-9.6] (§7.5).
15. **Little's law và utilization law được kiểm tra ở đâu?**
    `summarize` tính `n_mean` và `utilization` là trung bình theo thời gian; `test_little_and_utilization`
    kiểm tra n = X·r [T-5.2] và U = X·S/c [T-8.4] (§6.4, §10).
16. **Vì sao bước đọc chờ CPU nhưng không tốn CPU time?**
    - Chờ CPU: `recv@busy` = 0 % ở 16/16 ô eventloop và Java, tức không request nào được đọc khi mọi đơn vị
      đang `burn`.
    - Không tốn CPU time: threads cũng mất khoảng 1 ms trước `t_recv_server` mà không dùng chung CPU, nên khoảng
      1 ms đó là connect và kernel, đã nằm trong `d_net`. Nếu cho bước đọc giữ CPU 1 ms thì tải tăng thêm tới
      0,05 (`docs/flow.md` R3).
17. **Sau khi thêm bước đọc, vì sao eventloop vẫn FAIL?**
    - Đo khoảng trống giữa hai lần `burn` (`docs/RESULTS.md` mục 8.3): loop không tốn thêm CPU đáng kể; tải
      chỉ tăng từ 0,902 lên 0,911.
    - Nhưng eventloop gần như không đọc request mới xen giữa các `burn` đang chờ (0,00–0,02 lần mỗi khoảng
      trống, so với Java 0,13–0,68).
    - Vậy asyncio phục vụ bước đọc sau mọi `burn` sẵn sàng, không theo FIFO như mô hình. Mô hình giữ nguyên;
      đây là giới hạn được ghi lại.

---

## 14. Điểm cần lưu ý / giới hạn

### 14.1 Giả định của mô hình

1. **Mạng và bước đọc** (R3):
   - Trễ mạng `d_net` là nút IS, lấy từ trace các request không phải chờ CPU.
   - Bước đọc chờ đơn vị CPU ở eventloop và Java, với thời gian phục vụ 0; threads đọc ngay.
   - Chiều trả lời coi là 0 ms (`t_recv_client = t_reply`); đo được 0,18–0,26 ms.
2. **Service time độc lập với tải**: simulator lấy trace ở λ nhỏ nhất.
   - Ở hệ thật, `s` thay đổi theo tải (CPU đổi xung nhịp, client và OS tranh core).
   - Đo được `s` ở λ nhỏ nhất lại **lớn hơn** ở tải cao với Java (20,9 so với 20,1 ms), làm tải sim ở ρ = 0,9
     là 0,95 so với 0,91 thật (`docs/RESULTS.md` mục 8.3).
3. **Hàng chờ chung là FIFO cho READ và BURN**: đúng với `deque` trong sim.
   - Java: có đọc xen giữa các `burn` (0,13–0,68 lần mỗi khoảng trống), phù hợp FIFO.
   - Eventloop: **không** FIFO; asyncio đọc request mới sau mọi `burn` đang chờ (0,00–0,02 lần). Đây là giới hạn
     chính của mô hình cho cơ chế 1 (`docs/RESULTS.md` mục 8.3).
4. **Không có timeout, cancel hay communication failure ở mức request** trong sim, vì hệ thật có `lost = 0`
   ở 140/140 ô (quyết định của nhóm, xem §7.7).
5. **Tandem shift** (THEORY §12.5): cộng `d_io` vào kết quả M/M/c là giả định ngoài slide.

### 14.2 Lỗi framework đã né (không sửa `bkitevsim/`)

1. LadderQueue quay vòng (§7.8).
2. Exception trong `handle_event` bị nuốt; nhóm tự đếm `handler_errors`.
3. WARNING ngược nghĩa "stranded LPs: {}" khi kết thúc bình thường.
4. Mỗi mốc thời gian tốn khoảng 6 lần `asyncio.sleep(0)`; simulator chỉ chạy 1 150–1 270 request/s trên máy đo.
5. Timeout của `wait_for_event`, `wait_for`, `wait_for_multiple` tính bằng wall-clock; tên `EVENT_TIMEOUT_ERROR`
   ở `logical_coProcess.py:219` không được định nghĩa. Code nhóm không gọi các hàm này.
6. `scenarios/__init__.py` lazy-import tên không tồn tại (`CoroutineSocketLP`, ...); code mới import trực
   tiếp `scenarios.request_server_sim`.
7. `Makefile` gốc có lỗi gõ `@cho` ở target `help`.

### 14.3 Nội dung THEORY ghi là "không có trong nguồn" hoặc không lấy từ THEORY

1. CI của hiệu không ghép cặp (Jain §13.4) trong `ci_diff_unpaired`: không có trong THEORY.md.
2. Ngưỡng PASS 10 % là quy ước nhóm, không phải slide.
3. Service tất định với c > 1: THEORY §11; bảng (a) chỉ ghi M/M/c làm xấp xỉ.
4. Nguyên tắc "client ghi CSV một lần" dựa vào monitoring overhead (Jain tr.129, Phụ lục A), không có
   trong THEORY.md.
5. THEORY.md §1 và §2.2 ánh xạ ký hiệu cho kiến trúc NPU (`main.pdf`), không cho request server.
6. Đề tr.2 liệt kê 6 mô hình; `theory.py` chưa có M/M/1/K [T-7.2], M/M/n/n [T-7.4], M/M/c/K [T-7.6].

### 14.4 Điểm đáng ngờ phát hiện khi đọc code

Các mục ghi **Đã sửa (R2)** đã được xử lý ngày 27/11/2026; các mục còn lại chưa sửa.

1. **Ngưỡng `s_mean` của `sanity` là ±10 %** (18–22 ms). Trên lưới chính thức (140 run), `s_mean` mỗi run là
   18,56–21,88 ms, lệch lớn nhất 9,4 %, 0 run vượt ngưỡng (`docs/CONSTANTS.md`). Ghi chú cũ về 16,3 hoặc 24 ms là
   của các lần chạy thử trước khi dọn máy.
2. **Đã sửa (R2).** `trace_values` từng luôn đọc `data/real`, bỏ qua `--data`; nay đọc thư mục `real/` cạnh thư mục sim. Chạy `--mode sim --data data/pilot` vẫn lấy trace
   từ `data/real` (hoặc fallback const kèm WARNING nếu chưa có).
3. **`config.json` đặt `"sim_io": "empirical"`**, trong khi có thể dùng `const` cho I/O. Kết quả gần như giống nhau, vì `t_io_end − t_recv_server` luôn bằng `d_io` (chỉ lệch do làm tròn
   3 chữ số), nhưng tài liệu và config nên thống nhất.
4. **Đã sửa (R2).** Không còn target pilot; lần chạy mặc định dùng `c_default = [1, 2, 4]`, c = 8 chạy riêng bằng
   `--c 8` và được đánh dấu giới hạn phần cứng.
5. **Java chỉ kiểm tra `parallelism`, không kiểm tra `maxPoolSize`**. `run_matrix` luôn truyền cả hai, nhưng
   chạy tay mà quên `maxPoolSize` thì JDK có thể thêm carrier khi bị chặn.
6. **Cơ chế 2 tạo một kernel thread cho mỗi connection, không giới hạn**. Khi quá tải (ρ thật ≥ 1), số thread
   tăng không ngừng; ô c = 8, λ = 320 đã có `Connection reset by peer`.
7. **`loadgen.one_request` không đóng `writer` khi lỗi xảy ra sau `open_connection`** (đường exception), và
   không gọi `wait_closed()`. Ảnh hưởng nhỏ, nhưng có thể giữ socket lâu hơn cần thiết khi quá tải.
8. **`r_client_mean` trong bảng (b).** R2 đã bỏ dòng này, vì lúc đó sim đặt `r_client = r_server`. R3 đưa lại,
   vì sim đã sinh `r_client` riêng (`SocketLP` và bước đọc). Kết quả: 17/28 PASS (`docs/RESULTS.md` mục 8.2).
9. **Đã sửa (R2): c > 1 nay dùng M/M/c có nhãn xấp xỉ.** Trước đây cột `theory r` của bảng (a) luôn dùng M/D/1 (`deterministic_service=True`). Nếu đổi `sim_service` sang
   `"exp"`, cột này không còn là tham chiếu đúng cho sim.
10. **`compare.load` lấy cửa sổ từ `config.json` hiện tại**. Nếu sửa `warmup_s` hoặc `duration_s` sau khi đã
    chạy, file cũ bị tóm tắt bằng cửa sổ mới. Khi đổi config nên chạy lại bằng `--force`.
11. **`compare.transient` bỏ các request `nan`** trước khi tính đường cong, nên khi có request bị mất, vị trí
    thứ j của các rep không còn khớp nhau.
12. **Môi trường đo**: nhóm chốt đo toàn bộ trên máy ở Phụ lục B (i7-9750H, 6 core vật lý, 12 luồng). Ghi chú
    cũ về máy i7-1185G7 (4 core) không còn dùng. Khi đo nên tắt các ứng dụng nặng khác (container, trình duyệt)
    để khỏi tranh CPU với server.

---

## 15. Bảng thuật ngữ

| Tiếng Anh | Tiếng Việt / nghĩa trong dự án |
|---|---|
| event | sự kiện có timestamp, truyền giữa các LP |
| LP (logical process) | thực thể độc lập trong DES, có State riêng |
| dispatcher | bộ phân phối event theo thứ tự timestamp |
| event queue, LadderQueue | hàng đợi ưu tiên theo timestamp |
| virtual time | thời gian ảo của mô phỏng, tách khỏi wall-clock |
| wall-clock | thời gian thật của máy |
| open loop | client gửi theo lịch, không chờ trả lời |
| response time `r` | thời gian phản hồi |
| waiting time `w` | thời gian chờ CPU |
| service time `s` | thời gian xử lý CPU |
| throughput `X` | số request hoàn thành mỗi giây |
| utilization `U` | tỉ lệ thời gian CPU bận |
| ρ_offered (`rho_offered`) | tải đặt vào = λ/(c·µ) |
| replication (rep) | một lần chạy lặp với seed khác |
| confidence interval (CI) | khoảng tin cậy |
| transient / warm-up | giai đoạn chuyển tiếp đầu lần chạy, bị loại khỏi thống kê |
| verification | kiểm tra cài đặt đúng thiết kế |
| validation | kiểm tra mô hình đại diện đúng hệ thật |
| anti-bugging | tự kiểm tra bất biến trong code |
| IS (infinite server) | nút có vô hạn server, mỗi job chỉ bị trễ |
| carrier thread | thread của OS chở virtual thread ở Java |
| free-threaded (GIL off) | Python không có global interpreter lock |
| trace-driven | mô phỏng lấy dữ liệu đầu vào từ số đo thật |
| knee | điểm gãy của đường cong |
---

## Phụ lục A. Contract thí nghiệm

Contract chung cho **hệ thống thật** (3 server + client) và **mô phỏng DES**. Hiện thực trong `common/spec.py`,
`common/records.py`, `common/rng.py`. (Gộp từ `docs/contract.md` cũ.)

**1. Hệ thống và study factor.** Mỗi request: kết nối → chờ I/O `d_io` = 100 ms (không chặn request khác,
không giữ CPU) → CPU work `s_cpu` = 20 ms → trả kết quả → đóng kết nối.

| Cơ chế (`mechanism`) | Công nghệ | `c` |
|---|---|---|
| `eventloop_py312` | 1 thread + event loop, Python 3.12, `asyncio.start_server` | luôn 1 |
| `threads_py313` | nhiều kernel thread, Python 3.13 free-threaded (GIL tắt), `ThreadPoolExecutor(c)` | 1, 2, 4, 8 |
| `virtual_java21` | virtual thread, `newVirtualThreadPerTaskExecutor`, `parallelism = maxPoolSize = c` | 1, 2, 4, 8 |

`c` = số đơn vị CPU chạy song song. Cơ chế 2 kiểm tra GIL tắt lúc khởi động; cơ chế 3 kiểm tra
`parallelism == c`.

**2. Giao thức.** Client mở 1 connection cho mỗi request, gửi `"<req_id>\n"`. Server trả
`"<req_id> t_recv t_io_end t_cpu_start t_cpu_end t_reply\n"` rồi đóng. Mốc thời gian là epoch ms (3 chữ số thập
phân) từ đồng hồ hệ thống (`time.time_ns` / `Instant.now`). Server không ghi đĩa; client là nơi duy nhất ghi
CSV, một lần ở cuối mỗi lần chạy (Jain tr.129, monitoring overhead). Tham số server: `--port --d-io-ms
--s-cpu-ms --c [--host]`; server in `READY` khi sẵn sàng.

**3. CPU work và I/O wait.** `burn(n)` là vòng LCG số bước cố định, `calibrate` lúc khởi động để mất xấp xỉ
`s_cpu` trên 1 core rảnh (Java warm-up JIT trước). Không dùng sleep hay spin theo đồng hồ cho CPU work. I/O wait
là sleep không giữ CPU; `t_io_end` là mốc theo lịch `t_recv + d_io`.

**4. CSV.** Mỗi lần chạy một file `{mech}_c{c}_l{lam}_r{rep}.csv`, mỗi request một dòng, ms. Cột chuẩn trước,
cột phụ `t_io_end` ở cuối:

```
mechanism, c, lambda, rep, req_id, t_send, t_recv_server, t_cpu_start, t_cpu_end, t_reply, t_recv_client, t_io_end
```

Request không hoàn thành ghi `nan`. Thứ tự giao thức (server trả) khác thứ tự CSV; client sắp lại trong
`one_request`.

**5. Metric** (`summarize`, [T-2.1], [T-4.3]): `w = t_cpu_start − t_io_end`; `s = t_cpu_end − t_cpu_start`;
`r_server = t_reply − t_recv_server`; `r_client = t_recv_client − t_send` (cả hai được validate từ R3);
throughput = số request hoàn thành có `t_send` trong cửa sổ `[warmup, warmup + duration)` / độ dài cửa sổ;
p95 theo Jain tr.194 [T-10.5]; `n_mean`, `utilization` là trung bình theo thời gian [T-10.4].

**6. Seed** [T-6.3]: `stream_seed(stream, rep) = 2·(16·rep + id) + 1`, id = 1 (arrival), 2 (service), 3 (io),
4 (net).
Client thật và simulator dùng cùng dòng inter-arrival `ExpSampler(1000/lam, stream_seed("arrival", rep))`.

**7. Lưới.** `rho_offered = lam/(c·mu)`, `mu` = 50 req/s, `rho_offered_levels` = 0,2 / 0,5 / 0,8 / 0,9. Lưới
thiết kế 36 ô mỗi rep (bảng ở §8.2); lần chạy mặc định `c_default = [1, 2, 4]`; c = 8 chạy bằng `--c 8`, đánh dấu
giới hạn phần cứng. `warmup_s`, `duration_s`, `drain_s`, `reps` đã được kiểm bằng số liệu 140 ô (`docs/CONSTANTS.md`, loại C).

**8. Giả định mô hình (R3).**
- Mỗi request qua trễ mạng `d_net` (nút IS, trace của request không chờ CPU).
- Ở cơ chế 1 và 3, bước đọc chờ đơn vị CPU rảnh trong cùng hàng FIFO với `burn`, thời gian phục vụ 0. Ở cơ chế 2 đọc ngay.
- `t_recv_server` là lúc đọc xong; `t_recv_client = t_reply`.
- Asyncio thực tế không phục vụ bước đọc theo FIFO (`docs/RESULTS.md` mục 8.3).
- Cột `theory r` cho c > 1 là M/M/c xấp xỉ (THEORY §11), không phải tiêu chí PASS.

---

## Phụ lục B. Môi trường đo

Toàn bộ số đo thật chạy trên máy dưới đây (ghi ngày 27/11/2026). Đưa bảng này vào báo cáo.

| Thành phần | Giá trị |
|---|---|
| CPU | Intel Core i7-9750H @ 2,60 GHz (x86_64) |
| Core | 6 core vật lý, 12 luồng (`physical_cores = 6` trong `config.json`) |
| RAM | 16 GiB |
| Hệ điều hành | macOS 26.6.2 (build 25G83) |
| Python (cơ chế 1, client, sim, phân tích) | 3.12.5 |
| Python free-threaded (cơ chế 2) | 3.13.17 free-threaded (`python3.13t`, bộ cài python.org, chạy với `-X gil=0`) |
| Java (cơ chế 3) | Eclipse Temurin **21.0.13.1** (Java 23 của Homebrew vẫn là mặc định trên PATH; phiên đo dùng Java 21) |
| scipy / matplotlib (tùy chọn) | 1.14.0 / 3.9.1 |

Ghi chú:
- c = 8 cần 9 core (server + client) > 6 core vật lý, nên kết quả c = 8 là "giới hạn phần cứng".
- macOS không có `taskset`, nên `client_cpu` trong `config.json` phải để `null`.
- Kiểm tra lại các phiên bản trước mỗi đợt đo: `python3 --version`, `python3.13t -VV`, `java -version`,
  `sysctl -n hw.physicalcpu hw.logicalcpu`.
