# SPE-CC-005, giai đoạn 2: request server bất đồng bộ

Đo và mô phỏng một request server theo 3 cơ chế (event loop Python 3.12, kernel thread Python 3.13 tắt GIL,
virtual thread Java). Hệ thật nằm ở `servers/` và `client/`; mô phỏng DES dùng `bkitevsim` ở
`scenarios/request_server_sim.py`. **Mục lục tài liệu và thứ tự đọc: `docs/README.md`.** Giải thích code:
`docs/CODE_GUIDE.md`; luồng gọi hàm và bảng đối chiếu yêu cầu: `docs/flow.md`.

## 4 lệnh chạy (từ thư mục gốc)

```
make test                            # verification simulator và ANOVA (29 test, khoảng 4-5 phút)
make smoke                           # kiểm tra hệ đo: 1 ô ngắn mỗi cơ chế + sim + phân tích, ghi vào /tmp/spe_smoke
make real-matrix && make sim-matrix  # lưới chính thức vào data/real và data/sim (chạy dài)
make analysis                        # bảng (a)-(d) và biểu đồ vào data/report/report.md
```

- `make test` phải kết thúc bằng `OK`; nếu đỏ thì dừng.
- `make smoke`: dòng `sanity` cần `lost: 0`, `disorder: 0`, `max_cpu_overlap` ≤ c, `s_mean` gần 20. Cơ chế 2 cần
  `python3.13t`; nếu thiếu, lệnh của nó báo lỗi và được bỏ qua.
- Xem trước thời gian: `python3 -m experiments.run_matrix --mode real --estimate`.
- Mặc định chạy c = 1, 2, 4. c = 8 chạy sau bằng `make real-matrix ARGS="--c 8"` (và tương tự cho sim); kết quả
  ghi là giới hạn phần cứng (máy 6 core vật lý), không dùng làm bằng chứng validation.
- Kiểm transient: `make analysis ARGS="--transient"` trên `data/real`; knee phải nằm trước `warmup_s` (10 s).
- Tùy chọn của `run_matrix` (truyền qua `ARGS="..."`): `--only <mechanism…>`, `--c <c…>`, `--rho-offered <x…>`,
  `--reps N`, `--force`, `--estimate`, `--config`, `--data`.
- Yêu cầu: Python 3.12 (chỉ thư viện chuẩn; `scipy`, `matplotlib` tùy chọn), `python3.13t` cho cơ chế 2, Java 21
  cho cơ chế 3 (phiên đo dùng Temurin 21.0.13.1). Cài đặt và cách đọc report: `docs/USER_MANUAL.md`.

---

# BkSys - BkiTevSim Simulation Framework

**BkiTevSim - System Performance Evaluation Simulation for Course CO3007**

---

## Overview

BkitEvsim is a simulation framework designed for system performance evaluation and simulation. Built for HCMC University of Technology (VNU-HCM) Course CO3007, this framework provides both synchronous and coroutine-based simulation capabilities with multiple dispatcher options.

### Build Targets
```bash
# Build and run all examples
make examples

# Run coroutine network simulation
make examples-coro

# Run distributed sequential dispatcher app
make examples-distributed

# Run simple synchronous app (no asyncio)
make examples-sync
```

### Individual Example Commands
```bash
# Network simulation (coroutine-based)
python3 -m scenarios.coroutine_network_sim

# Distributed sequential dispatcher (coroutine)
python3 -m apps.distributed_sequential_app

# Synchronous sequential dispatcher (sync)
python3 -m apps.synchronous_sequential_app
```

## Usage Examples

### Creating a Synchronous LP
```python
from bkitevsim.core import Event, BkSysLogicalProcess, BkSysLogicalProcessState

class MyLP(BkSysLogicalProcess):
    def initialize(self):
        event = Event(timestamp=0.0, sender_id=self.lp_id, 
                     receiver_id=self.lp_id, event_type="COMPUTE", payload={"step": 0})
        self.send_event(event)
    
    def handle_event(self, event):
        self.local_virt_time = event.timestamp
        # Process event...
```

### Creating a Coroutine LP
```python
from bkitevsim.core import Event, BkSysCoLogicalProcess, BkSysLogicalProcessState

class MyCoLP(BkSysCoLogicalProcess):
    async def coroutine_run(self):
        event = Event(timestamp=0.0, sender_id=self.lp_id, 
                     receiver_id=self.lp_id, event_type="START", payload={})
        self.send_event(event)
        
        while self._event_loop and self._event_loop.current_time < self._event_loop.end_time:
            event = await self.wait_for("COMPUTE")
            # Process event...
            await self.advance_time(0.1)
```

## License

This project is licensed under the terms specified in [LICENSE](LICENSE) - educational use only for course CO3007 at HCMC University of Technology.

---

**Copyright (C) 2026 pdnguyen of HCMC University of Technology VNU-HCM**

*BkitEvsim - System Performance Evaluation Simulation for Course CO3007*