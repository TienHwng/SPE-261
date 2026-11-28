# Số cứng trong code và cơ sở của từng số

Kiểm ngày 27/11/2026. Cập nhật 28/11/2026 bằng số liệu từ 140 ô thật (`python3 -m analysis.compare --evidence`): `warmup_s`, `duration_s`, `drain_s`, `reps`, ngưỡng `s_mean` và `LAG_WARN_MS` chuyển sang loại C. Phạm vi: `common/`, `servers/`, `client/`, `scenarios/request_server_sim.py`, `experiments/`, `analysis/`, `tests/`, `Makefile`.

**Loại cơ sở:**
- **A**: đề, mail giảng viên, spec team DES, framework thầy phát kèm đề.
- **B**: slide, Jain hoặc `THEORY.md`, có ghi mục.
- **C**: đo trên máy này.
- **D**: lựa chọn thiết kế của nhóm.
- **E**: không có cơ sở.

**Không liệt kê:**
- Hệ số đổi đơn vị: 1000 (s↔ms), `1e6` (ns↔ms), `3600`/`60` khi in giờ/phút, `1e3` trong `compare.py`.
- Chỉ số cột CSV, số trường giao thức (5 mốc, 6 giá trị NaN), ID của LP (1–4), và số mũ 2 trong công thức.
- Định dạng in (`%.3f`, `round(..., 6)` chỉ để tên file không lẻ).
- Thông số trang trí biểu đồ (`figsize`, `dpi`, `lw`, `range(5, 95)`) và số dòng in của `--transient`.

## Số đo trên máy này (dùng cho loại C)

| Lệnh | Kết quả |
|---|---|
| `sysctl hw.physicalcpu hw.logicalcpu kern.ipc.somaxconn` | `6`, `12`, `128` |
| `run_request_server_sim` 1 ô (arrival exp, d_io 100, s exp(20), 70 s đến + 10 s drain) với λ = 10/90/180/360 req/s, c = 1/2/4/8 | 703 jobs/0,55 s = **1 273**; 6 261/5,43 s = **1 153**; 12 613/10,33 s = **1 221**; 25 343/20,02 s = **1 266** jobs/s |
| `Popen` server tới khi in `READY` (2 lần mỗi loại) | `eventloop_py312`: 2,04 s, 1,88 s; Java (`java` hiện tại là **23.0.2**): 3,03 s, 2,89 s |

### Bằng chứng từ 140 ô thật (`python3 -m analysis.compare --evidence`, 28/11/2026)

Lưới c = 1, 2, 4, 5 rep. Ô `threads_py313_c2_l80_r2` đã chạy lại sau khi đồng hồ bị chỉnh lùi.

| Chỉ số | Kết quả |
|---|---|
| Knee transient: request đầu tiên mà độ lệch tương đối trên đường initial data deletion nằm trong ±2 % (`KNEE_TOL`) của mức ổn định. Mức ổn định là trung vị đường cong trên đoạn [n/4, n/2] | 25/28 ô có knee ≤ 4,7 s, trong đó 22 ô có knee = 0. **3 ô có knee sau 10 s:** eventloop λ = 45 (22,4 s, mức ổn định +13,7 %), eventloop λ = 25 (21,8 s, +5,7 %), Java c = 4 λ = 180 (19,1 s, +8,9 %) |
| Độ lệch tương đối lớn nhất khi bỏ tới 10 s đầu | 5,63 % (eventloop λ = 45). Ở 26/28 ô dưới 2,7 % |
| `r_client` lớn nhất trên toàn lưới | 3 111 ms (`eventloop_py312_c1_l45_r5`), so với `drain_s` = 10 000 ms |
| Tổng `lost` | 0 trên 140 run |
| h/mean của CI 95 % cho `r_server_mean` (m = 5) | min 0,10 %, trung vị 4,08 %, max 62,0 %. 20/28 ô ≤ 10 %. 8 ô vượt 10 %, đều ở tải ρ ≥ 0,8, trừ eventloop λ = 25 (rep 1 lệch hẳn): threads c = 2 λ = 90 (14,3 %), threads c = 1 λ = 45 (16,2 %), eventloop λ = 45 (19,0 %), Java c = 4 λ = 160 (28,0 %), eventloop λ = 25 (33,6 %), Java c = 2 λ = 80 (39,7 %), Java c = 4 λ = 180 (44,5 %), Java c = 2 λ = 90 (62,0 %) |
| `s_mean` mỗi run, tính trên mọi request hoàn thành như `sanity` | 18,56–21,88 ms; lệch lớn nhất 9,4 %; 0/140 run vượt ±10 %. Theo cơ chế: eventloop 19,50–21,55, threads 18,56–21,88, Java 20,04–21,02 |
| Lag lên lịch trung bình mỗi run (`data/run_logs/real_all.log`) | 140 run: min 0,574, trung vị 0,978, p95 1,476, max 3,055 ms. 1 run vượt 2 ms. Lag lớn nhất của một request là 259,4 ms |

## Bảng

| file:dòng | tên | giá trị | ý nghĩa | loại | cơ sở cụ thể |
|---|---|---|---|---|---|
| `experiments/config.json:3` | `d_io_ms` | 100 | thời gian chờ I/O mỗi request (ms) | A | spec hệ thống nhỏ: "Đợi d_io = 100 ms cho I/O mà không block" |
| `experiments/config.json:4` | `s_cpu_ms` | 20 | CPU work mỗi request (ms); suy ra mu = 50 req/s | A | spec: "CPU work s_cpu = 20 ms" |
| `experiments/config.json:5-21` | `mechanisms` | eventloop [1], threads và Java [1, 2, 4, 8] | lưới thiết kế 36 ô/rep | A | spec: lưới c = 1, 2, 4, 8; cơ chế 1 là single thread nên chỉ c = 1 (quyết định đã duyệt) |
| `experiments/config.json:22-26` | `c_default` | [1, 2, 4] | các mức c chạy mặc định | D | nhóm quyết định 27/11: c = 8 vượt 6 core vật lý; đổi được trong config hoặc bằng `--c` |
| `experiments/config.json:27-32` | `rho_offered_levels` | 0,2 / 0,5 / 0,8 / 0,9 | tải đặt vào, tạo ra bảng λ | A | spec: c=1 λ = 10/25/40/45 … c=8 λ = 80/200/320/360, tức đúng ρ này với mu = 50 |
| `experiments/config.json:33` | `reps` | 5 | số replication mỗi ô | C | mức tối thiểu nhóm chọn (THEORY §10.6, Jain tr.432 gợi ý ví dụ 10; prompt giai đoạn 2 ghi "tối thiểu 5"). Đo được: h/mean của `r_server_mean` trung vị 4,08 %, 20/28 ô ≤ 10 %. Để 8 ô còn lại xuống ≤ 10 % cần, theo ước tính h ∝ t[m−1]/√m với phương sai giữ nguyên: 8–12 rep cho threads và eventloop λ = 45, khoảng 20–100 rep cho Java tải nặng (Java dao động mạnh giữa các rep, nên tăng rep không hiệu quả) |
| `experiments/config.json:34` | `warmup_s` | 10 | phần đầu bị bỏ khỏi cửa sổ đo (s) | C | initial data deletion (THEORY §10.3, pe7 s.22–23) trên 140 run: 25/28 ô có knee ≤ 4,7 s; bỏ 10 s đầu làm trung bình đổi tối đa 5,63 %. **Giới hạn:** 3 ô tải nặng (eventloop λ = 45 và 25, Java c = 4 λ = 180) có knee 19–22 s. Trung bình của 3 ô này có thể thấp hơn giá trị ổn định vài phần trăm. Sim cũng bắt đầu từ hệ rỗng và dùng cùng cửa sổ, nên khi validation thì so cùng điều kiện |
| `experiments/config.json:35` | `duration_s` | 60 | độ dài cửa sổ đo (s) | C | với 60 s × 5 rep, h/mean của `r_server_mean` trung vị 4,08 %, 20/28 ô ≤ 10 % (THEORY §10.6). Phần lớn độ rộng CI ở các ô vượt 10 % là do khác biệt giữa các rep, không phải do mỗi run ngắn |
| `experiments/config.json:36` | `drain_s` | 10 | thời gian chờ trả lời sau khi ngừng gửi (s) | C | `r_client` lớn nhất đo được là 3 111 ms (eventloop λ = 45), tức 10 s gấp khoảng 3,2 lần; 0 request `lost` trên 140 run |
| `experiments/config.json:37` | `host` | 127.0.0.1 | server và client cùng máy | A | spec load generator: "chạy cùng máy với server" |
| `experiments/config.json:38` | `port` | 9000 | port TCP của server | D | port bất kỳ còn trống; đổi được trong config |
| `experiments/config.json:48` | `physical_cores` | 6 | ngưỡng gắn cờ `⚠hw` (c + 1 > số core) | C | `sysctl hw.physicalcpu` = 6 |
| `experiments/config.json:44-45` | `sim_service`, `sim_io` | "empirical" | sim lấy s và d_io từ trace thật ở λ nhỏ nhất | A | spec DES: "CPU (c; service time lấy từ run λ nhỏ nhất)" |
| `experiments/config.json:46` | `sim_net` | "empirical" | sim lấy d_net từ trace thật ở λ nhỏ nhất (chỉ các request không phải chờ CPU) | A + C | cùng quy tắc trace λ nhỏ nhất của spec DES; cách lọc dựa trên số đo 28/11 (mục "Bằng chứng") |
| `experiments/config.json:47` | `d_net_ms` | 1,0 | d_net dự phòng khi không có trace (`const`, `exp`) | C | thời gian `t_recv_server − t_send` khi còn đơn vị CPU rảnh, trung bình 0,61–1,42 ms ở cả 28 ô (lệnh ước lượng ngày 28/11) |
| `client/loadgen.py:78-79` | mặc định CLI `--port`, `--warmup-s`, `--duration-s`, `--drain-s` | 9000, 10, 60, 10 | mặc định khi chạy client bằng tay | D | trùng giá trị trong config; `run_matrix` luôn truyền giá trị từ config nên mặc định này chỉ dùng khi chạy tay. Lặp số, có thể lệch config |
| `client/loadgen.py:22` | `LAG_WARN_MS` | 2,0 | độ trễ lên lịch trung bình (ms) mà vượt thì cảnh báo | C | lag trung bình đo trên 140 run: trung vị 0,978, p95 1,476, max 3,055 ms. Ngưỡng 2 ms cao hơn p95 khoảng 1,35 lần, nên chỉ bắt run bất thường (1/140) |
| `client/loadgen.py:29,62` | timeout kết nối | không có | `open_connection` và `readline` không đặt timeout; chỉ `asyncio.wait(..., timeout=drain_s)` cắt cả lô | D | request chưa xong sau drain được ghi NaN và bị tính `lost`; không có giá trị cứng |
| `common/records.py:77-78` | quantile | 0,95 | p95 của r_server, r_client | A | spec output: "mean + p95 response time" |
| `common/records.py:43` | làm tròn quantile | +0,5 | phần tử thứ [(n−1)α + 1], đúng nửa thì lấy số nhỏ hơn | B | THEORY §10.5, "Ước lượng quantile từ dữ liệu" (Jain tr.194) |
| `common/records.py:43` | `1e-9` | 1e-9 | dung sai số thực để x.5 làm tròn xuống | D | tránh lỗi làm tròn số thực |
| `common/spec.py:51` | `stream_seed` | 2·(16·rep + id) + 1 | seed mỗi dòng ngẫu nhiên | B + D | **B** cho quy tắc: THEORY §6.3 (Jain tr.454–455) không dùng 0, tránh số chẵn, mỗi dòng một seed, không dùng giờ hệ thống. **D** cho công thức cụ thể: hệ số 16 chừa chỗ cho tối đa 15 dòng mỗi rep, +1 để luôn lẻ |
| `common/spec.py:20` | `_STREAMS` | arrival 1, service 2, io 3, net 4 | id của dòng trong `stream_seed` | D | nhãn phân biệt các dòng; THEORY §6.3 yêu cầu dòng riêng cho inter-arrival và service |
| `common/rng.py:35` | kiểm seed | lẻ và khác 0 | từ chối seed 0 và seed chẵn | B | THEORY §6.3, điểm 1 và 2 (Jain tr.454–455) |
| `common/spec.py:96` | `burn` LCG | 1103515245, 12345, 0x7FFFFFFF | phép tính của vòng CPU work | D | chỉ cần một phép tính số nguyên cố định không bị bỏ qua; kết quả không dùng làm số ngẫu nhiên. Hằng số lấy theo LCG quen thuộc, không có nguồn trong slide hay THEORY |
| `common/spec.py:102` | `calibrate` n ban đầu | 10 000 | số vòng khởi đầu, nhân đôi tới khi đủ lâu | D | chỉ ảnh hưởng thời gian calibrate, không ảnh hưởng kết quả |
| `common/spec.py:105` | `calibrate` ngưỡng | 0,2 s | mỗi lần đo phải ≥ 0,2 s mới tính | E | chọn tay; chưa đo độ nhiễu của đồng hồ và lịch OS |
| `common/spec.py:100,109` | `calibrate` `rounds` | 5 (lấy trung vị) | số lần đo để lấy trung vị | E | chọn tay |
| `servers/virtual_java21/Server.java:32` | warm-up JIT | 30 × `burn(2 000 000)` | chạy nóng trước khi calibrate | E | chọn tay; chưa đo số vòng cần để JIT ổn định |
| `servers/virtual_java21/Server.java:33` | n ban đầu (Java) | 1 000 000 | như Python | D | chỉ ảnh hưởng thời gian calibrate |
| `servers/virtual_java21/Server.java:35,39,42` | ngưỡng và số lần (Java) | 0,2 s, 5 lần, phần tử giữa `est.get(2)` | như Python | E | chọn tay (trùng Python) |
| `servers/eventloop_py312/server.py:38`, `servers/threads_py313/server.py:58`, `Server.java:79` | `backlog` | 4096 | độ dài hàng chờ accept của socket | E | chọn tay. **Trên máy này không có tác dụng**: `kern.ipc.somaxconn` = 128 nên macOS giới hạn ở 128 |
| `experiments/run_matrix.py:22` | `SERVER_START_S` | 8,0 s | thời gian khởi động server, chỉ dùng để ước lượng | E | chọn tay; đo được 1,9–2,0 s (Python) và 2,9–3,0 s (Java 23) |
| `experiments/run_matrix.py:23` | `SIM_JOBS_PER_S` | 8 000 | tốc độ sim, chỉ dùng để ước lượng | E | chọn tay; comment đã sửa (28/11), ghi tốc độ đo được trên máy này là 1 150–1 270 jobs/s. Giá trị 8 000 làm ước lượng thời gian sim thấp khoảng 6,5 lần; chưa đổi giá trị vì chưa được duyệt |
| `experiments/run_matrix.py:56` | `srv.wait(timeout=10)` | 10 s | chờ server tắt sau `terminate` | E | chọn tay; không ảnh hưởng kết quả đo |
| `experiments/run_matrix.py:68` | dung sai `disorder` | 0,002 ms | cho phép hai mốc liền nhau lệch ngược tối đa 0,002 ms | D | mốc ghi 3 chữ số thập phân (0,001 ms), hai lần làm tròn nên lệch tối đa 0,002 ms |
| `experiments/run_matrix.py:74` | ngưỡng `s_mean` | ±10 % quanh `s_cpu_ms` | sanity in WARNING nếu vượt | C | `s_mean` mỗi run đo được: 18,56–21,88 ms, lệch lớn nhất 9,4 %, 0/140 run vượt. Ngưỡng 5 % sẽ báo nhầm nhiều run threads không có lỗi (dải 18,56–21,88). Biên còn lại chỉ 0,6 điểm %, nên một run vượt 10 % là đáng xem lại |
| `analysis/compare.py:36` | `KNEE_TOL` | 0,02 | knee = request đầu tiên mà độ lệch tương đối nằm trong ±2 % của mức ổn định (trung vị đường cong trên [n/4, n/2]) | D | quy tắc nhóm để đọc knee tự động (THEORY §10.3 chỉ cho cách đọc bằng mắt); 2 % trùng ngưỡng dùng trong `docs/RESULTS.md` mục 2 |
| `analysis/compare.py:37` | `PRECISION` | 0,10 | h/mean của CI mà vượt thì in ra là ô cần thêm rep | D | mức chính xác tương đối nhóm chọn, bằng `PASS_REL` |
| `analysis/compare.py:31` | `PASS_REL` | 0,10 | PASS nếu real nằm trong CI 95 % của sim **hoặc** lệch ≤ 10 % | D | quy ước nhóm, chốt trước khi xem kết quả; không có trong slide. Ảnh hưởng trực tiếp kết luận validation |
| `analysis/stats.py:38,55` | `alpha` | 0,05 (CI 95 %) | mức ý nghĩa của mọi CI | D | THEORY §10.5 cho công thức 100(1−α) % nhưng không chọn α; 95 % là lựa chọn của nhóm |
| `analysis/stats.py:27` | `df < 29` | m < 30 thì dùng t | dùng quantile t thay z | B | THEORY §10.5, "Mẫu nhỏ (n < 30)" (Jain tr.206) |
| `analysis/stats.py:68` | bậc tự do hiệu dụng | công thức với `n+1` và `−2` | CI của hiệu không ghép cặp | D | lấy theo Jain §13.4 nhưng **không có trong THEORY.md** (docstring đã ghi), nên không xếp B |
| `scenarios/request_server_sim.py:42` | `LADDER_BUCKETS` | 1024 | số bucket của LadderQueue | A | framework thầy: `bkitevsim/queues/ladder_queue.py:46` mặc định `num_buckets = 1024` |
| `scenarios/request_server_sim.py:45` | `READ_ON_CPU` | eventloop True, threads False, Java True | bước đọc request có phải chờ đơn vị CPU rảnh không | C | `recv@busy` = 0,0 % ở 16/16 ô eventloop và Java (không request nào được đọc khi mọi đơn vị đang `burn`); ở threads xấp xỉ ρ (21,7 / 52,1 / 81,5 / 89,1 % khi c = 1). Khớp code server: `readline` chạy trên loop thread / carrier, còn threads đọc trên thread riêng |
| `scenarios/request_server_sim.py:233-235` | thời gian đọc trên CPU | 0 | bước đọc chờ CPU rảnh nhưng không giữ CPU | C | threads cũng mất khoảng 1 ms (0,61–1,42 ms) mà không dùng chung CPU, nên phần này là connect và kernel, đã nằm trong d_net. Nếu để bước đọc giữ CPU 1 ms thì tải tăng tới 0,05 (cột `lam*d/c`) |
| `scenarios/request_server_sim.py:279-280` | hệ số `bucket_width` | `end_time × 1,1 / 1024` | độ rộng bucket để không quay vòng | D | phải lớn hơn 1, nếu không event ở đúng `end_time` rơi vào bucket 1024 ≡ 0; giá trị 1,1 là biên an toàn chọn tay, chỉ ảnh hưởng hiệu năng hàng đợi |
| `scenarios/request_server_sim.py:377-389` | số của demo | 30, 100, 20, 0,08/ms, c = 2, 60 000, 70 000, 5 000, 55 000 | `run_request_server_demo` | D/E | 100, 20 và λ = 80/s, c = 2 (ρ = 0,8) là A (spec và lưới); khoảng đến 30 ms và các độ dài run là chọn tay (E). Chỉ in demo, không ảnh hưởng kết quả |
| `Makefile:115,118` | config của smoke | ρ = 0,2; warmup 2 s, duration 8 s, drain 3 s, reps 1 | `make smoke` | D/E | ρ = 0,2 là mức thấp nhất của lưới (A), cũng là ô lấy trace; các thời lượng là chọn tay (E), chỉ để kiểm nhanh, không vào báo cáo |
| `tests/test_sim.py:13` | `MU` | 0,05 /ms | mu = 1/s_cpu | A | s_cpu = 20 ms |
| `tests/test_sim.py:17` | `jobs`, `warm` | 10 000 jobs, bỏ 10 % đầu | độ dài và warm-up của run test | E | chọn tay |
| `tests/test_sim.py:27,29` | `m`, `end_extra` | 5 rep, thêm 2 000 ms | số rep trong test, thời gian xả | D/E | m = 5 trùng `reps` (D); 2 000 ms chọn tay (E) |
| `tests/test_sim.py:61-83` | so với giải tích | lý thuyết phải nằm trong CI 95 % của 5 rep | dung sai của test M/M/1, M/M/c, M/M/∞, tandem | D | CI theo THEORY §10.6 và §12.2; mức 95 % là lựa chọn nhóm (như `alpha`) |
| `tests/test_sim.py:68` | tải test | ρ = 0,7 | tải dùng khi so M/M/c | E | chọn tay (mọi ρ < 1 đều hợp lệ) |
| `tests/test_sim.py:76-78` | M/M/∞ | λ = 0,2/ms, delay exp(100) | nút I/O riêng | E | chọn tay; 100 lấy theo d_io (A) |
| `tests/test_sim.py:90-91` | dung sai Little và utilization | 3 % | n = X·r, U = X·S/c | E | chọn tay |
| `tests/test_sim.py:97-98` | continuity | tăng tải 1 %, r đổi < 5 % | ngưỡng continuity | E | chọn tay |
| `tests/test_sim.py:102-104` | degeneracy | λ = 0,0005/ms, c = 64, `w < 0,5` ms | giá trị cực trị và ngưỡng | E | chọn tay |
| `tests/test_sim.py:109-113` | seed independence | 500 jobs; 10 000 jobs; bỏ 1 000 đầu; 10 batch | độ dài và số batch | E | chọn tay |
| `tests/test_common.py:21-22` | trung bình `ExpSampler` | 200 000 mẫu, dung sai 0,2 ms | test sampler | D | SE = 20/√200 000 ≈ 0,045 ms, nên 0,2 ms ≈ 4,5 SE (tính được, không đặt đại) |
| `tests/test_common.py:41-43` | bảng λ | [20, 50, 80, 90], [80, 200, 320, 360] | kiểm lưới | A | đúng bảng λ của spec |
| `tests/test_theory.py:11` | M/M/1 | λ = 5, mu = 8, E[w] = 0,2083 | ví dụ slide | B | THEORY §12.4 (pe6 s.45, "W = 0.21" là E[w]); 0,2083 = 5/(8·3) theo §7.1 |
| `tests/test_theory.py:16-46` | đầu vào kiểm đẳng thức | 40/50, 1/1, 0,04, 0,3, 0,9·c·mu, `places = 9/12` | kiểm M/M/c(c=1) = M/M/1, Little, r = w + s | D | đẳng thức phải đúng với mọi đầu vào ổn định; `places` là dung sai số thực |
| `tests/test_matrix.py:14,25-26` | dữ liệu tổng hợp | start 200/205/210, s = 20, lệch 5 ms | tạo 3 CPU stage chồng nhau với c = 2 và 1 request sai thứ tự | D | dựng tay để biết trước đáp án (overlap 3, disorder 1) |

## Bảng tham số cho báo cáo

Chỉ gồm các tham số người đọc báo cáo cần biết. Số liệu "cách kiểm" lấy từ mục "Bằng chứng từ 140 ô thật" ở trên.

### 1. Theo spec hoặc thiết kế của nhóm

| Tham số | Giá trị | Cơ sở | Cách kiểm |
|---|---|---|---|
| `d_io` | 100 ms | spec hệ thống nhỏ | server ghi `t_io_end = t_recv + d_io`; trace `io` của sim đọc lại giá trị này từ CSV |
| `s_cpu` | 20 ms (mu = 50 req/s) | spec | `s_mean` mỗi run 18,56–21,88 ms (`--evidence`, sanity) |
| Cơ chế và mức c | eventloop c = 1; threads, Java c = 1, 2, 4, 8 (36 ô/rep); chạy mặc định c = 1, 2, 4 | spec; c = 8 tách riêng là quyết định nhóm (vượt 6 core vật lý) | `tests/test_common.py` kiểm bảng λ; cờ `⚠hw` trong bảng (a) |
| `rho_offered` | 0,2 / 0,5 / 0,8 / 0,9 | spec (bảng λ) | `tests/test_common.py` |
| Client | open loop, Poisson, 1 connection/request, cùng máy (127.0.0.1) | spec load generator | `client/loadgen.py`; cùng seed với sim |
| Seed | `2·(16·rep + id) + 1`, mỗi biến một dòng | THEORY §6.3 (Jain tr.454–455) cho quy tắc, nhóm chọn công thức | `tests/test_sim.py` `test_seed_independence` |
| Service và I/O của sim | trace thật ở λ nhỏ nhất, cùng cơ chế và c | spec DES | `make_sampler`, `trace_values` |
| `t_recv_client = t_reply` trong sim | chiều trả lời mất 0 ms | giả định mô hình; đo được 0,18–0,26 ms | cột `post` của lệnh ước lượng 28/11 |
| Mức tin cậy | CI 95 %; dùng t khi m < 30 | nhóm chọn α; THEORY §10.5 cho t | `analysis/stats.py` |
| Quy tắc PASS | real nằm trong CI 95 % của sim, hoặc lệch ≤ 10 % | quy ước nhóm, chốt trước khi xem kết quả | bảng (b); `docs/RESULTS.md` mục 4.2 ghi bao nhiêu PASS nhờ ngưỡng 10 % |
| `KNEE_TOL`, `PRECISION` | 2 %, 10 % | quy tắc đọc số liệu của nhóm | `python3 -m analysis.compare --evidence` |

### 2. Xác định từ dữ liệu

| Tham số | Giá trị | Cơ sở | Cách kiểm |
|---|---|---|---|
| `warmup_s` | 10 s | 25/28 ô có knee ≤ 4,7 s; bỏ 10 s đầu đổi trung bình ≤ 5,63 %. 3 ô tải nặng có knee 19–22 s (ghi là giới hạn) | `--evidence` (phần transient), `--transient` |
| `duration_s` | 60 s | h/mean của `r_server_mean` trung vị 4,08 %, 20/28 ô ≤ 10 % | `--evidence` (phần replications) |
| `reps` | 5 | như trên; 8 ô tải nặng vượt 10 %, chủ yếu do khác biệt giữa các rep | `--evidence` (phần replications) |
| `drain_s` | 10 s | `r_client` lớn nhất 3 111 ms; 0 lost | `--evidence` (phần drain) |
| Ngưỡng `s_mean` của sanity | ±10 % quanh `s_cpu` | lệch lớn nhất đo được 9,4 %, 0/140 run vượt | `--evidence` (phần s_mean); log `sanity` |
| `LAG_WARN_MS` | 2 ms | lag trung bình trung vị 0,978, p95 1,476 ms; 1/140 run vượt | `--evidence` (phần schedule lag) |
| `physical_cores` | 6 | `sysctl hw.physicalcpu` | lệnh `sysctl` |
| d_net của sim | trace `t_recv_server − t_send` khi còn CPU rảnh, ở λ nhỏ nhất; dự phòng 1,0 ms | trung bình 0,61–1,42 ms ở 28 ô | `trace_values(..., "net")`; `test_net_trace_skips_queued_reads` |
| Bước đọc chờ CPU (`READ_ON_CPU`) | eventloop, Java: có; threads: không | `recv@busy` = 0 % ở 16/16 ô eventloop và Java, xấp xỉ ρ ở threads | `TestReadStep` (tính tay c = 1, c = 2) |

### 3. Chi tiết cài đặt (không ảnh hưởng kết quả đo)

| Tham số | Giá trị | Cơ sở | Cách kiểm |
|---|---|---|---|
| `LADDER_BUCKETS`, hệ số `bucket_width` | 1024; `end_time × 1,1 / 1024` | framework thầy (1024); biên an toàn của nhóm (1,1) | `assert` trong `create_request_server_sim`; `test_ladder_guard_and_jobs_left` |
| Dung sai `disorder` | 0,002 ms | mốc ghi 3 chữ số thập phân, làm tròn 2 lần | `tests/test_matrix.py` |
| `calibrate` | n đầu 10 000 (Java 1 000 000), mỗi lần đo ≥ 0,2 s, trung vị 5 lần; Java chạy nóng 30 × `burn(2 000 000)` | chọn tay | `s_mean` của mọi run nằm trong ±10 % |
| `backlog` | 4096 (macOS cắt còn 128) | chọn tay | `sysctl kern.ipc.somaxconn`; 0 lost |
| `port` | 9000 | port còn trống | server in `READY` |
| `SERVER_START_S`, `SIM_JOBS_PER_S` | 8 s; 8 000 jobs/s | chỉ để ước lượng thời gian chạy | đo được 1,9–3,0 s và 1 150–1 270 jobs/s |
