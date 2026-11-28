# Hướng dẫn sử dụng — SPE-CC-005, giai đoạn 2

Đo và mô phỏng một request server bất đồng bộ theo 3 cơ chế:

| Cơ chế | Cách viết |
|---|---|
| `eventloop_py312` | event loop, Python 3.12 |
| `threads_py313` | kernel thread, Python 3.13 free-threaded, GIL tắt |
| `virtual_java21` | virtual thread, Java 21 |

Hệ thật nằm ở `servers/` và `client/`. Mô phỏng DES nằm ở `scenarios/request_server_sim.py`, dùng framework `bkitevsim/`. Sơ đồ ở `docs/diagrams/`.

Mọi lệnh chạy ở **thư mục gốc dự án**, tức thư mục chứa `Makefile` và `bkitevsim/`.

---

## 1. Cài đặt

### 1.1 Cần gì

| Thành phần | Dùng cho | Ghi chú |
|---|---|---|
| Python 3.12 | client, cơ chế 1, simulator, phân tích, test | chỉ cần thư viện chuẩn |
| `scipy`, `matplotlib` (tùy chọn) | quantile t khi m < 30; vẽ biểu đồ | thiếu thì code cảnh báo rồi chạy tiếp (CI dùng z, không vẽ hình) |
| Python 3.13 free-threaded (`python3.13t`) | cơ chế 2 | phải là bản build free-threaded, không phải `python3.13` thường |
| Java 21 | cơ chế 3 | chạy kiểu single-file `java Server.java`, không cần build |
| `make` | 4 lệnh chạy | |

Không cần venv. `run_matrix` gọi các chương trình theo tên ghi trong `experiments/config.json`: `"python312"`, `"python313t"`, `"java"`, `"python_client"`. Tên được tìm theo PATH của cửa sổ Terminal nơi gõ `make`. Nếu chương trình không nằm trên PATH, ghi đường dẫn tuyệt đối vào `config.json`.

### 1.2 Java 21 (macOS, Homebrew)

```
brew install --cask temurin@21
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
export PATH="$JAVA_HOME/bin:$PATH"
java -version        # mong đợi: openjdk version "21.0.x" ... Temurin
```

- Hai lệnh `export` phải chạy đúng thứ tự, và chỉ có hiệu lực trong cửa sổ Terminal đó.
- Muốn bền mà không đổi Java mặc định của máy: ghi đường dẫn tuyệt đối vào `experiments/config.json`, `"java": "/Library/Java/JavaVirtualMachines/temurin-21.jdk/Contents/Home/bin/java"`.

### 1.3 Python 3.13 free-threaded (macOS, bộ cài python.org)

Formula `python-freethreading` của Homebrew hiện cài Python 3.15 (`python3.15t`), **không phải** 3.13. Hãy dùng bộ cài chính thức 3.13.17, và bật mục "Free-threaded Python":

```
cd ~/Downloads
curl -O https://www.python.org/ftp/python/3.13.17/python-3.13.17-macos11.pkg
cat > choicechanges.plist <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
  <dict>
    <key>attributeSetting</key><integer>1</integer>
    <key>choiceAttribute</key><string>selected</string>
    <key>choiceIdentifier</key><string>org.python.Python.PythonTFramework-3.13</string>
  </dict>
  <dict>
    <key>attributeSetting</key><integer>0</integer>
    <key>choiceAttribute</key><string>selected</string>
    <key>choiceIdentifier</key><string>org.python.Python.PythonProfileChanges-3.13</string>
  </dict>
</array>
</plist>
PLIST
sudo installer -pkg python-3.13.17-macos11.pkg -applyChoiceChangesXML choicechanges.plist -target /
```

- Mục thứ hai trong file tắt việc sửa shell profile, nên `python3` vẫn là 3.12.
- Cài bằng giao diện cũng được: mở `.pkg`, chọn **Customize**, tick **Free-threaded Python [experimental]**, bỏ tick **Shell profile updater**.
- Vẫn báo `command not found: python3.13t`: ghi đường dẫn tuyệt đối vào `"python313t"` trong `config.json`, ví dụ `/Library/Frameworks/PythonT.framework/Versions/3.13/bin/python3.13t`.
- Phương án dự phòng (lệch đề vì là Python 3.15): `brew install python-freethreading`, rồi đặt `"python313t": "python3.15t"` và ghi rõ phiên bản trong báo cáo.
- Kiểm server cơ chế 2 khởi động được (thấy `READY` thì Ctrl+C):
  ```
  python3.13t -X gil=0 -m servers.threads_py313.server --port 9000 --d-io-ms 100 --s-cpu-ms 20 --c 2
  ```

### 1.4 Kiểm cài đặt

```
python3.12 --version                                   # Python 3.12.x
python3.13t -X gil=0 -c "import sys, sysconfig; print(sysconfig.get_config_var('Py_GIL_DISABLED'), sys._is_gil_enabled())"   # 1 False
java -version                                          # 21.x
```

Nếu dòng thứ hai in `0 True` hoặc `None True`, đó là bản thường, chưa phải free-threaded.

Với zsh, chạy `setopt interactivecomments` trước khi dán các lệnh có `# ...`. Không có lệnh này, zsh coi `#` là tham số và báo lỗi.

---

## 2. Bốn lệnh chạy

```
make test                            # verification simulator: 26 test, khoảng 4-5 phút
make smoke                           # kiểm hệ đo: 1 ô ngắn mỗi cơ chế + sim + phân tích, ghi vào /tmp/spe_smoke
make real-matrix && make sim-matrix  # lưới chính thức vào data/real và data/sim (chạy dài)
make analysis                        # bảng (a)-(c) và 9 biểu đồ (d) vào data/report/
```

| Lệnh | Kết quả đúng |
|---|---|
| `make test` | `Ran 26 tests ... OK`. Dòng `sanity x.csv ... disorder 1` ở giữa là cố ý (test kiểm rằng lỗi bị bắt). Nếu có FAIL: dừng |
| `make smoke` | Dòng `sanity` có `lost: 0`, `disorder: 0`, `max_cpu_overlap` ≤ c, `s_mean` gần 20. Thiếu `python3.13t` thì lệnh của cơ chế 2 báo lỗi và được bỏ qua |
| `make real-matrix` | 140 ô thật (c = 1, 2, 4; 5 rep), khoảng 3 giờ. Mỗi ô in `[i/N]`, `loadgen ... unfinished=0` và `sanity` |
| `make sim-matrix` | 140 ô sim, khoảng 10–11 phút. Mỗi ô in `jobs_left` = `inside`; không có `no real trace` |
| `make analysis` | In bảng ra màn hình rồi `written to data/report` |

**Thứ tự bắt buộc:** chạy lưới thật trước lưới sim. Sim lấy `s`, `d_io` và `d_net` từ `data/real` ở λ nhỏ nhất. Nếu chưa có số đo thật, sim cảnh báo `no real trace ... falling back to const`.

Dòng ước lượng thời gian của `sim-matrix` báo khoảng 1 phút, nhưng thực tế khoảng 10 phút. Sim chạy khoảng 1 200 job/s, còn `SIM_JOBS_PER_S` trong code là 8 000.

### 2.1 Chạy lưới thật an toàn (macOS)

Chạy **từng cơ chế một**, vì các cơ chế dùng chung port 9000 và chung CPU. Đóng ứng dụng nặng và cắm sạc trước khi chạy. Bọc lệnh bằng `caffeinate` để máy không sleep:

```
mkdir -p data/run_logs
nohup caffeinate -i make real-matrix ARGS="--only eventloop_py312" > data/run_logs/real_eventloop.log 2>&1 &
# chờ xong rồi mới chạy lệnh kế tiếp
nohup caffeinate -i make real-matrix ARGS="--only virtual_java21" > data/run_logs/real_java.log 2>&1 &
nohup caffeinate -i make real-matrix ARGS="--only threads_py313" > data/run_logs/real_threads.log 2>&1 &
```

| Việc | Lệnh |
|---|---|
| Xem tiến độ | `tail -f data/run_logs/<file>.log`, `ls data/real/*.csv \| wc -l`, `pgrep -fl run_matrix` |
| Chạy tiếp sau khi bị ngắt | chạy lại đúng lệnh đó, không thêm `--force` (các CSV đã có được bỏ qua) |
| Chạy lại một ô | xoá đúng file CSV của ô đó rồi chạy lại lệnh của cơ chế |
| Chạy c = 8 (sau cùng) | `make real-matrix ARGS="--c 8"` rồi `make sim-matrix ARGS="--c 8"`. Kết quả được đánh dấu `⚠hw` (máy 6 core vật lý), không dùng làm bằng chứng validation |

### 2.2 Dọn máy trước khi đo, và khi nào chạy lại một ô

Trước `make smoke` và trước lưới thật:

```
osascript -e 'quit app "Docker"'                            # đóng Docker Desktop nếu đang mở
pmset -g batt | head -1                                     # mong đợi: 'AC Power'
lsof -nP -iTCP:9000 -sTCP:LISTEN || echo "port 9000 free"   # mong đợi: port 9000 free
uptime                                                      # load average nên dưới 1 khi máy rảnh
```

- Đóng trình duyệt, ứng dụng chat, IDE nặng.
- Để máy thoáng. CPU laptop hạ xung khi nóng, làm `s_mean` tăng.

| Dấu hiệu trong log | Làm gì |
|---|---|
| `sanity` có `disorder > 0` hoặc `max_cpu_overlap > c` | Dừng và xem CSV. Từng gặp một lần do đồng hồ hệ thống bị chỉnh lùi (`docs/RESULTS.md` mục 1.3); trường hợp đó thì xoá CSV và chạy lại ô |
| `lost > 0`, `s_mean` lệch quá 10 %, hoặc lag trung bình > 2 ms | Dọn máy như trên, xoá CSV của ô đó, chạy lại lệnh của cơ chế (không cần `--force`) |
| Đổi `warmup_s` hoặc `duration_s` | Bắt buộc chạy lại cả lưới thật và lưới sim bằng `--force`, vì client dừng gửi ở `warmup_s + duration_s` |

Chỉ muốn xem tác động của một cửa sổ đo khác mà không đo lại: phân tích bằng một config tạm và thư mục `--data` riêng, như đã làm ở `docs/RESULTS.md` mục 8.4.

### 2.3 Tùy chọn của `run_matrix` (truyền qua `ARGS="..."`)

| Tùy chọn | Ý nghĩa |
|---|---|
| `--only <mechanism…>` | chỉ chạy các cơ chế này |
| `--c <c…>` | mức c (mặc định `c_default` = 1 2 4) |
| `--rho-offered <x…>` | mức tải (mặc định 0,2 0,5 0,8 0,9) |
| `--reps N` | số replication |
| `--force` | ghi đè CSV đã có |
| `--estimate` | chỉ in số ô và thời gian ước tính |
| `--config`, `--data` | config và thư mục dữ liệu khác (smoke dùng hai tùy chọn này) |

---

## 3. Cách đọc report (`data/report/`)

### 3.1 Bảng (a): tóm tắt từng ô (Real system và Simulation)

- Mỗi ô `(mechanism, c, lam)` là một dòng, giá trị dạng `trung bình ± nửa độ rộng CI 95 %` qua m rep.
- Các cột metric (định nghĩa ở `common/records.py`):
  - `throughput` (req/s);
  - `r_server` = `t_reply − t_recv_server` (mean và p95);
  - `r_client` = `t_recv_client − t_send`;
  - `w` = `t_cpu_start − t_io_end`;
  - `s` = `t_cpu_end − t_cpu_start`;
  - `utilization` (thời gian `burn` / c).
- `theory r`: d_io + M/D/1 khi c = 1; d_io + M/M/c khi c > 1, nhãn `approx.`, chỉ để tham khảo.
- `⚠hw` ở cột c: c + 1 lớn hơn số core vật lý (`physical_cores`).

### 3.2 Bảng (b): validation sim so với real

- Metric được so: `throughput`, `r_server_mean`, `r_server_p95`, `r_client_mean`.
- Các cột:
  - `real`: trung bình của hệ thật;
  - `sim (95% CI)`;
  - `rel. err` = (sim − real)/real, âm nghĩa là sim thấp hơn thật;
  - `real − sim (95% CI)`: CI của hiệu, không ghép cặp. 0 nằm ngoài CI nghĩa là khác nhau có ý nghĩa.
- **PASS** khi real nằm trong CI của sim, **hoặc** |rel. err| ≤ 10 % (quy ước nhóm, `PASS_REL`).
- Khi đọc cần nhớ hai điều (`docs/RESULTS.md` mục 4.2):
  - Throughput PASS là đương nhiên, vì sim và client dùng cùng chuỗi thời điểm đến.
  - Nhiều dòng PASS là nhờ ngưỡng 10 %, không phải nhờ CI.
- Cuối bảng liệt kê các ca FAIL.

### 3.3 Bảng (c): so sánh cơ chế trên hệ thật

- Mọi cặp cơ chế cùng `(c, lam)`. Cột `difference` = cơ chế trước − cơ chế sau.
- `significant = yes` khi 0 nằm ngoài CI 95 %.
- c = 1 so cả 3 cơ chế; c = 2 và c = 4 chỉ so threads với Java.

### 3.4 Biểu đồ (d)

9 hình trong `data/report/`, cũng được nhúng vào cuối `report.md` (phần (d)). Cách đọc từng hình, có số liệu:
`docs/RESULTS.md` mục 6.1.

| File | Metric | Đường chấm xám (tham chiếu) |
|---|---|---|
| `r_vs_rho.png` | `r_server` trung bình | d_io + M/D/1, chỉ ô c = 1 |
| `r_client_vs_rho.png` | `r_client` trung bình, gồm cả thời gian chờ được đọc | d_io + M/D/1, chỉ ô c = 1 |
| `r_p95_vs_rho.png` | `r_server` p95 | không có |
| `w_vs_rho.png` | `w`, thời gian chờ CPU | w của M/D/1, chỉ ô c = 1 |
| `s_vs_rho.png` | `s`, thời gian CPU mỗi request | s_cpu = 20 ms |
| `throughput_vs_rho.png` | throughput | X = λ |
| `utilization_vs_rho.png` | utilization mỗi đơn vị CPU | U = ρ_offered |
| `validation_rel_err.png` | bảng (b): (sim − real)/real cho 4 metric | dải xám ±10 %; chấm rỗng = FAIL |
| `mechanism_diff.png` | bảng (c): hiệu giữa các cặp cơ chế ± CI | đường 0; chấm rỗng = không có ý nghĩa thống kê |

- 7 hình metric: mỗi mức c một ô, trục x là `rho_offered`. Màu theo cơ chế; nét liền chấm đặc là hệ thật, nét đứt
  chấm rỗng là sim. Thanh lỗi là CI 95 %.
- 2 hình bảng: mỗi hàng là một metric, mỗi cột là một mức c.

### 3.5 Hai chế độ in số liệu phụ

| Lệnh | In ra |
|---|---|
| `python3 -m analysis.compare --transient` | initial data deletion của từng ô: các dòng `l (≈ giây)  mean_l  relative change`. Knee là chỗ đường cong phẳng lại |
| `python3 -m analysis.compare --evidence` | knee lớn nhất, `r_client` lớn nhất so với `drain_s`, tổng `lost`, h/mean của CI, khoảng `s_mean`, phân bố lag của client (đọc `data/run_logs/real_all.log`). Đây là số liệu cho `docs/CONSTANTS.md` |

Không dùng `--data data/real`: hai chế độ này tự đọc `<data>/real`.

---

## 4. Thư mục dữ liệu

| Thư mục / file | Do ai tạo | Nội dung |
|---|---|---|
| `experiments/config.json` | nhóm | tham số: `d_io_ms`, `s_cpu_ms`, cơ chế và mức c, `rho_offered_levels`, `reps`, `warmup_s`, `duration_s`, `drain_s`, tên chương trình, `sim_*`, `d_net_ms`, `physical_cores` |
| `data/real/{mech}_c{c}_l{lam}_r{rep}.csv` | `client/loadgen.py` | mỗi request một dòng, 7 mốc thời gian (schema ở `common/spec.py` `CSV_FIELDS`) |
| `data/real/logs/*.server.log` | `run_matrix.run_real_cell` | stderr của server: giá trị calibrate, lỗi |
| `data/sim/{mech}_c{c}_l{lam}_r{rep}.csv` | `scenarios/request_server_sim.py` | cùng schema với `data/real` |
| `data/report/report.md`, 9 file `*.png` | `analysis/compare.py` | bảng (a)–(c) và biểu đồ (d), hình được nhúng vào cuối `report.md` |
| `data/run_logs/*.log` | lệnh `nohup ... > file` (mục 2.1) | log chạy lưới. `--evidence` đọc `real_all.log`, nên đặt tên file đúng như vậy nếu muốn dùng chế độ này |
| `/tmp/spe_smoke/` | `make smoke` | config ngắn, `real/`, `sim/`, `report/` của smoke; không đụng `data/` |

---

## 5. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `FileNotFoundError: 'python3.13t'` hoặc `'java'` | PATH sai, hoặc ghi đường dẫn tuyệt đối vào `config.json` (mục 1) |
| `server exited before READY` | đọc `data/real/logs/<ô>.server.log`. Thường gặp: GIL đang bật, sai phiên bản Java, port 9000 bị chiếm (`lsof -nP -iTCP:9000 -sTCP:LISTEN`) |
| `sanity` WARNING vì `s_mean` lệch quá 10 %, hoặc `loadgen` WARNING vì lag trung bình > 2 ms | máy đang bận: đóng ứng dụng khác, xoá CSV của ô đó, chạy lại |
| `sanity` có `disorder > 0` hoặc `max_cpu_overlap > c` | đồng hồ hệ thống bị chỉnh, hoặc lỗi cơ chế: xem CSV, chạy lại ô đó |
| Sim báo `no real trace ... falling back to const` | thiếu ô thật ở λ nhỏ nhất: chạy bù ô đó, rồi chạy `make sim-matrix ARGS="--only <mechanism> --force"` |
| zsh báo `command not found: #` | chạy `setopt interactivecomments` |

Tài liệu khác (danh sách đầy đủ và thứ tự đọc ở `docs/README.md`):
- `docs/CODE_GUIDE.md`: giải thích code.
- `docs/CONSTANTS.md`: cơ sở của mọi số cứng.
- `docs/RESULTS.md`: kết quả và cách diễn giải.
- `docs/flow.md`: luồng gọi hàm.
