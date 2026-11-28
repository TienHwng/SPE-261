# Sơ đồ tuần tự — SPE-CC-005, giai đoạn 2

Vẽ theo code hiện có (28/11/2026).

## 1. Một request ở hệ thật

Hệ thật đo **6 mốc**:
- client đo `t_send` và `t_recv_client`;
- server đo `t_recv_server`, `t_cpu_start`, `t_cpu_end`, `t_reply`.

Mốc thứ 7, `t_io_end`, không đo mà tính theo lịch: `t_recv_server + d_io`. Server gửi 5 giá trị (4 mốc đo và `t_io_end`) trong dòng trả lời; client ghi cả 7 vào CSV (`client/loadgen.py one_request`).

```mermaid
sequenceDiagram
    participant C as Client (loadgen.one_request)
    participant S as Server handle (1 coroutine / thread / virtual thread mỗi connection)
    participant U as Đơn vị CPU (1 trong c)
    Note over C: t_send = now_ms()
    C->>S: asyncio.open_connection, gửi "req_id\n"
    alt eventloop_py312, virtual_java21
        S->>U: đọc dòng request cần loop thread / một carrier (chờ nếu cả c đang burn)
        U-->>S: readline xong
    else threads_py313
        Note over S: thread riêng của connection readline ngay
    end
    Note over S: t_recv_server = now_ms()
    Note over S: t_io_end = t_recv_server + d_io (theo lịch, không đo)
    S-->>S: chờ d_io (asyncio.sleep / time.sleep / Thread.sleep), không giữ đơn vị CPU
    S->>U: xin đơn vị CPU (FIFO; threads: pool.submit(cpu_stage))
    Note over U: t_cpu_start = now_ms()
    U-->>U: burn(n_burn), khoảng s_cpu = 20 ms
    Note over U: t_cpu_end = now_ms()
    U->>S: xong CPU
    Note over S: t_reply = now_ms() khi tạo dòng trả lời
    S->>C: "req_id t_recv t_io_end t_cpu_start t_cpu_end t_reply\n", rồi đóng connection
    Note over C: t_recv_client = now_ms()
```

Metric (`common/records.py`):
- `r_client = t_recv_client − t_send`
- `r_server = t_reply − t_recv_server`
- `w = t_cpu_start − t_io_end`
- `s = t_cpu_end − t_cpu_start`

## 2. Một request trong sim

Ví dụ lấy đúng ca tính tay của `tests/test_sim.py` `TestReadStep.test_hand_computed_c1`:
- c = 1, `d_net` = 1, `d_io` = 100, `s` = 20 ms, request gửi lúc 55, 110, 165, 220.
- Sơ đồ vẽ **request 2** (gửi lúc t = 165).
- Lúc request 2 sẵn sàng được đọc (t = 166), đơn vị CPU đang `burn` cho request 0 (156–176).

Mỗi mũi tên là một `send_event` qua `RequestServerLP.emit`. Mũi tên từ một LP về chính nó là event tự gửi.

```mermaid
sequenceDiagram
    participant CL as ClientLP (1)
    participant SO as SocketLP (2)
    participant CPU as CPULP (4)
    participant IO as IOWaitLP (3)
    participant CO as CollectorLP (5)
    CL->>CL: ARRIVAL t=165 (Job.t_arrive = 165 = t_send)
    CL->>SO: NETWORK_DATA t=165 (rồi _schedule ARRIVAL kế tiếp t=220)
    Note over SO: in_net += 1
    SO->>SO: NET_DONE t=165+1=166
    Note over SO: in_net -= 1
    alt eventloop_py312, virtual_java21 (READ_ON_CPU = True)
        SO->>CPU: READ_REQUEST t=166
        Note over CPU: busy = c (burn của request 0 tới 176): queue.append((READ, job))
        Note over CPU: CPU_DONE của request 0 tại t=176: busy -= 1, popleft, _serve(READ)
        CPU->>IO: READ_DONE t=176 (0 CPU time)
    else threads_py313 (READ_ON_CPU = False)
        SO->>IO: READ_DONE t=166
    end
    Note over IO: t_recv = 176 (threads: 166), in_io += 1
    IO->>IO: IO_DONE t=276 (threads: 266)
    Note over IO: in_io -= 1
    IO->>CPU: APP_DATA t=276
    Note over CPU: t_io_end = 276, busy nhỏ hơn c: _serve(BURN), t_cpu_start = 276
    CPU->>CPU: CPU_DONE t=296
    Note over CPU: t_cpu_end = 296, busy -= 1, lấy tiếp queue theo FIFO
    CPU->>CO: APP_ACK t=296
    Note over CO: t_reply = 296, done += 1
    Note over CL,CO: threads: APP_DATA 266, burn 266–286, APP_ACK 286 (t_reply = 286)
```

Kết quả, khớp assert trong test:
- **eventloop và Java:** `t_recv − t_send` = 11, `r_server` = 120, `r_client` = 131.
- **threads:** `t_recv − t_send` = 1, `r_server` = 120, `r_client` = 121.

`job_rows` ghi `t_recv_client = t_reply`, vì mô hình coi chiều trả lời mất 0 ms.
