# Mục lục tài liệu và thứ tự đọc — SPE-CC-005, giai đoạn 2

Cập nhật 28/11/2026. File này cho biết repo có gì, mỗi file dùng để làm gì, và nên đọc theo thứ tự nào.

---

## 1. Bản đồ repo

| Thư mục / file | Của ai | Vai trò |
|---|---|---|
| `bkitevsim/` | thầy, **không sửa** | framework DES: `Event`, LP, `BkSysCoEventLoop`, `LadderQueue` |
| `apps/`, `scenarios/coroutine_network_sim.py`, `scenarios/__init__.py` | thầy | ví dụ mẫu; code nhóm không dùng, chỉ học phong cách |
| `scenarios/request_server_sim.py` | nhóm | **simulator DES** của request server: 5 LP |
| `common/` | nhóm | contract chung giữa hệ thật và sim: giao thức, CSV, seed, sampler, `summarize` |
| `servers/` | nhóm | **3 server thật**: eventloop (Python 3.12), threads (Python 3.13t), virtual thread (Java 21) |
| `client/` | nhóm | load generator open loop, ghi CSV |
| `experiments/` | nhóm | `config.json` (tham số) và `run_matrix.py` (chạy lưới thật hoặc sim, sanity) |
| `analysis/` | nhóm | công thức giải tích, thống kê, report (bảng a–d, biểu đồ, `--transient`, `--evidence`) |
| `tests/` | nhóm | 29 test (`make test`): verification của simulator, công thức, sanity, ANOVA; là bằng chứng cho Đề §6.3 |
| `data/` | sinh ra khi chạy | `real/` và `sim/` (140 + 140 CSV), `report/`, `report_before_fix/` (số trước khi sửa mô hình, dùng trong RESULTS mục 8), `run_logs/` |
| `Makefile` | thầy + nhóm | target của thầy, cộng `test`, `smoke`, `real-matrix`, `sim-matrix`, `analysis`, `scenario-request-server` |
| `README.md` (gốc) | thầy + nhóm | 4 lệnh chạy ở đầu, phần sau là README gốc của framework |
| `THEORY.md` | nhóm | **nguồn lý thuyết duy nhất** (slide và Jain), mã `[T-x.y]` |
| `report/`, `.github/workflows/report.yml` | nhóm | báo cáo LaTeX và CI build PDF (ngoài phạm vi code) |
| `Answers.md`, `docs/project_README.md`, `docs/design/` | nhóm, cũ | Phase 1 cũ về AI accelerator (NPU). **Không dùng** cho request server; giữ lại theo quyết định nhóm |
| `docs/assignment/hk261_BKsyspeEvsim.pdf` | thầy | đề bài |

## 2. Tài liệu trong `docs/`: chứa gì, dùng khi nào

| File | Chứa gì | Dùng khi |
|---|---|---|
| `README.md` (file này) | mục lục, thứ tự đọc | bắt đầu |
| `USER_MANUAL.md` | cài Python 3.12, 3.13t, Java 21; 4 lệnh; chạy lưới an toàn; dọn máy; cách đọc report; thư mục dữ liệu; lỗi thường gặp | cần **chạy** hệ thống; đưa vào zip nộp (user manual của §6.2) |
| `diagrams/architecture.md` | sơ đồ toàn hệ thống, luồng CSV, topology 5 LP, bảng 3 cơ chế | cần **bức tranh tổng thể**; hình cho báo cáo |
| `diagrams/class.md` | sơ đồ lớp `common/`, simulator, `analysis/` | hình cho báo cáo; tra lớp và hàm |
| `diagrams/sequence.md` | 1 request ở hệ thật (6 mốc đo) và trong sim (các event, có số) | hiểu **một request đi qua hệ thống** như thế nào |
| `CODE_GUIDE.md` | giải thích từng module, vì sao viết như vậy, bảng test, call graph, 17 câu hỏi người chấm có thể hỏi, giới hạn; Phụ lục A (contract), Phụ lục B (máy đo) | **hiểu sâu code**, chuẩn bị vấn đáp |
| `flow.md` | luồng gọi hàm; bảng đối chiếu yêu cầu (mục 0); nhật ký thay đổi R2–R6 kèm lý do | tra "ai gọi ai"; biết code đã đổi gì và vì sao |
| `CONSTANTS.md` | mọi số cứng trong code, loại cơ sở A–E, bằng chứng từ 140 ô; mục cuối "Bảng tham số cho báo cáo" | trả lời "số này lấy ở đâu"; chép bảng tham số vào báo cáo |
| `RESULTS.md` | kết quả lưới: log, transient, bảng (a)(b)(c), biểu đồ; mục 8: sau khi sửa mô hình, đo khoảng trống giữa hai lần `burn`, kiểm cửa sổ [22, 70) | **viết phần kết quả và validation** của báo cáo |
| `BKITEVSIM_GUIDE.md` | giải thích chi tiết framework `bkitevsim` của thầy | tham khảo, khi cần tra framework |

## 3. File code của nhóm: mỗi file làm gì

| File | Vai trò trong luồng chạy |
|---|---|
| `common/spec.py` | giao thức, `CSV_FIELDS`, `stream_seed`, `grid`, `burn` và `calibrate` (CPU work) |
| `common/rng.py` | sampler `Const`, `Exp`, `Empirical`, mỗi biến một dòng seed |
| `common/records.py` | `write_csv`, `read_csv`, `quantile`, `summarize` (metric), `max_overlap` |
| `servers/eventloop_py312/server.py` | cơ chế 1: asyncio, 1 thread |
| `servers/threads_py313/server.py` | cơ chế 2: thread mỗi connection + `ThreadPoolExecutor(c)`, GIL tắt |
| `servers/virtual_java21/Server.java` | cơ chế 3: virtual thread, c carrier |
| `client/loadgen.py` | Poisson open loop, 1 connection mỗi request, ghi CSV một lần |
| `experiments/config.json` | tham số thí nghiệm |
| `experiments/run_matrix.py` | chạy lưới: bật server, chạy client, `sanity`; hoặc gọi simulator |
| `scenarios/request_server_sim.py` | simulator: ClientLP → SocketLP → (đọc) → IOWaitLP → CPULP → CollectorLP; `trace_values`, `simulate_cell` |
| `analysis/theory.py` | M/M/1, M/M/c, M/M/∞, M/D/1, tandem |
| `analysis/stats.py` | CI, batch means, CI hiệu không ghép cặp, initial data deletion |
| `analysis/compare.py` | report (a)–(d), `--transient`, `--evidence`, `--factors` (phân bổ biến thiên, ANOVA) |
| `tests/test_*.py` | verification: tính tay, so lý thuyết, consistency, anti-bugging |

---

## 4. Thứ tự đọc

### Lộ trình A: hiểu nhanh và chạy được (khoảng 1 giờ)

1. `README.md` ở gốc, phần "4 lệnh chạy".
2. `docs/diagrams/architecture.md`: nhìn bức tranh tổng thể.
3. `docs/diagrams/sequence.md`: một request ở hệ thật và trong sim.
4. `docs/USER_MANUAL.md`: cài đặt, chạy, đọc report.
5. `docs/RESULTS.md` mục 7 (kết luận) và mục 8.6 (kết luận cập nhật).

### Lộ trình B: hiểu sâu code để vấn đáp (khoảng nửa ngày)

Đọc tài liệu và code xen kẽ, theo đúng chiều dữ liệu chảy:

1. `docs/CODE_GUIDE.md` §1 (bài toán, verify → validate) và §2 (cấu trúc thư mục).
2. **Contract chung:** `common/spec.py` → `common/rng.py` → `common/records.py`, kèm `CODE_GUIDE` §6 và Phụ lục A.
3. **Hệ thật:** `servers/eventloop_py312/server.py` → `servers/threads_py313/server.py` → `servers/virtual_java21/Server.java`, kèm `CODE_GUIDE` §3–4. Tiếp theo `client/loadgen.py` (§5).
4. **Chạy thí nghiệm:** `experiments/config.json` → `experiments/run_matrix.py` (§8).
5. **Simulator:** `scenarios/request_server_sim.py`, đọc từ trên xuống. Kèm `CODE_GUIDE` §7, `docs/diagrams/class.md` mục 2, và `docs/BKITEVSIM_GUIDE.md` nếu cần tra framework.
6. **Phân tích:** `analysis/theory.py` → `analysis/stats.py` → `analysis/compare.py` (§9).
7. **Test:** `tests/test_common.py` → `tests/test_theory.py` → `tests/test_sim.py` → `tests/test_matrix.py` (§10).
8. `docs/flow.md`: call graph và lý do của từng thay đổi (R2–R9).
9. `CODE_GUIDE` §13 (câu hỏi người chấm) và §14 (giới hạn).

### Lộ trình C: viết báo cáo và nộp bài

1. `THEORY.md` §3: 10 bước đánh giá hiệu năng, khung cho Part 3.
2. `docs/CONSTANTS.md` mục cuối: bảng tham số.
3. `docs/RESULTS.md`: kết quả, validation (mục 4, 8), biểu đồ (mục 6.1), phân bổ biến thiên và ANOVA (mục 9), giới hạn.
4. `docs/diagrams/`: hình cho báo cáo.
5. `docs/CODE_GUIDE.md` Phụ lục B: môi trường đo.
