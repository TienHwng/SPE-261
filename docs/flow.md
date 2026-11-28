# Luồng gọi hàm — SPE-CC-005, giai đoạn 2

Hàm nào gọi hàm nào và làm gì. Cập nhật file này mỗi khi sửa code. Mục lục mọi tài liệu và thứ tự đọc ở `docs/README.md`. Tài liệu khác:
- `docs/CODE_GUIDE.md` Phụ lục A, B: contract và môi trường đo;
- đầu `README.md`: 4 lệnh chạy;
- `docs/USER_MANUAL.md`: các bước chạy từ cài đặt tới report;
- `docs/CONSTANTS.md`: cơ sở của mọi số cứng;
- `docs/RESULTS.md`: kết quả lưới c = 1, 2, 4;
- `docs/diagrams/`: sơ đồ Mermaid.

## 0. Đối chiếu yêu cầu (R1, 27/11/2026)

Chuẩn: đề `docs/assignment/hk261_BKsyspeEvsim.pdf` (repo không có file `hk261_dasyn_asspe.pdf`) và mail giảng viên 19/11, 23/11.

| Yêu cầu | Đáp ứng ở | Trạng thái |
|---|---|---|
| Hệ thật tách khỏi mô phỏng DES | `servers/`, `client/` (thật) và `scenarios/request_server_sim.py` (DES) không import lẫn nhau | ✓ |
| Không làm 6 loại queue, dùng hệ mặc định | `analysis/theory.py` chỉ có M/M/1, M/M/c, M/M/∞, M/D/1 làm đối chiếu | ✓ |
| Cơ chế 1: Python 3.12, `asyncio.start_server`, StreamReader/Writer | `servers/eventloop_py312/server.py` `serve.handle` | ✓ (đã chạy smoke) |
| Cơ chế 2: Python 3.13 tắt GIL, pool c thread | `servers/threads_py313/server.py` (`ThreadPoolExecutor(c)`, `gil_enabled`) | ✓ Đã chạy lưới c = 1, 2, 4 bằng Python 3.13.17 free-threaded (`python3.13t -X gil=0`) |
| Cơ chế 3: Java 21, `ServerSocket` + `newVirtualThreadPerTaskExecutor`, `parallelism=c` | `servers/virtual_java21/Server.java` | ✓ Đã chạy lưới c = 1, 2, 4 bằng Java 21.0.13.1 (Temurin) |
| Bước 1: connection, network_data → socket → app_data | client `one_request`; mỗi server đọc `"<req_id>\n"` | ✓ |
| Bước 2: chờ d_io = 100 ms không block | asyncio timer / thread sleep riêng / virtual thread unmount | ✓ |
| Bước 3: CPU s_cpu = 20 ms | `burn` + `calibrate` (Python và Java) | ✓ (R3: ô Java c=2, λ=20 chạy lại bằng `make smoke` cho s_mean = 20.68 ms, không tái hiện được lỗi 6.7 ms) |
| Bước 4: trả kết quả, đóng connection | `reply_line` / `out.write`, đóng socket | ✓ |
| Bước 5: timestamp t_recv, t_cpu_start, t_cpu_end, t_reply | server trả 5 mốc (thêm `t_io_end`) | ✓ |
| Load generator dùng chung, asyncio, open loop, exp(λ), 1 connection/request, cùng máy | `client/loadgen.py` (`127.0.0.1`) | ✓ |
| CSV đúng thứ tự cột chuẩn, cột phụ để sau | `common/spec.py` `CSV_FIELDS`; client sắp lại trong `one_request`, sim trong `job_rows` | ✓ Đã sửa (R2): `t_io_end` ở cuối |
| Summary: throughput, mean + p95 response, mean waiting, mean service | `common/records.py` `summarize` | ✓ |
| DES: LP Client (λ), Socket, IOwait (d_io), CPU (c), Collector; NETWORK_DATA / APP_DATA / APP_ACK | `ClientLP`, `SocketLP`, `IOWaitLP`, `CPULP`, `CollectorLP` | ✓ Đã sửa (R3): `SocketLP` có trễ `d_net`; bước đọc chờ CPU ở eventloop và Java |
| Service time của sim lấy từ run λ nhỏ nhất | `make_sampler` + `trace_values` (`sim_service = "empirical"`) | ✓ (đọc `real/` cạnh thư mục sim; cần có số đo thật trước) |
| Quy trình đo → sim → verification → validation | `run_matrix --mode real/sim`, `tests/test_sim.py`, `analysis.compare` (b) | ✓ |
| Lưới c=1,2,4,8 | `experiments/config.json` `mechanisms` (36 ô/rep) | ✓ Đã sửa (R2): chạy mặc định `c_default = [1, 2, 4]`; c=8 bằng `--c 8`, đánh dấu `⚠hw` (6 core vật lý) |
| Cột theory đúng từng c | `compare.summary_table`: `reference(..., deterministic_service = c == 1)` | ✓ Đã sửa (R2): c=1 M/D/1; c>1 M/M/c (Erlang C) nhãn "M/M/c approx.", không phải tiêu chí PASS |
| Đề §5.1: tách thời gian mô phỏng khỏi wall-clock | sim chạy theo đồng hồ ảo của `BkSysCoEventLoop` (ms) | ✓ |
| Đề §6.2: Phase 1 submission, architecture and class diagrams, workload, experiments, validation and evaluation, user manual | `docs/diagrams/` (architecture, class, sequence), `docs/USER_MANUAL.md`, `docs/RESULTS.md` | ✓ sơ đồ và user manual đã có (R4); phần văn bản báo cáo nhóm tự viết |

### Thay đổi R2 (27/11/2026)

- CSV: `t_io_end` dời ra cuối; `make smoke` sinh lại dữ liệu theo thứ tự mới, `data/smoke/` cũ đã xoá.
- `analysis/compare.py`: cột theory theo từng c; bỏ `r_client_mean` khỏi validate; cờ `⚠hw` theo `physical_cores`.
- `scenarios/request_server_sim.py`: `trace_values` đọc `real/` cạnh thư mục sim (trước đây luôn đọc `data/real`).
- `experiments/run_matrix.py`: lọc c theo `--c` hoặc `c_default`; bỏ bộ lọc cơ chế 1 thừa (lưới đã chỉ có c=1).
- Makefile: thêm `smoke` và `analysis`; giữ nguyên target của thầy (`report` vẫn build LaTeX).
- Tài liệu: gộp `docs/contract.md` và `docs/run.md` vào `README.md` và `docs/CODE_GUIDE.md` (Phụ lục A, B).
- Test: bỏ 4 test phụ (còn 23); `test_seed_independence` so bằng `repr`.
- Code (docstring, comment, thông báo lỗi, output) không còn mã trích dẫn `[T-x.y]`, `[§x]`, `THEORY §x` theo yêu cầu của nhóm; tài liệu trong `docs/` vẫn giữ mã để tra lý thuyết.

### Thay đổi R3 (28/11/2026)

- **Việc 1, mô hình đọc request (phương án A, duyệt 28/11/2026; không làm phương án B):**
  - Thay đổi:
    - thêm `SocketLP` (delay IS `d_net`);
    - eventloop và Java: bước đọc vào hàng FIFO chung của `CPULP` với thời gian phục vụ 0;
    - threads: đọc ngay sau `d_net`;
    - `t_recv_client = t_reply`;
    - bảng (b) validate thêm `r_client_mean`.
  - Lý do:
    - `d_net` hiện thực Socket LP ↔ bước 1 trong spec (dựa trên `scenarios/coroutine_network_sim.py`), giá trị lấy từ trace ở λ nhỏ nhất.
    - Bước đọc chờ CPU rảnh: dựa trên `recv@busy` = 0 % ở 16/16 ô eventloop và Java.
    - Bước đọc không giữ CPU: dựa trên việc threads cũng mất khoảng 1 ms mà không dùng chung CPU.
    - `t_recv_client = t_reply`: dựa trên `post` = 0,18–0,26 ms.
  - Không thêm thành phần nào khác ngoài các mục trên.
  - **Kết quả (28/11):**
    - 26/26 test OK; sim 140/140 ô qua `check_run`.
    - FAIL của `r_server` giảm từ 24 xuống 20.
    - `r_client_mean` PASS 17/28.
    - Kết luận gần như không đổi khi dùng cửa sổ [22, 70).
    - Chi tiết ở `docs/RESULTS.md` mục 8.
- **Việc 2:** `analysis/compare.py` có thêm `--evidence`, in số liệu cho `docs/CONSTANTS.md`:
  - knee transient (`knee`, `KNEE_TOL` = 2 %);
  - `r_client` lớn nhất so với `drain_s`, và tổng `lost`;
  - h/mean của CI `r_server_mean` (`PRECISION` = 10 %);
  - khoảng `s_mean` mỗi run;
  - lag của client, đọc từ `data/run_logs/real_all.log`.

  Sau khi có số liệu (28/11):
  - `docs/CONSTANTS.md`: 6 tham số chuyển sang loại C, kèm số đo; thêm mục "Bằng chứng từ 140 ô thật" và mục cuối "Bảng tham số cho báo cáo" (3 nhóm).
  - Comment `SIM_JOBS_PER_S` sửa, giá trị 8 000 giữ nguyên.
  - `docs/RESULTS.md` mục 2 sửa kết luận knee.
- **Việc 3:** `plot(real, sim, cfg, out, metric)` vẽ 2 hình, `r_vs_rho.png` (r_server) và `r_client_vs_rho.png`:
  - nét mảnh (lw 1, ms 3, capsize 2);
  - x lệch theo cơ chế (`OFFSET` ±0,008), sim lệch thêm `SIM_SHIFT` = 0,003;
  - real nét liền chấm đặc, sim nét đứt chấm rỗng;
  - một legend chung dưới hình.

### Thay đổi R4 (28/11/2026): tài liệu nộp bài, không sửa mô hình

- **Sơ đồ** (`docs/diagrams/`), vẽ theo code hiện có, không thêm thành phần:
  - `architecture.md`: toàn hệ thống, luồng CSV, topology 5 LP, bảng 3 cơ chế;
  - `class.md`: `common/`, simulator, `analysis/`;
  - `sequence.md`: 1 request ở hệ thật và trong sim, theo đúng ca tính tay của `TestReadStep`.
- **`docs/USER_MANUAL.md`:** cài đặt, 4 lệnh, cách đọc report, thư mục dữ liệu, lỗi thường gặp. Lấy từ `README.md` và `docs/run_steps.md`, bỏ đường dẫn `/Users/...`.
- **`docs/SUBMISSION_CHECKLIST.md`:** Đề §6.2 và 10 bước Part 3 → file trong repo, kèm phần nhóm còn phải viết. Chưa đối chiếu được nguyên văn PDF.
- **Sửa nhỏ để khớp code:**
  - `README.md`: 26 test, Java 21 (Temurin 21.0.13.1);
  - `docs/run_steps.md`: 26 test, bảng (b) có `r_client_mean`, 2 biểu đồ.
- **Đo khoảng trống giữa hai lần `burn`** (c = 1, chỉ khi có hàng đợi; lệnh chỉ đọc `data/real`, không sửa code). Đã ghi ở `docs/RESULTS.md` mục 8.3:
  - khoảng trống của eventloop 0,16–0,29 ms, tải tăng thêm khoảng 0,01, nên H1 bị bác;
  - eventloop đọc 0,00–0,02 request mỗi khoảng trống, so với Java 0,13–0,68, nên H2 (asyncio không FIFO) được ủng hộ gián tiếp.
- **Chưa làm:** `docs/CODE_GUIDE.md` vẫn mô tả mô hình 4 LP cũ (ghi trong checklist mục 4).

### Thay đổi R5 (28/11/2026): checklist theo nguyên văn đề

- `docs/SUBMISSION_CHECKLIST.md` viết lại theo nguyên văn §6.1, §6.2, §6.3, §7.2 do nhóm cung cấp, thêm cột "bằng chứng cho §6.3".
- Mục 5 của checklist là bảng đối chiếu Đề §5.1 (5 thành phần, lifecycle tách 5 ý) và tr.9, có `file:dòng`, xét riêng simulator và hệ thật. Ý nào không có ghi "KHÔNG CÓ".
- Bảng §5.1 được duyệt. Checklist thêm mục 5.3 "Quyết định của nhóm" và 5.4 "Giới hạn framework (không sửa)". Không thêm code timeout, cancel hay failure.
- Mục 0 của file này: cập nhật dòng cơ chế 2 (Python 3.13.17 free-threaded, đã chạy), cơ chế 3 (Java 21.0.13.1) và §6.2 (sơ đồ ở `docs/diagrams/`).
- `docs/CODE_GUIDE.md` cập nhật theo mô hình 5 LP:
  - §1–2: 5 LP, cây thư mục, 26 test;
  - §4: bước đọc của từng cơ chế, `READ_ON_CPU`;
  - §6.2: luồng seed `net`;
  - §7.1–7.4: sơ đồ lớp, mạng hàng đợi, chuỗi event, state diagram có READ;
  - §7.5–7.10: tốc độ sim 1 150–1 270 job/s, `inside` có `in_net`, `SAMPLED` với 3 metric;
  - §8–9: 2 biểu đồ, `--evidence`, `r_client_mean` trong bảng (b);
  - §10: 3 test mới;
  - §11–14: call graph, Q16–17, giả định mô hình mới;
  - Phụ lục A, B: phiên bản Python 3.13.17t và Java 21.0.13.1.

### Thay đổi R6 (28/11/2026): dọn repo, không sửa code

- **Kiểm code:** mọi file `.py` và `.java` của nhóm đều nằm trong luồng chạy; không xoá file code nào. `tests/` giữ lại vì là verification chính thức (bằng chứng §6.3).
- **Đã xoá** (nhóm duyệt):
  - mọi `__pycache__/` và `.DS_Store`;
  - `hk261_BKsyspeEvsim.pdf` ở gốc, vì trùng từng byte với `docs/assignment/`;
  - `docs/run_steps.md`, sau khi chuyển phần riêng (dọn máy, khi nào chạy lại ô, phương án dự phòng cho 3.13t) sang `docs/USER_MANUAL.md` mục 1.3 và 2.2;
  - output thử ngoài repo: `/tmp/spe_smoke`, `/tmp/spe_w22` (kết quả đã ghi ở `docs/RESULTS.md` mục 8.4).
- **Dời:** `BKITEVSIM_GUIDE.md` → `docs/BKITEVSIM_GUIDE.md` (tài liệu tham khảo).
- **Giữ:** `Answers.md`, `docs/project_README.md`, `docs/design/` (Phase 1 cũ, theo quyết định nhóm); `data/report_before_fix/` (RESULTS mục 8 dùng).
- **Thêm:** `docs/README.md`, gồm mục lục, vai trò từng file và 3 lộ trình đọc. Sửa tham chiếu trong `README.md`, `docs/CODE_GUIDE.md`, `docs/USER_MANUAL.md`, `docs/SUBMISSION_CHECKLIST.md` và mục 0 của file này.

### Thay đổi R7 (29/11/2026): vẽ hình cho mọi metric, chỉ sửa `analysis/compare.py`

- **Lý do:** trước đó chỉ có 2 hình (`r_server`, `r_client`); 5 metric còn lại của bảng (a) cùng hai bảng (b), (c) chỉ có dạng số.
- **`PLOTS`** giờ là metric → (tên file, nhãn trục y, loại đường tham chiếu), đủ 7 metric của `METRICS`. Hai tên file cũ giữ nguyên.
- **`reference_curve`:** d_io + M/D/1 cho r và w của M/D/1 cho w, chỉ khi c = 1; với mọi c thì s = s_cpu, X = λ, U = ρ_offered. p95 không có đường tham chiếu.
- **Hình mới:**
  - `plot_validation` → `validation_rel_err.png`, bảng (b) dạng hình;
  - `plot_mechanisms` → `mechanism_diff.png`, bảng (c) dạng hình.
- **Tách hàm dùng chung:**
  - `check`: quy tắc PASS, `validation_table` và hình (b) cùng dùng, nên hình luôn khớp bảng;
  - `pyplot`, `save`, `mechanism_handles`: phần vẽ dùng chung.
- **`figures_section`** nhúng 9 hình vào cuối `report.md` (phần (d)).
- **Màu các cặp cơ chế** (`PAIR_COLORS`) qua kiểm tra mù màu (ΔE ≥ 16). Độ tương phản với nền dưới 3:1, nên mỗi cặp có thêm một hình marker riêng, và bảng (c) vẫn có số.
- **Kiểm tra:**
  - `make analysis` chạy lại trên số liệu sẵn có, không đo lại;
  - các bảng (a)–(c) trong `report.md` giống từng byte với bản trước, chỉ thêm phần (d);
  - 13 test của `test_common`, `test_theory`, `test_matrix` vẫn OK; `test_sim` không dùng `compare.py`.
- **Tài liệu:**
  - `docs/RESULTS.md` mục 6.1: nhúng 9 hình, mỗi hình kèm cách đọc và số lấy từ bảng;
  - `USER_MANUAL` mục 3.4, `CODE_GUIDE` §9 và §12.5;
  - `diagrams/architecture.md`, `diagrams/class.md`, `SUBMISSION_CHECKLIST`.

### Thay đổi R8 (29/11/2026): phân bổ biến thiên và ANOVA (`--factors`), bước 9 trong 10 bước

- **Lý do:** bảng (c) chỉ so từng cặp cơ chế ở từng ô. Nó không cho biết mỗi factor (cơ chế, c, ρ) và tương tác giữa chúng giải thích bao nhiêu phần biến thiên của response time. Đây là nội dung thiết kế thí nghiệm của Jain Ch. 20–23 (slide pe9, pe10).
- **Dữ liệu:** chỉ số đo thật đã có (`data/real`), không đo thêm. Lưới đã là full factorial có 5 rep, nên phân tích được ngay.
- **Quan sát:** log10 của `r_server_mean` mỗi rep (mô hình nhân, Jain §21.7). Response time tăng theo cấp số nhân khi gần bão hòa, và sai số lớn dần theo trung bình; lấy log làm các effect cộng được và phương sai đều hơn. `residuals.png` dùng để kiểm điều này.
- **Hai thiết kế:**
  - (1) c = 1: cơ chế (3 mức) × ρ (4 mức), 5 rep (Jain Ch. 22);
  - (2) các cơ chế chạy đủ mọi c của `c_default`, tức threads và Java: cơ chế (2) × c (3) × ρ (4), 5 rep (Jain Ch. 23).
  - Eventloop chỉ có c = 1, nên không vào được thiết kế (2).
- **`analysis/stats.py`:**
  - `factorial(cells, names)`: full factorial với r rep, số factor bất kỳ. Effect của mỗi tổ hợp factor tính bằng bao hàm–loại trừ trên các trung bình biên, nên với 2 factor cho đúng α_j, β_i, γ_ij của Jain Bảng 22.2. Ngoài ra tính SS, df, MS, F, % biến thiên, và CI của effect (độ lệch chuẩn s_e·√(df/N), Jain Bảng 22.5).
  - Hàm tự kiểm SST = ΣSS + SSE, và từ chối thiết kế không cân bằng.
  - `f_crit` cho F[0,95; df, df_e]; thiếu scipy thì trả `nan`.
- **`analysis/compare.py`:**
  - `--factors` → `factors`: `factor_designs`, `factor_report` (bảng % biến thiên, ANOVA, effect với CI);
  - `plot_factors` (`factors_c1.png`, `factors_c124.png`): kiểu giống `r_vs_rho.png`, dưới hình có dòng % biến thiên;
  - `plot_residuals` (`residuals.png`): phần dư theo giá trị dự đoán, và Q-Q plot (Jain §20.6);
  - ghi `data/report/factors.md`;
  - `save` thêm tham số `note`. Không có `note` thì các hình cũ vẽ như trước.
- **`tests/test_stats.py`** (3 test mới, tổng 29):
  - bảng 2×2 có r = 2 tính tay (effect, SS, df, F, % biến thiên, CI, phần dư);
  - anti-bugging 2×3×4: effect cộng lại bằng 0 theo từng factor, SST = ΣSS + SSE;
  - thiết kế không cân bằng bị từ chối.
- **Đã chạy** (nhóm chạy, 29/11): kết quả ở `data/report/factors.md`, diễn giải ở `docs/RESULTS.md` mục 9.
  - Thiết kế (1): ρ 60,5 %, cơ chế 19,7 %, cơ chế × ρ 17,1 %, sai số 2,8 %.
  - Thiết kế (2): ρ 49,3 %, cơ chế 14,8 %, cơ chế × ρ 14,5 %, cơ chế × c 2,4 %, cơ chế × c × ρ 2,9 %, c và c × ρ không có ý nghĩa thống kê, sai số 15,8 %.
  - Kiểm chéo: tỉ lệ eventloop / threads ở ρ = 0,9 tính từ effect là 3,53, đúng bằng tỉ lệ của trung bình đo được.
- **Sửa sau lần chạy đầu:** tiêu đề hàng dưới của `residuals.png` quá dài nên bị cắt và đè sang ô bên cạnh. Giờ `plot_residuals` dùng tiêu đề ngắn "(1) mechanism × rho", "(2) mechanism × c × rho". Đã chạy lại `--factors`: hình đúng, số liệu giống hệt lần đầu.
- **`make test`** (29/11): `Ran 29 tests in 279.541s`, `OK`.

### Thay đổi R9 (29/11/2026): nhóm xoá `docs/SUBMISSION_CHECKLIST.md`

- Nhóm xoá có chủ đích. Các dòng nhắc tới file này trong nhật ký R4–R8 ở trên là lịch sử, giữ nguyên.
- Bỏ các tham chiếu còn dùng:
  - đầu file này và mục 0;
  - `docs/README.md`: bảng tài liệu, lộ trình C;
  - `docs/CODE_GUIDE.md` §2, §7.5, §7.7, §14.1, §14.2.
- Ở CODE_GUIDE §7.7, chỗ trỏ sang "mục 5.3" được thay bằng chính nội dung quyết định: không có timeout, cancel hay failure ở mức request vì `lost = 0`, theo Jain §2.1.
- `README.md`, `docs/README.md`, `SUBMISSION_CHECKLIST` đổi số test từ 26 thành 29.

## 1. Chạy thí nghiệm (`experiments/run_matrix.py`)

```
main
 ├─ load_config            (common/spec.py)   đọc experiments/config.json
 ├─ grid                   (common/spec.py)   lưới thiết kế 36 ô/rep; lọc c theo --c hoặc c_default = [1, 2, 4]
 ├─ --mode real:  run_real_cell → server_cmd → subprocess server → đợi "READY"
 │                              → client_cmd → subprocess client.loadgen
 │                → sanity                     kiểm các mốc tăng dần, lost, s ≈ s_cpu, số CPU stage chồng nhau ≤ c
 └─ --mode sim:   scenarios.request_server_sim.simulate_cell
```

## 2. Hệ thống thật

```
client.loadgen.main → run_load
  ├─ ExpSampler(1000/lam, stream_seed("arrival", rep))  inter-arrival
  ├─ asyncio.sleep tới thời điểm tuyệt đối (t_next += tau), đo độ trễ lên lịch
  └─ one_request × N: t_send → mở connection → gửi "<req_id>\n" → đọc dòng trả lời → t_recv_client
write_csv (common/records.py)   ghi một lần ở cuối; one_request sắp mốc theo thứ tự CSV (t_io_end cuối)

server (3 cơ chế)               : calibrate → in "READY" → với mỗi connection:
  eventloop_py312.serve.handle  : readline → asyncio.sleep(d_io) → burn trên loop thread → reply_line
  threads_py313.handle          : thread riêng: readline → time.sleep(d_io) → pool.submit(cpu_stage) → reply_line
  virtual_java21.Server.handle  : virtual thread: readLine → Thread.sleep(d_io) → burn → ghi dòng trả lời
```

`threads_py313.main` thoát nếu `gil_enabled()` là True (build thường, hoặc build free-threaded chạy không có `-X gil=0`). `virtual_java21` thoát nếu `jdk.virtualThreadScheduler.parallelism` khác `c`.

## 3. Mô phỏng (`scenarios/request_server_sim.py`)

```
simulate_cell
 ├─ make_sampler ×3 (io, service, net) → ConstSampler | ExpSampler | EmpiricalSampler   (SAMPLED: mean, seed)
 │     empirical: trace_values đọc <thư mục dữ liệu>/real của λ nhỏ nhất cùng mechanism và c
 │                "net" chỉ lấy request mà [t_send, t_recv_server] chồng < c CPU stage (bisect)
 ├─ run_request_server_sim(..., net, read_on_cpu = READ_ON_CPU[mechanism])
 │     ├─ create_request_server_sim   BkSysCoEventLoop(end_time, bucket_width), 5 LP, register_lp, set_event_loop
 │     ├─ event_loop.run()            (bkitevsim) gọi coroutine_run của từng LP rồi chạy event theo timestamp
 │     └─ check_run                   anti-bugging [T-10.1]: generated − done = in_net + in_io + busy + len(queue)
 └─ job_rows → write_csv   (t_recv_server = lúc đọc xong, t_recv_client = t_reply, t_io_end ở cuối)

Chuỗi event của một request (mỗi mũi tên là một send_event qua emit):
 ClientLP.start → _schedule ─ARRIVAL(tự gửi)→ _on_arrival ─NETWORK_DATA→
 SocketLP._on_network_data ─NET_DONE(tự gửi, +d_net)→ _on_net_done
   threads:         ─READ_DONE→ IOWaitLP
   eventloop, Java: ─READ_REQUEST→ CPULP._offer(READ) (rảnh: đọc ngay; bận: vào deque) ─READ_DONE→ IOWaitLP
 IOWaitLP._on_read_done (đóng t_recv) ─IO_DONE(tự gửi, +d_io)→ _on_io_done ─APP_DATA→
 CPULP._on_app_data → _offer(BURN) ─CPU_DONE(tự gửi, +s)→ _on_cpu_done ─APP_ACK→
   (_on_cpu_done lấy deque theo FIFO: READ đi qua ngay, dừng ở BURN kế tiếp khi hết đơn vị rảnh)
 CollectorLP._on_app_ack (đóng t_reply)
```

Hot path chỉ gồm `handle_event` và `send_event`, O(1) mỗi event. Không tạo coroutine hay Future riêng cho từng request. `RequestServerLP.coroutine_run` chỉ gọi `start()` rồi `await wait_until(end_time)` để đồng hồ ảo chạy đúng tới `end_time`.

### Ánh xạ 5 thành phần bất đồng bộ của đề (tr.8, [T-9.5])

Do `BkSysCoEventLoop` (`bkitevsim/core/logical_coProcess.py`) cung cấp, không viết lại:

| Thành phần | Nằm ở |
|---|---|
| Event queue | `_event_queue = PriorityQueue(bucket_width)` (LadderQueue), giữ event theo timestamp |
| Asynchronous task scheduler | mỗi LP một asyncio task (`_create_lp_tasks`, `_run_ready_coroutines`) |
| Completion notification | `BkSysFuture` (`create_future`) được resolve khi `wait_until_time` đến hạn |
| Synchronization and causality | `_advance_time_to_next_event` và `_process_events_at_current_time` xử lý theo thứ tự timestamp |
| Task lifecycle | `register_lp`, `BkSysCoLPStatus`, `stop` |

Mô phỏng này chỉ dùng trực tiếp thành phần 1 (event queue) cho mọi event. Các thành phần còn lại chỉ chạy ở mức LP: 4 task và 4 lần `wait_until(end_time)`.

### Giới hạn của framework, né bằng cấu hình (không sửa `bkitevsim/`)

- **LadderQueue quay vòng:** bucket = `int(ts / bucket_width) % 1024`. Timestamp ≥ `1024 × bucket_width` rơi về bucket thấp và bị pop sai thứ tự. `create_request_server_sim` đặt `bucket_width = end_time × 1.1 / 1024`, `assert` điều đó, và `emit` bỏ event có `ts > end_time` (đếm vào `dropped_after_end`).
- **WARNING giả:** khi kết thúc bình thường framework log `No events or timers left before end_time`. `run_matrix` và các test đặt logger `bkitevsim` ở mức ERROR để khỏi ngập log.
- **Đơn vị thời gian của sim là ms.**

## 4. Phân tích

```
analysis.compare.main
 ├─ load (read_csv → summarize, common/records.py) cho data/real và data/sim
 ├─ summary_table      (a) mean ± CI qua các rep (stats.ci_mean) + theory r: M/D/1 (c = 1), M/M/c xấp xỉ (c > 1)
 ├─ validation_table   (b) sim so với real cho throughput, r_server mean và p95, r_client mean (R3): sai số, CI hiệu, PASS/FAIL
 ├─ mechanism_table    (c) từng cặp cơ chế cùng (c, lam), CI của hiệu không ghép cặp
 ├─ pyplot             matplotlib (None nếu thiếu: bỏ qua mọi hình và phần (d))
 ├─ plot × 7           (d) mỗi metric của (a) theo rho_offered (PLOTS), real và sim chồng lên, đường tham chiếu reference_curve
 ├─ plot_validation    (d) bảng (b) dạng hình: (sim − real)/real, dải ±10 %, FAIL theo check
 ├─ plot_mechanisms    (d) bảng (c) dạng hình: hiệu từng cặp cơ chế ± CI
 ├─ figures_section    (d) nhúng 9 hình vào cuối report.md
 ├─ --factors:   factors → factor_designs (log10 r_server_mean mỗi rep; c = 1: cơ chế × rho; threads, Java: cơ chế × c × rho)
 │                → stats.factorial (effect, SS, df, MS, F, % biến thiên, CI của effect) → factor_report (+ stats.f_crit)
 │                → plot_factors × 2, plot_residuals → data/report/factors.md + factors_c1.png, factors_c124.png, residuals.png
 ├─ --transient: transient → stats.initial_data_deletion [T-10.3]
 └─ --evidence:  evidence → knee (initial_data_deletion), load + ci_mean, đọc data/run_logs/real_all.log (LAG_LINE)
```

`analysis/theory.py`: `mm1` [T-7.1], `mmc` + `erlang_c` [T-7.5], `mminf` [T-7.3], `md1` [T-7.7], `tandem_delay_then` (giả định ngoài slide, THEORY §12.5), `reference` (THEORY §11: giao thức tất định với c > 1 thì không có công thức, trả `None`).
