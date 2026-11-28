# BkitEvSim — Tài liệu chi tiết

Tài liệu này gồm 3 phần:

1. [Tổng quan kiến trúc](#1-tổng-quan-kiến-trúc)
2. [Giải thích từng file / từng hàm trong `bkitevsim/`](#2-giải-thích-từng-file-và-từng-hàm-trong-bkitevsim)
3. [`bkitevsim` được dùng trong `apps/` và `scenarios/` như thế nào](#3-bkitevsim-được-ứng-dụng-trong-apps-và-scenarios)

Cuối tài liệu có [danh sách lỗi / điểm bất thường](#4-các-điểm-bất-thường-phát-hiện-khi-đọc-code) tôi phát hiện khi đọc code. Các ghi chú về hành vi chạy thực tế đã được kiểm chứng bằng cách chạy ba demo và vài đoạn code ngắn.

---

## 1. Tổng quan kiến trúc

`bkitevsim` là một framework **mô phỏng sự kiện rời rạc (Discrete Event Simulation – DES)**, được thiết kế theo mô hình của PDES (Parallel DES), nhưng bản hiện tại **chỉ chạy đơn luồng**.

### Khái niệm cốt lõi

| Khái niệm | Ý nghĩa |
|---|---|
| **Event** | Một thông điệp có dấu thời gian (`timestamp`), gửi từ LP này sang LP khác |
| **LP (Logical Process)** | Một thực thể mô phỏng (một node mạng, một socket, một tiến trình…). Có trạng thái riêng và xử lý event |
| **LVT (Local Virtual Time)** | Đồng hồ ảo *riêng* của mỗi LP (`lp.local_virt_time`) |
| **Global/Current time** | Đồng hồ ảo *chung* của dispatcher/event loop (`current_time`). Trong log của demo được gọi là GVT |
| **Dispatcher / Event loop** | Bộ điều phối: lấy event có timestamp nhỏ nhất, đẩy đồng hồ chung đến đó, gọi `handle_event` của LP nhận |
| **Event queue** | Hàng đợi ưu tiên theo timestamp (ở đây là `LadderQueue`) |

### Cấu trúc thư mục

```
bkitevsim/
├── core/
│   ├── __init__.py            # re-export các lớp công khai
│   ├── event.py               # Event
│   ├── logical_process.py     # BkSysLogicalProcess (LP đồng bộ) + State
│   ├── logical_coProcess.py   # BkSysCoLogicalProcess (LP coroutine) + BkSysCoEventLoop
│   └── simulation.py          # Simulation + SimulationOptions (API cấp cao)
├── dispatchers/
│   ├── __init__.py
│   └── sequential_eventdispatcher.py   # SequentialEventDispatcher, DistributedEventDispatcher
└── queues/
    ├── __init__.py
    ├── ladder_queue.py        # LadderQueue
    └── priority_queue.py      # PriorityQueue (wrapper)
```

### Sơ đồ phụ thuộc giữa các lớp

```mermaid
graph TD
    SIM[Simulation] -->|tạo & đăng ký| LP[BkSysLogicalProcess]
    SIM -->|chọn| SEQ[SequentialEventDispatcher]
    SIM -->|chọn| DIST[DistributedEventDispatcher]
    SIM -->|chọn nếu có LP coroutine| COLOOP[BkSysCoEventLoop]
    COLP[BkSysCoLogicalProcess] -->|kế thừa| LP
    SEQ -->|dùng| LQ[LadderQueue]
    DIST -->|kế thừa SEQ, mỗi LP 1| LQ
    COLOOP -->|dùng| PQ[PriorityQueue]
    PQ -->|bọc| LQ
    LP -->|tạo / gửi| EV[Event]
    LQ -->|chứa| EV
```

### Quy tắc chọn dispatcher của `Simulation`

```mermaid
flowchart TD
    A[Simulation.run] --> B{Có LP nào là<br/>BkSysCoLogicalProcess?}
    B -- Có --> C[BkSysCoEventLoop<br/>bỏ qua options.dispatcher]
    B -- Không --> D{options.dispatcher}
    D -- sequential --> E[SequentialEventDispatcher]
    D -- distributed_sequential --> F[DistributedEventDispatcher]
    D -- khác --> G[ValueError]
```

---

## 2. Giải thích từng file và từng hàm trong `bkitevsim/`

### 2.1 `core/event.py`

#### `class Event` (dataclass, `order=True`)

Đại diện cho một sự kiện.

| Trường | Kiểu | Vai trò |
|---|---|---|
| `timestamp` | `float` | Thời điểm (ảo) event xảy ra |
| `sender_id` | `int` | ID LP gửi |
| `receiver_id` | `int` | ID LP nhận |
| `event_type` | `str` | Loại event (LP dùng để phân nhánh xử lý) |
| `payload` | `Any` | Dữ liệu kèm theo. `compare=False` |
| `event_id` | `str` | UUID tự sinh. `compare=False` |

**Cách hoạt động của `order=True`:** dataclass tự sinh các phép so sánh `<`, `>`… theo thứ tự các trường có `compare=True`, tức là `(timestamp, sender_id, receiver_id, event_type)`. `payload` và `event_id` bị loại khỏi so sánh.

> Lưu ý: hai event cùng `timestamp` sẽ bị so tiếp bằng `sender_id`… Tuy nhiên `LadderQueue` không dựa vào phép so sánh này. Nó bọc mỗi event thành tuple `(timestamp, entry_count, event)`, nên thứ tự các event cùng timestamp là **FIFO** (theo thứ tự `push`).

#### `Event.__post_init__(self)`
Chạy ngay sau khi tạo object. Ném `ValueError` nếu `timestamp < 0` hoặc `sender_id < 0` hoặc `receiver_id < 0`.

#### `Event.__repr__(self)`
Trả chuỗi dạng `Event(t=0.1500, 0->1, MESSAGE, id=1a2b3c4d)`, dùng khi log.

#### `create_event(timestamp, sender_id, receiver_id, event_type, payload=None)`
Hàm tiện ích, tương đương gọi `Event(...)` trực tiếp.

---

### 2.2 `core/logical_process.py`

#### `class BkSysLogicalProcessState` (dataclass)

Chứa trạng thái biến đổi của một LP. Người dùng kế thừa để thêm trường riêng (xem `SimpleLPState` trong `apps/`).

| Thành viên | Chức năng |
|---|---|
| `timestamp: float = 0.0` | Thời điểm của bản chụp trạng thái |
| `data: dict` | Dữ liệu tùy ý của người dùng |
| `clone()` | Trả bản **deep copy** (`copy.deepcopy(data)`). Dùng cho snapshot/rollback (hiện chưa nơi nào gọi) |
| `__repr__()` | Chuỗi mô tả, gồm timestamp và danh sách key của `data` |

> `clone()` chỉ sao chép `timestamp` và `data`. Các trường thêm vào ở lớp con (như `compute_count`) **không** được sao chép.

#### `class BkSysLogicalProcess(ABC)` — LP đồng bộ

Lớp cha trừu tượng của mọi LP. Hằng số `FIRST_COMPLETED`, `FIRST_EXCEPTION`, `ALL_COMPLETED` là chuỗi, được export ở cuối file.

| Hàm | Cách hoạt động |
|---|---|
| `__init__(lp_id, initial_state=None)` | Lưu `lp_id`. Đặt `local_virt_time = 0.0`. Dùng `initial_state` hoặc tạo `BkSysLogicalProcessState()` mới. Tạo dict `_event_handlers` rỗng |
| `initialize()` *(abstract)* | Dispatcher gọi **một lần** khi bắt đầu chạy. LP dùng nó để gửi event đầu tiên |
| `handle_event(event)` *(abstract)* | Logic chính. Dispatcher gọi mỗi khi có event gửi tới LP này. Trong đó LP cập nhật trạng thái và gọi `send_event()` để sinh event mới |
| `send_event(event)` | Mặc định: nếu LP có thuộc tính `_output_events` thì append vào đó. **Dispatcher ghi đè hàm này** bằng cách gán `lp.send_event = dispatcher.schedule_event` lúc `register_lp` |
| `get_output_events()` | Trả và xóa danh sách `_output_events` (chỉ có ý nghĩa khi LP chưa gắn với dispatcher) |
| `register_handler(event_type, handler)` | Lưu callback vào `_event_handlers[event_type]`. **Hiện không có code nào tra bảng này**, nên đây là hàm dự phòng |
| `get_local_virt_time()` / `set_local_virt_time(t)` | Đọc / gán LVT. Dispatcher gọi `set_local_virt_time(event.timestamp)` trước mỗi `handle_event` |
| `elapse_virt_time(delta)` | Cộng `delta` vào LVT, ném `ValueError` nếu `delta < 0`. Dùng để mô hình hóa thời gian xử lý |
| `finalize()` | Hook dọn dẹp cuối mô phỏng. Mặc định không làm gì |
| `__repr__()` | `BkSysLP(id=…, local_virt_time=…)` |

---

### 2.3 `core/logical_coProcess.py`

File này có hai lớp chính: `BkSysCoEventLoop` (bộ điều phối) và `BkSysCoLogicalProcess` (LP coroutine).

#### Các thành phần phụ ở đầu file

| Tên | Vai trò |
|---|---|
| `BkSysFuture` | Lớp con rỗng của `asyncio.Future`. Dùng làm "vé chờ" |
| `FIRST_COMPLETED`, `FIRST_EXCEPTION`, `ALL_COMPLETED` | Lấy từ `asyncio` |
| `CANCELLED_ERROR`, `TIMEOUT_ERROR` | Bí danh của `asyncio.CancelledError`, `asyncio.TimeoutError` |
| `BkSysCoLPStatus` (Enum) | Trạng thái LP: `READY`, `WAITING_EVENT`, `WAITING_TIME`, `SUSPENDED`, `TERMINATED` |

#### `class BkSysCoEventLoop`

**Ý tưởng.** Mỗi LP là một coroutine `async`. Vòng lặp này chạy *trong* một event loop của `asyncio`, nhưng **thời gian là thời gian ảo**. Coroutine nào `await advance_time(...)` thì bị treo tới khi đồng hồ ảo đi tới mốc đó. Chỉ khi mọi coroutine đều đang chờ và không còn event nào đến hạn thì vòng lặp mới đẩy đồng hồ ảo lên mốc tiếp theo.

**Trạng thái nội bộ (trong `__init__`):**

| Thuộc tính | Vai trò |
|---|---|
| `end_time`, `_current_time` | Giới hạn mô phỏng và đồng hồ ảo hiện tại |
| `_event_queue` | `PriorityQueue[Event]` chứa các event chưa xử lý |
| `_lp_coroutines` | `lp_id → coroutine_run` (lúc đăng ký) rồi `→ asyncio.Task` (sau khi chạy) |
| `_lp_instances` | `lp_id → LP`, để gọi `handle_event` |
| `_lp_status`, `_lp_waiting_for` | Trạng thái và thứ LP đang chờ |
| `_event_waiters` | `event_type → [(lp_id, future)]`, danh sách LP đang chờ một loại event |
| `_time_waiters` | `PriorityQueue` của `(target_time, lp_id, future)`, danh sách LP đang chờ một mốc thời gian |
| `stats` | `events_processed`, `coroutines_scheduled`, `context_switches`, `wall_time` |
| `_on_event`, `_on_lp_complete` | Callback tùy chọn (hiện không có API nào để đặt) |

**Các hàm:**

| Hàm | Cách hoạt động |
|---|---|
| `current_time` *(property)* | Trả `_current_time` |
| `register_lp(lp)` | Báo lỗi nếu trùng ID. Lưu `lp` vào `_lp_instances`, lưu `lp.coroutine_run` (chưa gọi) vào `_lp_coroutines`, đặt status `READY`. Chưa tạo Task vì lúc này chưa có event loop `asyncio` đang chạy |
| `_create_lp_tasks()` | Với mỗi LP chưa là Task: gọi `coroutine_run()` để lấy coroutine, `asyncio.create_task(...)`, rồi thay thế trong `_lp_coroutines` |
| `schedule_event(event)` | `push` event vào `_event_queue`. **Chưa xử lý ngay**, event chỉ được xử lý khi đồng hồ ảo tới `event.timestamp` |
| `schedule_event_at(ts, event)` | Gán `event.timestamp = ts` rồi gọi `schedule_event` |
| `create_future()` | Trả `BkSysFuture()` mới |
| `wait_for_event(lp_id, event_type, timeout=None)` *(async)* | Tạo future, đăng ký vào `_event_waiters[event_type]`, đặt status `WAITING_EVENT`, rồi `await`. Khi event đến nơi, `_process_events_at_current_time` gọi `future.set_result(event)` và hàm trả event. Có `timeout` thì dùng `asyncio.wait_for` (tính bằng giây **thật**, không phải giây ảo) |
| `wait_until_time(lp_id, target_time)` *(async)* | Nếu `target_time <= current_time` thì trả ngay. Ngược lại đẩy `(target_time, lp_id, future)` vào `_time_waiters`, đặt status `WAITING_TIME` và `await`. Future được giải phóng bởi `_advance_time_to_next_event` |
| `advance_time(lp_id, delta)` *(async)* | `wait_until_time(lp_id, current_time + delta)`. Đây là "sleep theo thời gian ảo" |
| `_advance_time_to_next_event()` | **Bước đẩy đồng hồ.** (1) Lấy mốc của event sớm nhất trong `_event_queue` (có fallback dò trực tiếp các bucket). (2) Lấy mốc của time waiter sớm nhất. (3) `next_time` = nhỏ hơn trong hai mốc, chỉ tính mốc `<= end_time`; nếu không có thì trả `False`. (4) Pop mọi time waiter có mốc `<= next_time`, đặt `_current_time` và `set_result` cho future, status về `READY`. (5) Đặt `_current_time = next_time`, trả `True` |
| `_process_events_at_current_time()` | Pop mọi event có `timestamp <= current_time`. Với mỗi event: gọi `_on_event` nếu có; đặt `lp.local_virt_time = event.timestamp`; gọi `lp.handle_event(event)` (lỗi được **bắt và log, không ném lại**); đánh thức các LP đang `wait_for_event` đúng loại event và đúng `receiver_id`; tăng `stats["events_processed"]`. Trả số event đã xử lý |
| `run(max_iterations=None)` | Gọi `asyncio.run(self._run_async(...))`, trả `stats` |
| `_run_async(max_iterations)` *(async)* | **Vòng lặp chính**, xem sơ đồ bên dưới |
| `_run_ready_coroutines()` | Hàm cũ, **không được gọi ở đâu**. Chỉ đánh dấu LP đã xong |
| `get_stats()` | Trả bản sao của `stats` |
| `stop()` | Đặt `_running = False` để thoát vòng lặp |

**Vòng lặp chính `_run_async`:**

```mermaid
flowchart TD
    S[Tạo Task cho mọi LP<br/>await sleep 0] --> L{_running?}
    L -- không --> END[Hủy Task còn lại, tính wall_time, trả stats]
    L --> T[Đánh dấu LP có Task đã xong là TERMINATED]
    T --> P[_process_events_at_current_time]
    P --> Q{processed > 0?}
    Q -- có --> Y1[await sleep 0 ×3<br/>cho coroutine chạy] --> L
    Q -- không --> R{Có LP READY?}
    R -- có --> Y2[await sleep 0 ×3] --> L
    R -- không --> A[_advance_time_to_next_event]
    A --> B{Đẩy được?}
    B -- không --> END
    B -- có --> Y3[await sleep 0 ×3] --> L
```

Ý nghĩa của `await asyncio.sleep(0)` ×3: nhường quyền để các coroutine LP vừa được đánh thức (future được `set_result`) chạy tiếp, trước khi vòng lặp xét tiếp.

#### `class BkSysCoLogicalProcess(BkSysLogicalProcess)`

LP viết theo kiểu coroutine. Nhận event bằng hai cách: `handle_event` (kiểu callback cổ điển) hoặc `wait_for`/`wait_for_multiple` (kiểu `await`).

| Hàm | Cách hoạt động |
|---|---|
| `__init__(lp_id, initial_state=None, **kwargs)` | Gọi `super().__init__`. Đặt `_event_loop = None`, `_lookahead = kwargs.get("lookahead", 0.001)`, `_pending_events = []` |
| `set_event_loop(loop)` | Lưu tham chiếu event loop. `Simulation.run()` hoặc code ngoài gọi hàm này |
| `send_event(event)` | Nếu đã có event loop thì gọi `loop.schedule_event(event)`; không thì dùng hành vi của lớp cha |
| `_create_future()` | Tạo future qua event loop, ném `RuntimeError` nếu chưa có loop |
| `advance_time(delta)` *(async)* | Gọi `loop.advance_time(self.lp_id, delta)`. LP dùng để "ngủ" `delta` giây ảo |
| `elapse_virt_time(delta)` | Cộng vào LVT riêng, ném lỗi nếu `delta < 0`. **Không** động tới đồng hồ chung |
| `handle_event(event)` | Mặc định: đưa event vào `_pending_events`. Lớp con ghi đè để xử lý trực tiếp và chỉ gọi `super().handle_event()` cho các event lạ |
| `wait_for(event_type, timeout=None)` *(async)* | Gọi `loop.wait_for_event(self.lp_id, event_type, timeout)` |
| `wait_until(target_time)` *(async)* | Gọi `loop.wait_until_time(...)` |
| `wait_for_multiple(event_types, timeout=None)` *(async)* | Trước hết tìm trong `_pending_events` xem có event nào khớp thì trả ngay. Nếu không, tạo một future cho mỗi loại event, đăng ký vào `_event_waiters`, `asyncio.wait(..., FIRST_COMPLETED)`, hủy các future còn lại, dọn waiter, trả event hoàn thành đầu tiên (các event còn lại được đưa vào `_pending_events`) |
| `initialize()` | Rỗng. Việc khởi tạo nằm ở `coroutine_run` |
| `coroutine_run()` | Lớp con **bắt buộc** ghi đè (`NotImplementedError` nếu không). Đây là coroutine chạy suốt đời LP |

---

### 2.4 `core/simulation.py`

#### `class SimulationOptions`
Chứa cấu hình. `__init__(end_time=100.0, dispatcher="sequential", bucket_width=1.0, log_level="INFO", log_file=None, stats_file=None, verbose=False, model_params=None)`. Chỉ lưu thuộc tính; **chỉ `end_time`, `dispatcher`, `bucket_width` thật sự được dùng** trong code hiện tại. Các trường `log_level`, `log_file`, `stats_file`, `verbose`, `model_params` chưa được ai đọc.

#### `class Simulation`

| Hàm | Cách hoạt động |
|---|---|
| `__init__(options=None, models=None, factories=None)` | Lưu options (mặc định `SimulationOptions()`). Với mỗi `(name, cls)` trong `models`, ghi `_model_factories[name] = cls` và `_model_factories[name + "_factory"] = factories.get(name)` (có thể là `None`) |
| `create_lp(lp_id, model_name, **params)` | Báo `ValueError` nếu model chưa đăng ký. Lọc bỏ các key `model`, `end_time`, `dispatcher` khỏi `params`. Nếu có factory thì gọi `factory(lp_id=..., **params)`, nếu không thì gọi `cls(lp_id=..., **params)`. Lưu vào `self.lps[lp_id]` và trả về |
| `create_lps(model_name, count, **params)` | Gọi `create_lp(i, ...)` với `i = 0..count-1`, trả danh sách |
| `_create_dispatcher()` | Import cục bộ (tránh import vòng). Nếu có LP là `BkSysCoLogicalProcess` thì dùng `BkSysCoEventLoop`. Nếu không, dựa vào `options.dispatcher`: `"sequential"`, `"distributed_sequential"`, hoặc `ValueError` |
| `run()` | Nếu chưa có LP thì trả `{"events_processed": 0, "wall_time": 0.0}`. Tạo dispatcher nếu chưa có. Với mỗi LP: `dispatcher.register_lp(lp)`, và nếu dispatcher là `BkSysCoEventLoop` thì gọi thêm `lp.set_event_loop(dispatcher)`. Cuối cùng `dispatcher.run()` và trả `stats` |
| `get_lp(lp_id)` / `get_all_lps()` | Tra cứu LP |
| `get_statistics()` | Lấy `dispatcher.stats` (cùng object, **không phải bản sao**) rồi thêm khóa `"lp_statistics"`, mỗi LP gọi `get_statistics()` nếu có, nếu không thì trả `lp_id`, `local_virt_time`, `state_keys` |

---

### 2.5 `core/__init__.py`, `dispatchers/__init__.py`, `queues/__init__.py`

Chỉ re-export tên công khai để dùng `from bkitevsim.core import Event, ...`, `from bkitevsim.dispatchers import ...`, `from bkitevsim.queues import ...`.

> `core/__init__.py` re-export cả `PriorityQueue` từ `bkitevsim.queues`. Do `queues` lại import `core.event`, hai package phụ thuộc vòng nhau. Nếu import `bkitevsim.queues` **trước** `bkitevsim.core` thì bị `ImportError: cannot import name 'PriorityQueue'` (đã kiểm chứng). Import `bkitevsim.core` trước thì ổn, và mọi code trong repo đều làm như vậy.

---

### 2.6 `dispatchers/sequential_eventdispatcher.py`

#### `class SequentialEventDispatcher`

Dispatcher đơn luồng, **một hàng đợi chung** cho mọi LP.

| Hàm | Cách hoạt động |
|---|---|
| `__init__(end_time=inf, bucket_width=1.0)` | Tạo dict `lps`, `current_time = 0`, dict `stats`, và `event_queue = LadderQueue[Event](bucket_width)` |
| `register_lp(lp)` | Báo lỗi nếu trùng ID. Lưu LP. **Gán `lp.send_event = self.schedule_event`**, nhờ đó khi LP gọi `self.send_event(e)` thì event vào queue của dispatcher |
| `schedule_event(event)` | `event_queue.push(event)` |
| `schedule_initial_events()` | Gọi `initialize()` của mọi LP |
| `run()` | Xem sơ đồ dưới |
| `get_lp(id)` / `get_all_lps()` | Tra cứu |
| `__repr__()` | Tóm tắt số LP, kích thước queue, thời gian |

```mermaid
flowchart TD
    A[run] --> B[schedule_initial_events<br/>gọi initialize của mọi LP]
    B --> C{queue rỗng?}
    C -- không --> D[event = pop event nhỏ nhất]
    D --> E{event.timestamp > end_time?}
    E -- có --> F
    E -- không --> G[current_time = event.timestamp]
    G --> H{Có LP nhận?}
    H -- không --> I[log warning, bỏ event] --> C
    H -- có --> J[receiver.set_local_virt_time]
    J --> K[receiver.handle_event]
    K --> L[events_processed += 1] --> C
    C -- rỗng --> F[finalize mọi LP, tính wall_time, trả stats]
```

Nếu `handle_event` ném lỗi, dispatcher log rồi **ném lại** (mô phỏng dừng).

Lưu ý: khi gặp event vượt `end_time`, event đó đã bị `pop` khỏi queue rồi mới `break`, nên bị bỏ luôn.

#### `class DistributedEventDispatcher(SequentialEventDispatcher)`

Mỗi LP có **hàng đợi riêng**. Vẫn đơn luồng, chỉ mô phỏng cấu trúc phân vùng của dispatcher song song.

| Hàm | Cách hoạt động |
|---|---|
| `__init__` | Gọi cha, thêm `_lp_queues` (`lp_id → LadderQueue`) và `_lp_next_event` (`lp_id → event đầu hàng đợi`) |
| `register_lp(lp)` | Gọi cha, rồi tạo `LadderQueue` riêng và đặt next-event `None` cho LP |
| `schedule_event(event)` | Đẩy vào queue của `event.receiver_id`; cập nhật `_lp_next_event`. Nếu không có queue của receiver thì dùng queue chung |
| `_update_next_event(lp_id)` | `peek()` queue của LP vào `_lp_next_event`, hoặc `None` nếu rỗng |
| `_find_min_event()` | Quét `_lp_next_event`, trả event có `timestamp` nhỏ nhất. Độ phức tạp O(số LP) mỗi lần |
| `run()` | Giống `run()` của lớp cha, nhưng mỗi vòng dùng `_find_min_event()` để chọn event rồi `pop` từ queue của đúng LP. Có log `SYNC: LP x LVT a -> b` ở mức DEBUG |

**Lỗi tiềm ẩn:** nếu có event bị đẩy vào queue chung (receiver không có queue), `DistributedEventDispatcher.run()` sẽ không bao giờ xử lý nó, vì vòng lặp chỉ nhìn `_lp_next_event`.

---

### 2.7 `queues/ladder_queue.py`

#### `class LadderQueue(Generic[T])`

Hàng đợi ưu tiên theo timestamp, dựa trên các **bucket**. Nó lấy cảm hứng từ Ladder Queue (Tang et al., 2005) nhưng **không cài đặt cấu trúc 3 tầng Top/Ladder/Bottom** của bài báo. Thực chất đây là một calendar queue với bucket được sắp xếp.

**Thuộc tính:**

| Thuộc tính | Vai trò |
|---|---|
| `bucket_width` | Độ rộng thời gian của một bucket |
| `num_buckets` | Số bucket (mặc định 1024), dùng như vòng tròn |
| `_buckets` | `dict[int, list]`, mỗi bucket là list các tuple `(timestamp, entry_count, event)` luôn được giữ có thứ tự |
| `_bucket_boundaries` | Danh sách đã sắp xếp các **chỉ số bucket đang có event** (tên gọi "boundaries" dễ gây nhầm) |
| `_min_bucket_idx`, `_max_bucket_idx` | Chỉ số bucket nhỏ nhất / lớn nhất đang có |
| `_entry_count` | Bộ đếm tăng dần, dùng làm tiebreaker để các event cùng timestamp ra theo FIFO |
| `_size` | Tổng số event |
| `_lock` | `RLock`, mọi thao tác đều khóa |

**Các hàm:**

| Hàm | Cách hoạt động |
|---|---|
| `_get_bucket_index(ts)` | `int(ts / bucket_width) % num_buckets` |
| `_get_bucket_min_time(idx)` | `idx * bucket_width` (không nơi nào dùng) |
| `push(item)` | Từ chối timestamp NaN. Tính bucket. `bisect.insort` vào bucket theo `(ts, entry_count, item)`. Cập nhật min/max và chèn chỉ số bucket vào `_bucket_boundaries` nếu chưa có. Tăng `_entry_count`, `_size` |
| `_refresh_min_max()` | Đặt min/max từ phần tử đầu/cuối của `_bucket_boundaries` |
| `_drop_bucket(idx)` | Xóa bucket khỏi `_buckets` và `_bucket_boundaries`, rồi gọi `_refresh_min_max` |
| `pop()` | Lấy bucket `_min_bucket_idx`, `pop(0)` phần tử đầu (nhỏ nhất). Nếu bucket thành rỗng thì `_drop_bucket`. Trả `None` nếu queue rỗng |
| `pop_events_after(ts)` | Lấy ra và xóa mọi event có `timestamp > ts` (dùng cho rollback trong Time Warp). Hiện không nơi nào gọi |
| `remove_events_after(ts)` | Bí danh *deprecated* của `pop_events_after` |
| `peek()` | Trả event nhỏ nhất, không xóa |
| `peek_timestamp()` | Trả timestamp nhỏ nhất. Sau lệnh `return` có một đoạn code chết (không bao giờ chạy) |
| `is_empty()`, `size()`, `__len__()`, `__bool__()` | Kiểm tra kích thước |
| `clear()` | Xóa toàn bộ |
| `__repr__()` | `LadderQueue(size=…, buckets=…)` |

**Cách hoạt động, ví dụ với `bucket_width = 1.0`:**

```
push(t=0.3) → bucket 0     push(t=0.9) → bucket 0     push(t=2.5) → bucket 2

_buckets = { 0: [(0.3,0,e1), (0.9,1,e2)],  2: [(2.5,2,e3)] }
_bucket_boundaries = [0, 2]       _min_bucket_idx = 0

pop() → e1 (0.3)   pop() → e2 (0.9)   → bucket 0 rỗng, bị xóa, min = 2
pop() → e3 (2.5)
```

**Giới hạn cần biết:** do dùng `% num_buckets`, mọi timestamp `≥ num_buckets × bucket_width` (1024 khi `bucket_width = 1`) bị "quay vòng" vào bucket nhỏ, trong khi `pop()` lại luôn lấy bucket có chỉ số nhỏ nhất. Đã kiểm chứng: push `1000.0, 1030.0, 5.0` thì `pop` ra thứ tự `5.0, 1030.0, 1000.0`, **sai thứ tự**. Các demo trong repo chạy ở thời gian < 10 nên không gặp lỗi này.

---

### 2.8 `queues/priority_queue.py`

#### `class PriorityQueue(Generic[T])`

Lớp bọc đưa ra giao diện giống `heapq`.

- Nếu item là `Event` thì đưa vào `LadderQueue` (ưu tiên = `timestamp`).
- Nếu là loại khác thì đưa vào một `heapq` thường, với khóa `(priority, sequence, item)`.

| Hàm | Cách hoạt động |
|---|---|
| `__init__(bucket_width=1.0)` | Tạo `LadderQueue`, `_sequence = 0`, `_heap = []` |
| `push(item, priority=None)` | `Event` → `_queue.push(item)` (bỏ qua `priority`). Loại khác → `heappush` với `priority` (mặc định là `_sequence`) |
| `pop()` | Nếu `LadderQueue` còn phần tử thì lấy từ đó, ngược lại lấy từ heap. Trả `None` nếu rỗng |
| `peek()` | Tương tự `pop` nhưng không xóa |
| `peek_priority()` | Trả timestamp (Ladder) hoặc priority (heap) của phần tử đầu |
| `is_empty()`, `size()`, `clear()` | Thao tác chung trên cả hai cấu trúc |

> `PriorityQueue` **không trộn** hai cấu trúc: nếu `LadderQueue` còn event thì heap bị bỏ qua hoàn toàn. Trong `BkSysCoEventLoop` điều này an toàn vì `_event_queue` chỉ chứa `Event`, còn `_time_waiters` chỉ chứa tuple.

---

## 3. `bkitevsim` được ứng dụng trong `apps/` và `scenarios/`

### 3.1 Tổng quan: ai dùng cái gì

| File ứng dụng | Kiểu LP | Dispatcher **thực sự** được dùng | Cách dựng |
|---|---|---|---|
| `apps/synchronous_sequential_app.py` | `SimpleLP(BkSysLogicalProcess)` | `SequentialEventDispatcher` | Qua `Simulation` |
| `apps/distributed_sequential_app.py` | `BkSysCoSimpleLP(BkSysCoLogicalProcess)` | `BkSysCoEventLoop` *(dù cấu hình ghi `distributed_sequential`)* | Qua `Simulation` |
| `scenarios/coroutine_network_sim.py` | `BkSysCoSocketLP`, `BkSysCoAppLP` | `BkSysCoEventLoop` | Dựng tay, không dùng `Simulation` |

Cả ba file đều theo cùng một khuôn:

1. **Định nghĩa State** (kế thừa `BkSysLogicalProcessState`).
2. **Định nghĩa LP** (kế thừa lớp LP, cài `handle_event`, và `initialize` hoặc `coroutine_run`).
3. **Hàm `create_...`** dựng mô phỏng.
4. **Hàm `run_..._demo`** gọi `run()` và in kết quả.

Ngược lại, `bkitevsim` không biết gì về `apps/` hay `scenarios/`.

---

### 3.2 `apps/synchronous_sequential_app.py` — LP đồng bộ, ring 4 node

#### Mô hình
4 LP xếp vòng (0→1→2→3→0). Mỗi LP lặp: **COMPUTE** (tính 0.05 đơn vị thời gian) rồi gửi **MESSAGE** cho LP kế tiếp. LP nhận MESSAGE thì xử lý 0.02.

#### Các hàm

| Hàm | Làm gì | Dùng gì của `bkitevsim` |
|---|---|---|
| `SimpleLPState` | Thêm 3 bộ đếm `compute_count`, `messages_sent`, `messages_received` | Kế thừa `BkSysLogicalProcessState` |
| `SimpleLP.__init__(lp_id, num_lps, lookahead, max_computes, **kwargs)` | Tạo state, gọi `super().__init__(lp_id, state)` | `BkSysLogicalProcess.__init__` |
| `SimpleLP.initialize()` | Gửi `COMPUTE(step=0)` tại `t=0` tới **chính nó** | `Event`, `send_event` |
| `SimpleLP.handle_event(event)` | Gán `local_virt_time = event.timestamp`, rồi rẽ nhánh `COMPUTE` hoặc `MESSAGE` | Được dispatcher gọi |
| `SimpleLP._handle_compute(event)` | `compute_count += 1`; `elapse_virt_time(0.05)`; gửi `MESSAGE` đến `(lp_id+1) % num_lps` tại `LVT + lookahead`; nếu `step < max_computes-1` thì gửi `COMPUTE(step+1)` cho chính nó tại `LVT + lookahead` | `elapse_virt_time`, `send_event`, `Event` |
| `SimpleLP._handle_message(event)` | `messages_received += 1`; `elapse_virt_time(0.02)`; chỉ log (không gửi gì thêm) | `elapse_virt_time` |
| `SimpleLP.get_statistics()` | Trả dict thống kê của LP | `Simulation.get_statistics()` sẽ gọi hàm này |
| `create_sync_example_with_simulation(...)` | Tạo `SimulationOptions(dispatcher="sequential")`, `Simulation(options, models={"SimpleLP": SimpleLP})`, rồi `create_lp(...)` cho 4 LP | `Simulation`, `SimulationOptions` |
| `run_sync_demo()` | Gọi `sim.run()`, in `events_processed`, `wall_time`, và thống kê từng LP | `Simulation.run`, `get_statistics` |

> `import SequentialEventDispatcher` ở đầu file **không được dùng** (dispatcher được chọn gián tiếp qua chuỗi `"sequential"`).

#### Luồng gọi chi tiết

```mermaid
sequenceDiagram
    participant Demo as run_sync_demo
    participant Sim as Simulation
    participant D as SequentialEventDispatcher
    participant Q as LadderQueue
    participant LP as SimpleLP[0..3]

    Demo->>Sim: create_sync_example_with_simulation()
    Sim->>Sim: create_lp(i, "SimpleLP", num_lps, lookahead, max_computes) ×4
    Demo->>Sim: run()
    Sim->>D: _create_dispatcher() → SequentialEventDispatcher
    loop mỗi LP
        Sim->>D: register_lp(lp)
        D->>LP: lp.send_event = D.schedule_event
    end
    Sim->>D: run()
    D->>LP: initialize() (×4)
    LP->>D: send_event(COMPUTE t=0) → schedule_event
    D->>Q: push
    loop đến khi queue rỗng hoặc vượt end_time
        D->>Q: pop() (event nhỏ nhất)
        D->>LP: set_local_virt_time(ts); handle_event(event)
        LP->>D: send_event(...) → push vào queue
    end
    D->>LP: finalize() (×4)
    D-->>Sim: stats
    Sim-->>Demo: stats
    Demo->>Sim: get_statistics()
```

#### Diễn biến thực tế (đã chạy với `end_time=0.3, lookahead=0.1, max_computes=5`)

| Thời điểm | Sự kiện |
|---|---|
| `t=0.0` | Cả 4 LP xử lý `COMPUTE step 0`. Mỗi LP `elapse` LVT lên 0.05, rồi gửi `MESSAGE` đến `t=0.05+0.1=0.15` cho LP kế tiếp và `COMPUTE step 1` đến `t=0.15` cho chính nó |
| `t=0.15` | Tại mỗi LP có hai event cùng timestamp: `MESSAGE` (đến từ LP trước) và `COMPUTE step 1`. LP xử lý theo thứ tự đã `push` (FIFO). `COMPUTE step 1` sinh ra event ở `0.2+0.1 ≈ 0.30000000000000004` |
| Kết thúc | Các event đó có timestamp **lớn hơn** `0.3` do sai số số thực, nên vòng lặp thoát |

Kết quả thực tế: **12 event**, mỗi LP `computes=2, sent=2, recv=1`.

> Vì sao chỉ có 12 event mà không phải 20? `max_computes=5` nhưng `end_time=0.3` cắt mô phỏng sớm. Con số này phụ thuộc vào sai số số thực `0.2 + 0.1`, nên nếu đổi `end_time` thì kết quả có thể thay đổi bất ngờ.

---

### 3.3 `apps/distributed_sequential_app.py` — LP coroutine, ring 4 node

#### Mô hình
Giống app trên (ring 4 LP, COMPUTE rồi MESSAGE), nhưng:

- LP kế thừa `BkSysCoLogicalProcess` và có `coroutine_run()`.
- Khi nhận MESSAGE, LP **không** lên lịch COMPUTE tiếp ngay mà gửi cho chính nó event `MSG_PROCESSED` sau 0.02. Chỉ khi đó mới lên lịch COMPUTE tiếp. Mục đích là mô hình hóa việc "xử lý message làm trễ compute tiếp theo".
- Thời gian dùng `self._event_loop.current_time` (đồng hồ chung) thay vì LVT.

#### Các hàm

| Hàm | Làm gì | Dùng gì của `bkitevsim` |
|---|---|---|
| `BkSysCoSimpleLP.__init__` | Tạo state, gọi `super().__init__(lp_id, state, lookahead=...)` | `BkSysCoLogicalProcess.__init__` |
| `coroutine_run()` | Gửi `COMPUTE(step=0)` tại `t=0`. Sau đó vòng `while current_time < end_time`: nếu `compute_count >= max_computes` thì thoát, nếu không thì `await self.advance_time(0.1)` | `send_event`, `advance_time` (cầu nối tới `loop.advance_time`) |
| `handle_event(event)` | Rẽ nhánh `COMPUTE` / `MESSAGE` / `MSG_PROCESSED`; loại khác thì `super().handle_event` (đưa vào `_pending_events`) | Event loop gọi |
| `_handle_compute` | `compute_count += 1`; `elapse_virt_time(0.05)`; nếu chưa phải bước cuối thì gửi `MESSAGE` tại `current_time + lookahead` cho LP kế tiếp | `elapse_virt_time`, `send_event` |
| `_handle_message` | `messages_received += 1`; nhớ `seq` vào `_pending_compute_step`; gửi `MSG_PROCESSED` cho chính mình tại `current_time + 0.02` | `send_event` |
| `_handle_msg_processed` | Nếu `step < max_computes-1` thì gửi `COMPUTE(step+1)` tại `current_time + lookahead` | `send_event` |
| `get_statistics()` | Dict thống kê | `Simulation.get_statistics()` |
| `create_bksys_distributed_example_with_simulation` | Như app đồng bộ nhưng `dispatcher="distributed_sequential"` | `Simulation`, `SimulationOptions` |
| `run_bksys_distributed_demo()` | Chạy và in kết quả | |

#### Điểm quan trọng: dispatcher `distributed_sequential` **không được dùng**

Trong `Simulation._create_dispatcher()`, nhánh "có LP coroutine" được kiểm tra **trước**:

```python
has_coroutine_lps = any(isinstance(lp, BkSysCoLogicalProcess) for lp in self.lps.values())
if has_coroutine_lps:
    self.dispatcher = BkSysCoEventLoop(...)      # <- luôn chạy vào đây
elif dispatcher_type == "sequential": ...
elif dispatcher_type == "distributed_sequential": ...   # <- không bao giờ tới đây trong app này
```

Log thực tế xác nhận: dòng đầu in `using distributed_sequential dispatcher` (đọc từ options), nhưng dòng kế tiếp là `Starting coroutine event loop`. Nên `DistributedEventDispatcher` **không** chạy trong `apps/distributed_sequential_app.py`, và import của nó ở đầu file cũng không được dùng.

#### Luồng gọi chi tiết

```mermaid
sequenceDiagram
    participant Demo as run_bksys_distributed_demo
    participant Sim as Simulation
    participant L as BkSysCoEventLoop
    participant LP as BkSysCoSimpleLP[0..3]

    Demo->>Sim: create...with_simulation() → create_lp ×4
    Demo->>Sim: run()
    Sim->>L: _create_dispatcher() → BkSysCoEventLoop (vì có LP coroutine)
    loop mỗi LP
        Sim->>L: register_lp(lp) (lưu lp.coroutine_run, status READY)
        Sim->>LP: set_event_loop(L)
    end
    Sim->>L: run() → asyncio.run(_run_async)
    L->>LP: _create_lp_tasks(): create_task(coroutine_run())
    Note over L,LP: await sleep(0) cho các coroutine chạy tới lần await đầu tiên
    LP->>L: send_event(COMPUTE t=0) → schedule_event
    LP->>L: advance_time(0.1) → LP chuyển WAITING_TIME, đặt time waiter t=0.1
    loop vòng lặp chính
        L->>L: _process_events_at_current_time()
        L->>LP: handle_event(event) → LP gọi send_event(...)
        L->>L: không còn gì đến hạn và không LP READY → _advance_time_to_next_event()
        L->>LP: set_result cho future của time waiter → LP thức dậy, gọi advance_time(0.1) tiếp
    end
    L-->>Sim: stats
```

#### Diễn biến thực tế (đã chạy với `end_time=0.4`)

| Đồng hồ chung | Sự kiện |
|---|---|
| `0.00` | Cả 4 LP xử lý `COMPUTE step 0`, mỗi LP gửi `MESSAGE` tại `0.1` |
| `0.10` | 4 LP nhận `MESSAGE`, gửi `MSG_PROCESSED` tại `0.12` |
| `0.12` | 4 LP nhận `MSG_PROCESSED`, gửi `COMPUTE step 1` tại `0.22` |
| `0.22` | `COMPUTE step 1` rồi gửi `MESSAGE` tại `0.32` |
| `0.32`, `0.34` | `MESSAGE` rồi `MSG_PROCESSED`. `COMPUTE step 2` sẽ ở `0.44` > `end_time` nên không được xếp lịch xử lý |

Kết quả: **24 event**. Cuối cùng có cảnh báo `No events or timers left before end_time; stranded LPs: {}`, đây chỉ là cách báo "hết việc" (xem mục 4 về thông báo bị đảo).

---

### 3.4 `scenarios/coroutine_network_sim.py` — Socket ↔ App, dựng tay

#### Mô hình
Hai LP mô phỏng "gói tin mạng đến socket, socket đẩy (push) lên ứng dụng, ứng dụng xử lý rồi ACK về":

```mermaid
sequenceDiagram
    participant N as Mạng ngoài (sender_id=0)
    participant S as BkSysCoSocketLP (101)
    participant A as BkSysCoAppLP (202)
    N->>S: NETWORK_DATA @ t=0.05 / 0.12 / 0.20 / 0.30 / 0.40
    S->>A: APP_DATA @ t + 0.001
    A->>S: APP_ACK @ t + 0.001
```

#### Các hàm

| Hàm | Làm gì | Dùng gì của `bkitevsim` |
|---|---|---|
| `SocketEventType` (Enum) | 3 loại event: `NETWORK_DATA`, `APP_DATA`, `APP_ACK` | |
| `SocketState`, `AppState` | State có `buffer`, `max_buffer_size`, `stats` | `BkSysLogicalProcessState` |
| `BkSysCoSocketLP.__init__` | Lưu `app_lp_id`, `max_buffer_size`, danh sách `_scheduled_arrivals` | `BkSysCoLogicalProcess.__init__` |
| `BkSysCoSocketLP.add_arrival(ts, data)` | Thêm một gói tin dự kiến vào danh sách (rồi sắp xếp) | |
| `BkSysCoSocketLP.coroutine_run()` | Với mỗi arrival, tạo `Event(NETWORK_DATA, sender_id=0, receiver=self)` rồi `send_event`. Sau đó vòng `while current_time < end_time`: `await advance_time(0.1)` | `send_event`, `advance_time` |
| `BkSysCoSocketLP.handle_event` | `NETWORK_DATA` rồi `_handle_network_data`; `APP_ACK` rồi `_handle_app_ack`; loại khác thì lớp cha | |
| `_handle_network_data` | Nếu buffer chưa đầy: thêm vào, tăng `received`, lấy ra ngay, tăng `delivered`/`pushed`, gửi `APP_DATA` tại `current_time + lookahead` cho app. Nếu đầy: tăng `dropped` | `send_event`, `event_loop.current_time` |
| `_handle_app_ack` | Chỉ log | |
| `BkSysCoAppLP.__init__` | Lưu `socket_lp_id`, `max_events` | |
| `BkSysCoAppLP.coroutine_run()` | Vòng `while processed < max_events and current_time < end_time`: `await advance_time(0.1)` | `advance_time` |
| `BkSysCoAppLP.handle_event` | `APP_DATA` rồi `_handle_app_data` | |
| `_handle_app_data` | `processed += 1`; gửi `APP_ACK` tại `current_time + lookahead` cho socket | `send_event` |
| `create_bksys_network_sim(...)` | Tạo `BkSysCoEventLoop(end_time, bucket_width=0.001)`, 2 LP, thêm arrivals (mặc định 5 gói), `register_lp` cho cả hai, `set_event_loop` cho cả hai. Trả `(event_loop, socket_lp, app_lp)` | `BkSysCoEventLoop`, `register_lp`, `set_event_loop` |
| `run_network_demo()` | Gọi `event_loop.run()`, in stats | `BkSysCoEventLoop.run` |

**Khác biệt so với hai app:** scenario này **không dùng `Simulation`**, mà tự tạo `BkSysCoEventLoop`, tự gọi `register_lp` và `set_event_loop`. Vì vậy nó không bị ảnh hưởng bởi `_create_dispatcher`. Bên trong `Simulation.run()`, hai việc này cũng được làm tự động.

> Dòng `from bkitevsim.dispatchers import SequentialEventDispatcher` trong file này cũng không được dùng.

#### Luồng gọi chi tiết

```mermaid
sequenceDiagram
    participant Demo as run_network_demo
    participant F as create_bksys_network_sim
    participant L as BkSysCoEventLoop
    participant S as SocketLP(101)
    participant A as AppLP(202)

    Demo->>F: create(socket=101, app=202, end_time=1.0, arrivals)
    F->>L: BkSysCoEventLoop(end_time=1.0, bucket_width=0.001)
    F->>S: BkSysCoSocketLP(...) + add_arrival ×5
    F->>A: BkSysCoAppLP(...)
    F->>L: register_lp(socket), register_lp(app)
    F->>S: set_event_loop(L)
    F->>A: set_event_loop(L)
    Demo->>L: run()
    L->>S: create_task(coroutine_run)
    L->>A: create_task(coroutine_run)
    S->>L: send_event(NETWORK_DATA @0.05 … @0.40) ×5
    loop mỗi arrival
        L->>S: handle_event(NETWORK_DATA)
        S->>L: send_event(APP_DATA @+0.001)
        L->>A: handle_event(APP_DATA)
        A->>L: send_event(APP_ACK @+0.001)
        L->>S: handle_event(APP_ACK)
    end
    L-->>Demo: stats
```

#### Kết quả thực tế
- 15 event (5 NETWORK_DATA + 5 APP_DATA + 5 APP_ACK).
- Socket: `received=5, delivered=5, dropped=0, pushed=5`. App: `processed=5`.

#### Điều quan sát được khi chạy
Mô phỏng chạy tới sát `end_time` (đồng hồ ảo kết thúc ở `0.9999999999999999`), chứ không dừng ngay sau gói cuối. Lý do:

- `BkSysCoSocketLP.coroutine_run` định dùng biến `arrivals_processed` để thoát sớm, nhưng biến này **không bao giờ được tăng** (luôn bằng 0).
- `BkSysCoAppLP` chờ `processed >= 10` nhưng chỉ có 5 gói, nên cũng chạy đến cuối.
- Cuối cùng, hai coroutine đều đang chờ mốc ≈ `1.0999…` (> `end_time`), nên `_advance_time_to_next_event` trả `False` và vòng lặp thoát. Hai LP vẫn ở trạng thái `READY` và bị `cancel()` ở khối `finally`.

---

### 3.5 Tóm tắt: `bkitevsim` cung cấp gì cho từng chỗ

| Thứ `bkitevsim` cung cấp | `apps/synchronous` | `apps/distributed` | `scenarios/network` |
|---|:-:|:-:|:-:|
| `Event` | ✅ | ✅ | ✅ |
| `BkSysLogicalProcessState` | ✅ | ✅ | ✅ |
| `BkSysLogicalProcess` (lớp cha LP) | ✅ | gián tiếp | gián tiếp |
| `BkSysCoLogicalProcess` (lớp cha LP coroutine) | ❌ | ✅ | ✅ |
| `Simulation` + `SimulationOptions` | ✅ | ✅ | ❌ |
| `SequentialEventDispatcher` | ✅ (gián tiếp) | ❌ | ❌ |
| `DistributedEventDispatcher` | ❌ | ❌ *(chỉ import)* | ❌ |
| `BkSysCoEventLoop` | ❌ | ✅ (tự được chọn) | ✅ (tạo trực tiếp) |
| `LadderQueue` | ✅ (trong dispatcher) | ✅ (qua `PriorityQueue`) | ✅ (qua `PriorityQueue`) |
| `advance_time` | ❌ | ✅ | ✅ |
| `wait_for`, `wait_until`, `wait_for_multiple`, `register_handler` | ❌ | ❌ | ❌ *(không demo nào dùng)* |

### 3.6 Cách chạy

```bash
cd /Users/leuyentran/Documents/SPE-261
python3 -m apps.synchronous_sequential_app
python3 -m apps.distributed_sequential_app
python3 -m scenarios.coroutine_network_sim
```

Hoặc dùng target trong `Makefile`: `app-synchronous`, `app-distributed`, `scenario-coroutine`.

---

## 4. Các điểm bất thường phát hiện khi đọc code

Đây là các quan sát, tôi **chưa sửa gì** trong code. Mức độ ảnh hưởng đối với demo hiện tại được ghi ở cột cuối.

| # | Vị trí | Vấn đề | Ảnh hưởng hiện tại |
|---|---|---|---|
| 1 | `ladder_queue.py` (`_get_bucket_index`, `pop`) | `% num_buckets` làm timestamp ≥ `num_buckets × bucket_width` quay vòng, `pop` ra sai thứ tự (đã kiểm chứng: `5.0, 1030.0, 1000.0`) | Không gặp ở demo (thời gian < 10). Sẽ sai với mô phỏng dài |
| 2 | `logical_coProcess.py` `wait_for_event` | Khi timeout, code `raise EVENT_TIMEOUT_ERROR(...)` nhưng tên này **không tồn tại** (đã kiểm chứng) nên gây `NameError` | Không demo nào dùng `timeout` |
| 3 | `logical_coProcess.py` `_run_async` | Thông báo bị đảo: `if alive_lps:` in "All LPs terminated" còn `else` in "stranded LPs". Thực tế ngược lại | Chỉ gây hiểu nhầm khi đọc log |
| 4 | `logical_coProcess.py` `stats` | `context_switches` và `coroutines_scheduled` không bao giờ tăng (log luôn `Switches: 0`) | Chỉ là số liệu sai |
| 5 | `logical_coProcess.py` `_process_events_at_current_time` | Lỗi trong `handle_event` bị bắt và log, **không ném lại**, khác với `SequentialEventDispatcher` | Lỗi trong LP có thể bị che |
| 6 | `simulation.py` `_create_dispatcher` | LP coroutine luôn ép dùng `BkSysCoEventLoop`, bỏ qua `options.dispatcher`. Log vẫn in tên dispatcher từ options | `apps/distributed_sequential_app.py` thực tế không dùng `DistributedEventDispatcher` |
| 7 | `scenarios/__init__.py` | Export `CoroutineSocketLP`, `CoroutineAppLP`, `create_coroutine_network_sim`, nhưng file thật có tên `BkSysCoSocketLP`, `BkSysCoAppLP`, `create_bksys_network_sim`. Đã kiểm chứng `from scenarios import CoroutineSocketLP` bị `ImportError` | Chỉ lỗi khi import từ package. `python -m scenarios.coroutine_network_sim` vẫn chạy |
| 8 | `scenarios/coroutine_network_sim.py` | `arrivals_processed` không bao giờ tăng nên socket không thoát sớm | Mô phỏng chạy sát `end_time` |
| 9 | `core/__init__.py` ↔ `queues/` | Import vòng. `import bkitevsim.queues` trước `bkitevsim.core` bị `ImportError` | Không gặp nếu import `core` trước |
| 10 | `sequential_eventdispatcher.py` | `DistributedEventDispatcher.schedule_event` có nhánh đẩy event vào queue chung, nhưng `run()` của lớp này không bao giờ đọc queue chung | Không gặp vì LP nào cũng có queue riêng |
| 11 | `sequential_eventdispatcher.py` `run` | Event đầu tiên vượt `end_time` bị `pop` rồi `break`, nên bị mất | Vô hại vì mô phỏng dừng |
| 12 | Type hint `LogicalProcess` | Nhiều chỗ (`simulation.py`, dispatcher) ghi `LogicalProcess` nhưng lớp thật là `BkSysLogicalProcess` | Không lỗi nhờ `from __future__ import annotations` |
| 13 | `apps/synchronous_sequential_app.py` | Kết quả phụ thuộc sai số số thực (`0.2 + 0.1 > 0.3`), nên số event có thể đổi bất ngờ khi chỉnh tham số | Chỉ ảnh hưởng độ tin cậy khi đối chiếu số liệu |

> Đính chính một nhận xét ở câu trả lời trước của tôi: tôi từng viết "`Event` chỉ so sánh theo `timestamp`". Chính xác hơn là `Event` so sánh theo `(timestamp, sender_id, receiver_id, event_type)`, nhưng `LadderQueue` thêm `entry_count` vào tuple nên không bao giờ chạm tới phép so sánh `Event`. Thứ tự các event cùng timestamp là FIFO.
