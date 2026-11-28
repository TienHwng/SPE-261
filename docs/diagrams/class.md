# Sơ đồ lớp — SPE-CC-005, giai đoạn 2

Vẽ theo code hiện có (28/11/2026).
- Lớp có nhãn `<<framework>>` thuộc `bkitevsim/` của thầy, nhóm không sửa; chỉ vẽ phần nhóm dùng tới.
- Module không có lớp (chỉ có hàm) vẽ thành một hộp `<<module>>` liệt kê hàm.

## 1. `common/`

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
        +__call__() float
    }
    class EmpiricalSampler {
        -list _values
        +__init__(values, seed)
        +__call__() float
    }
    class Cell {
        <<dataclass frozen>>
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
        t_send, t_recv_server, t_cpu_start, t_cpu_end
        t_reply, t_recv_client, t_io_end
    }
    class spec {
        <<module common/spec.py>>
        ROOT, CONFIG_PATH, DATA_DIR, CSV_FIELDS
        now_ms()
        reply_line(req_id, stamps)
        parse_reply(line)
        server_args(description)
        stream_seed(stream, rep)
        load_config(path)
        mu_per_s(cfg)
        lam_of(cfg, c, rho_offered)
        grid(cfg)
        burn(n)
        calibrate(s_cpu_ms, rounds)
    }
    class records {
        <<module common/records.py>>
        NAN
        write_csv(path, rows)
        read_csv(path)
        quantile(values, alpha)
        summarize(rows, warmup_ms, duration_ms, t0)
        max_overlap(intervals)
    }
    Sampler <|-- ConstSampler
    Sampler <|-- _SeededSampler
    _SeededSampler <|-- ExpSampler
    _SeededSampler <|-- EmpiricalSampler
    spec ..> Cell : grid() tạo
    records ..> Row : read_csv() tạo
    records ..> spec : CSV_FIELDS
```

`_STREAMS` trong `spec.py` gồm arrival 1, service 2, io 3, net 4. `stream_seed` tính seed `2·(16·rep + id) + 1`.

## 2. `scenarios/request_server_sim.py`

```mermaid
classDiagram
    class BkSysLogicalProcess {
        <<framework>>
        +int lp_id
        +BkSysLogicalProcessState state
        -dict _event_handlers
        +register_handler(event_type, handler)
        +send_event(event)
        +handle_event(event)
    }
    class BkSysCoLogicalProcess {
        <<framework>>
        +set_event_loop(loop)
        +wait_until(target_time)
        +coroutine_run()
    }
    class BkSysLogicalProcessState {
        <<framework>>
    }
    class BkSysCoEventLoop {
        <<framework>>
        +float end_time
        +current_time
        +register_lp(lp)
        +run()
    }
    class Event {
        <<framework>>
        +float timestamp
        +int sender_id
        +int receiver_id
        +str event_type
        +payload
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
        <<dataclass>>
        +int req_id
        +float t_arrive
        +float t_recv
        +float t_io_end
        +float t_cpu_start
        +float t_cpu_end
        +float t_reply
    }
    class SimMonitor {
        <<dataclass>>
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
    class request_server_sim {
        <<module>>
        LADDER_BUCKETS, READ_ON_CPU, SAMPLED, READ, BURN
        create_request_server_sim(arrival, io, service, c, arrival_end, end_time, bucket_width, trace, net, read_on_cpu)
        check_run(client, socket, io_lp, cpu, collector)
        run_request_server_sim(arrival, io, service, c, arrival_end, end_time, trace, net, read_on_cpu)
        job_rows(jobs, cell)
        trace_values(real_dir, mechanism, c, lam, metric)
        make_sampler(kind, cell, cfg, metric, real_dir)
        simulate_cell(cell, cfg, out_dir)
        run_request_server_demo()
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
    RequestServerLP ..> Event : emit tạo Event
    Event --> Job : payload
    ClientState o-- Job
    CPUState o-- Job : queue chứa (READ hoặc BURN, job)
    BkSysCoEventLoop o-- RequestServerLP : register_lp
    request_server_sim ..> BkSysCoEventLoop : create_request_server_sim tạo
```

- **Ghép LP với State:** ClientLP dùng ClientState, SocketLP dùng SocketState, IOWaitLP dùng IOWaitState, CPULP dùng CPUState, CollectorLP dùng CollectorState.
- **Sampler:** `ClientLP.arrival`, `SocketLP.net`, `IOWaitLP.io` và `CPULP.service` là các `Sampler` của `common/rng.py`.

## 3. `analysis/`

```mermaid
classDiagram
    class compare {
        <<module analysis/compare.py>>
        METRICS, VALIDATE, PASS_REL, COLORS, OFFSET, SIM_SHIFT, PLOTS, REF_LABEL
        PAIR_COLORS, PAIR_MARKERS, COMPARE, VALIDATION_PLOT, MECHANISM_PLOT, KNEE_TOL, PRECISION, LAG_LINE
        parse_name(path)
        load(folder, cfg)
        fmt(ci)
        table(header, rows)
        summary_table(name, groups, cfg)
        check(a, b)
        validation_table(real, sim)
        mechanism_table(real)
        figures_section()
        pyplot()
        save(plt, fig, handles, path)
        mechanism_handles()
        reference_curve(kind, c, cfg)
        plot(plt, real, sim, cfg, out, metric)
        plot_validation(plt, real, sim, cfg, out)
        plot_mechanisms(plt, real, cfg, out)
        knee(curve)
        evidence(data, cfg)
        transient(folder)
        main()
    }
    class stats {
        <<module analysis/stats.py>>
        mean_var(xs)
        crit(p, df)
        ci_mean(xs, alpha)
        batch_means(xs, m)
        ci_diff_unpaired(a, b, alpha)
        initial_data_deletion(reps)
    }
    class theory {
        <<module analysis/theory.py>>
        _stable(lam, c, mu)
        _result(rho_offered, n, n_q, r, w)
        mm1(lam, mu)
        erlang_c(c, lam, mu)
        mmc(lam, mu, c)
        mminf(lam, mu)
        md1(lam, mu)
        tandem_delay_then(node, lam, d_io)
        is_covered(c, deterministic_service)
        reference(lam, mu, c, d_io, deterministic_service)
    }
    class records {
        <<module common/records.py>>
        read_csv, summarize, quantile
    }
    class spec {
        <<module common/spec.py>>
        CONFIG_PATH, DATA_DIR, load_config, mu_per_s
    }
    compare ..> stats : ci_mean, ci_diff_unpaired, initial_data_deletion
    compare ..> theory : reference
    compare ..> records : read_csv, summarize, quantile
    compare ..> spec : load_config, mu_per_s
    stats ..> records : quantile (re-export)
```

`compare.evidence` còn import `LAG_WARN_MS` từ `client/loadgen.py`.
