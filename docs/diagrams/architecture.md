# Sơ đồ kiến trúc — SPE-CC-005, giai đoạn 2

Vẽ theo code hiện có (28/11/2026). Tên hộp là tên file, hàm hoặc lớp thật. Đường đứt nét là dữ liệu đọc từ file.

## 1. Toàn hệ thống: đo thật, mô phỏng, phân tích

```mermaid
flowchart LR
    CFG[("experiments/config.json")]
    MK["Makefile: real-matrix, sim-matrix, analysis, smoke, test"]
    MK --> RM["experiments/run_matrix.py main"]
    CFG -.-> RM

    subgraph REAL["Nhánh đo thật (--mode real), mỗi ô một server mới"]
        direction TB
        RRC["run_real_cell"]
        subgraph SRV["3 server, mỗi lần chạy 1"]
            S1["servers/eventloop_py312/server.py"]
            S2["servers/threads_py313/server.py"]
            S3["servers/virtual_java21/Server.java"]
        end
        LG["client/loadgen.py run_load / one_request"]
        SAN["sanity"]
        RRC -->|"Popen, chờ READY"| SRV
        RRC -->|"subprocess.run"| LG
        LG <-->|"TCP 127.0.0.1, 1 connection mỗi request"| SRV
    end

    subgraph SIMB["Nhánh mô phỏng (--mode sim)"]
        direction TB
        SC["scenarios/request_server_sim.py simulate_cell"]
        MS["make_sampler / trace_values (s, io, net ở λ nhỏ nhất)"]
        EL["BkSysCoEventLoop: ClientLP, SocketLP, IOWaitLP, CPULP, CollectorLP"]
        SC --> MS
        SC --> EL
    end

    RM --> RRC
    RM --> SAN
    RM --> SC

    LG -->|"write_csv, một lần ở cuối run"| DR[("data/real/*.csv")]
    SRV -->|"stderr"| DL[("data/real/logs/*.server.log")]
    DR -.-> SAN
    DR -.-> MS
    EL -->|"job_rows, write_csv"| DS[("data/sim/*.csv")]

    subgraph AN["Phân tích: analysis/compare.py main"]
        direction TB
        LD["load: read_csv, summarize"]
        TB["summary_table (a), validation_table (b), mechanism_table (c)"]
        PL["plot × 7, plot_validation, plot_mechanisms (d)"]
        EV["--transient: transient; --evidence: evidence"]
    end
    DR -.-> LD
    DS -.-> LD
    CFG -.-> AN
    TH["analysis/theory.py reference"] --> TB
    ST["analysis/stats.py ci_mean, ci_diff_unpaired, initial_data_deletion"] --> AN
    LOG[("data/run_logs/real_all.log, log của lệnh nohup")] -.-> EV
    TB --> REP[("data/report/report.md")]
    PL --> PNG[("data/report/*.png: 7 metric, bảng b, bảng c")]
```

- `common/` (spec, records, rng) được mọi khối dùng, nên không vẽ mũi tên riêng. Ví dụ: `CSV_FIELDS`, `write_csv`, `read_csv`, `ExpSampler`, `stream_seed`.
- Client và sim dùng cùng `ExpSampler(1000/lam, stream_seed("arrival", rep))`, nên cùng rep thì cùng chuỗi thời điểm đến.
- `data/run_logs/real_all.log` không do code tạo. Đó là output của lệnh `nohup ... make real-matrix > ...` (xem `docs/USER_MANUAL.md`). Chỉ `--evidence` đọc file này.
- `make smoke` chạy cùng chuỗi trên nhưng ghi vào `/tmp/spe_smoke` thay cho `data/`.

## 2. Luồng dữ liệu CSV

```mermaid
flowchart LR
    subgraph SCHEMA["Một schema: common/spec.py CSV_FIELDS, common/records.py Row"]
        F["mechanism, c, lambda, rep, req_id, t_send, t_recv_server, t_cpu_start, t_cpu_end, t_reply, t_recv_client, t_io_end"]
    end
    LG["client/loadgen.py one_request: t_send, t_recv_client + 5 mốc trong dòng trả lời"] -->|"write_csv"| DR[("data/real/{mech}_c{c}_l{lam}_r{rep}.csv")]
    JR["request_server_sim.job_rows: mốc từ Job"] -->|"write_csv"| DS[("data/sim/{mech}_c{c}_l{lam}_r{rep}.csv")]
    DR -->|"read_csv"| SUM["records.summarize: throughput, r_server, r_client, w, s, n, U"]
    DS -->|"read_csv"| SUM
    DR -->|"read_csv"| TV["trace_values: s, io, net của λ nhỏ nhất"]
    TV --> JR
    DR -->|"read_csv"| SAN["run_matrix.sanity: lost, disorder, s_mean, max_cpu_overlap"]
    SUM --> CMP["compare: bảng (a) (b) (c), plot (d)"]
```

Tên file CSV do `Cell.csv_name()` tạo. `compare.parse_name` tách ngược tên file thành `(mechanism, c, lam)` và `rep`.

## 3. Mô hình DES trong simulator

```mermaid
flowchart LR
    CL["ClientLP (1): Poisson, ARRIVAL tự gửi"] -->|"NETWORK_DATA"| SO["SocketLP (2): IS, +d_net"]
    SO -->|"READ_DONE (threads)"| IO["IOWaitLP (3): IS, +d_io, đóng t_recv"]
    SO -->|"READ_REQUEST (eventloop, Java)"| CPU["CPULP (4): c đơn vị, một deque FIFO cho READ và BURN"]
    CPU -->|"READ_DONE: đọc xong khi có đơn vị rảnh, 0 CPU time"| IO
    IO -->|"APP_DATA"| CPU
    CPU -->|"APP_ACK sau CPU_DONE, +s"| CO["CollectorLP (5): đóng t_reply"]
```

- Nhánh rẽ ở `SocketLP` do `READ_ON_CPU[mechanism]` quyết định.
- Event tự gửi trong mỗi LP: `ARRIVAL` (Client), `NET_DONE` (Socket), `IO_DONE` (IOWait), `CPU_DONE` (CPU).
- Ba sampler `net`, `io` và `s` lấy từ trace thật.

## 4. Ba cơ chế ở hệ thật: cái gì là "đơn vị CPU"

| | `eventloop_py312` | `threads_py313` | `virtual_java21` |
|---|---|---|---|
| Đơn vị CPU (c) | loop thread (c = 1) | `ThreadPoolExecutor(max_workers=c)` | c carrier (`parallelism = maxPoolSize = c`) |
| Đọc request | trên loop thread | trên thread riêng của connection | trên virtual thread, cần một carrier |
| Chờ d_io | `await asyncio.sleep` | `time.sleep` trong thread connection | `Thread.sleep` (virtual thread rời carrier) |
| CPU work | `burn` trên loop thread | `pool.submit(cpu_stage)` | `burn` trên carrier |
| Trong sim | `READ_ON_CPU = True` | `False` | `True` |
