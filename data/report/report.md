## (a) Real system

| mechanism | c | lam | rho_offered | m | throughput | r_server_mean | r_server_p95 | r_client_mean | w_mean | s_mean | utilization | theory r |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| eventloop_py312 | 1 | 10 | 0.20 | 5 | 10.06 ± 0.16 | 124.97 ± 0.70 | 141.59 ± 1.48 | 130.08 ± 1.17 | 4.64 ± 0.52 | 20.33 ± 0.25 | 0.20 ± 0.00 | 122.50 (M/D/1) |
| eventloop_py312 | 1 | 25 | 0.50 | 5 | 25.02 ± 0.70 | 169.93 ± 57.07 | 353.46 ± 377.22 | 221.78 ± 123.96 | 49.53 ± 56.06 | 20.40 ± 1.07 | 0.51 ± 0.04 | 130.00 (M/D/1) |
| eventloop_py312 | 1 | 40 | 0.80 | 5 | 40.34 ± 0.53 | 344.75 ± 26.84 | 637.33 ± 39.90 | 548.49 ± 52.84 | 224.84 ± 26.39 | 19.91 ± 0.51 | 0.80 ± 0.02 | 160.00 (M/D/1) |
| eventloop_py312 | 1 | 45 | 0.90 | 5 | 45.22 ± 0.48 | 716.46 ± 136.10 | 1534.56 ± 486.33 | 1281.66 ± 273.56 | 596.39 ± 135.54 | 20.07 ± 0.59 | 0.90 ± 0.01 | 210.00 (M/D/1) |
| threads_py313 | 1 | 10 | 0.20 | 5 | 10.06 ± 0.16 | 130.03 ± 0.42 | 146.25 ± 0.90 | 131.56 ± 0.35 | 9.76 ± 0.10 | 20.20 ± 0.43 | 0.20 ± 0.00 | 122.50 (M/D/1) |
| threads_py313 | 1 | 25 | 0.50 | 5 | 25.02 ± 0.69 | 136.86 ± 1.32 | 165.92 ± 4.03 | 138.07 ± 1.27 | 16.75 ± 1.20 | 20.03 ± 0.23 | 0.50 ± 0.02 | 130.00 (M/D/1) |
| threads_py313 | 1 | 40 | 0.80 | 5 | 40.34 ± 0.53 | 165.93 ± 9.79 | 254.71 ± 31.24 | 166.86 ± 9.78 | 46.01 ± 9.26 | 19.84 ± 0.56 | 0.80 ± 0.02 | 160.00 (M/D/1) |
| threads_py313 | 1 | 45 | 0.90 | 5 | 45.22 ± 0.48 | 202.52 ± 32.85 | 350.42 ± 82.52 | 203.38 ± 32.82 | 82.85 ± 32.18 | 19.59 ± 0.68 | 0.89 ± 0.03 | 210.00 (M/D/1) |
| threads_py313 | 2 | 20 | 0.20 | 5 | 20.20 ± 0.61 | 127.33 ± 1.05 | 131.77 ± 2.29 | 128.69 ± 1.05 | 7.24 ± 0.21 | 20.04 ± 0.85 | 0.20 ± 0.01 | 120.83 (M/M/c approx.) |
| threads_py313 | 2 | 50 | 0.50 | 5 | 50.16 ± 0.56 | 130.01 ± 0.55 | 145.75 ± 1.84 | 131.07 ± 0.55 | 10.23 ± 0.42 | 19.72 ± 0.28 | 0.49 ± 0.01 | 126.67 (M/M/c approx.) |
| threads_py313 | 2 | 80 | 0.80 | 5 | 80.10 ± 1.25 | 142.74 ± 5.26 | 188.58 ± 13.15 | 143.63 ± 5.23 | 22.99 ± 4.70 | 19.68 ± 0.62 | 0.79 ± 0.03 | 155.56 (M/M/c approx.) |
| threads_py313 | 2 | 90 | 0.90 | 5 | 89.58 ± 0.89 | 183.15 ± 26.14 | 352.43 ± 212.72 | 185.62 ± 29.13 | 62.92 ± 26.18 | 20.10 ± 0.65 | 0.90 ± 0.03 | 205.26 (M/M/c approx.) |
| threads_py313 | 4 | 40 | 0.20 | 5 | 40.34 ± 0.53 | 127.07 ± 0.96 | 130.91 ± 1.13 | 128.21 ± 0.90 | 6.56 ± 0.09 | 20.46 ± 0.99 | 0.21 ± 0.01 | 120.06 (M/M/c approx.) |
| threads_py313 | 4 | 100 | 0.50 | 5 | 99.83 ± 0.81 | 126.97 ± 1.32 | 135.16 ± 2.86 | 127.95 ± 1.45 | 7.32 ± 0.65 | 19.59 ± 0.79 | 0.49 ± 0.02 | 121.74 (M/M/c approx.) |
| threads_py313 | 4 | 160 | 0.80 | 5 | 159.26 ± 0.69 | 133.00 ± 1.18 | 156.52 ± 5.43 | 133.86 ± 1.20 | 13.30 ± 0.99 | 19.65 ± 0.22 | 0.78 ± 0.01 | 134.91 (M/M/c approx.) |
| threads_py313 | 4 | 180 | 0.90 | 5 | 179.24 ± 0.42 | 149.26 ± 10.47 | 204.08 ± 29.99 | 150.19 ± 10.52 | 29.23 ± 9.97 | 19.97 ± 0.59 | 0.90 ± 0.03 | 159.39 (M/M/c approx.) |
| virtual_java21 | 1 | 10 | 0.20 | 5 | 10.06 ± 0.16 | 128.07 ± 0.76 | 145.36 ± 1.30 | 132.59 ± 1.08 | 7.09 ± 0.72 | 20.92 ± 0.19 | 0.21 ± 0.00 | 122.50 (M/D/1) |
| virtual_java21 | 1 | 25 | 0.50 | 5 | 25.02 ± 0.70 | 142.50 ± 3.32 | 186.47 ± 7.62 | 158.38 ± 5.44 | 22.09 ± 3.29 | 20.38 ± 0.09 | 0.51 ± 0.01 | 130.00 (M/D/1) |
| virtual_java21 | 1 | 40 | 0.80 | 5 | 40.34 ± 0.53 | 201.90 ± 12.94 | 347.48 ± 59.26 | 273.45 ± 24.32 | 81.71 ± 12.88 | 20.17 ± 0.09 | 0.81 ± 0.01 | 160.00 (M/D/1) |
| virtual_java21 | 1 | 45 | 0.90 | 5 | 45.22 ± 0.48 | 302.93 ± 22.60 | 598.01 ± 110.68 | 474.94 ± 47.22 | 182.83 ± 22.60 | 20.09 ± 0.02 | 0.91 ± 0.01 | 210.00 (M/D/1) |
| virtual_java21 | 2 | 20 | 0.20 | 5 | 20.20 ± 0.61 | 127.19 ± 0.30 | 132.57 ± 1.30 | 129.46 ± 0.53 | 6.30 ± 0.26 | 20.85 ± 0.06 | 0.21 ± 0.01 | 120.83 (M/M/c approx.) |
| virtual_java21 | 2 | 50 | 0.50 | 5 | 50.16 ± 0.56 | 139.59 ± 6.25 | 183.70 ± 23.47 | 155.18 ± 12.42 | 19.21 ± 6.26 | 20.37 ± 0.03 | 0.51 ± 0.01 | 126.67 (M/M/c approx.) |
| virtual_java21 | 2 | 80 | 0.80 | 5 | 80.09 ± 1.25 | 237.98 ± 94.46 | 402.00 ± 171.91 | 336.41 ± 171.77 | 117.85 ± 94.51 | 20.12 ± 0.05 | 0.81 ± 0.01 | 155.56 (M/M/c approx.) |
| virtual_java21 | 2 | 90 | 0.90 | 5 | 89.58 ± 0.88 | 365.00 ± 226.32 | 659.33 ± 415.23 | 585.04 ± 424.09 | 244.92 ± 226.34 | 20.07 ± 0.03 | 0.90 ± 0.01 | 205.26 (M/M/c approx.) |
| virtual_java21 | 4 | 40 | 0.20 | 5 | 40.34 ± 0.53 | 124.89 ± 0.13 | 131.12 ± 0.05 | 126.08 ± 0.16 | 4.30 ± 0.09 | 20.57 ± 0.06 | 0.21 ± 0.00 | 120.06 (M/M/c approx.) |
| virtual_java21 | 4 | 100 | 0.50 | 5 | 99.83 ± 0.81 | 128.27 ± 2.67 | 151.01 ± 14.63 | 133.89 ± 5.17 | 7.96 ± 2.66 | 20.30 ± 0.05 | 0.51 ± 0.01 | 121.74 (M/M/c approx.) |
| virtual_java21 | 4 | 160 | 0.80 | 5 | 159.27 ± 0.69 | 281.69 ± 78.89 | 471.19 ± 99.94 | 417.60 ± 146.28 | 161.58 ± 78.91 | 20.10 ± 0.05 | 0.80 ± 0.00 | 134.91 (M/M/c approx.) |
| virtual_java21 | 4 | 180 | 0.90 | 5 | 179.24 ± 0.43 | 466.37 ± 207.41 | 830.50 ± 390.04 | 780.34 ± 397.36 | 346.26 ± 207.42 | 20.11 ± 0.05 | 0.90 ± 0.01 | 159.39 (M/M/c approx.) |

theory r: M/D/1 for c = 1; for c > 1 M/M/c is an approximation that does not hold for deterministic service. ⚠hw: c + 1 > physical cores, hardware limit, not validation evidence.

## (a) Simulation

| mechanism | c | lam | rho_offered | m | throughput | r_server_mean | r_server_p95 | r_client_mean | w_mean | s_mean | utilization | theory r |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| eventloop_py312 | 1 | 10 | 0.20 | 5 | 10.06 ± 0.16 | 123.54 ± 0.42 | 139.65 ± 0.92 | 127.19 ± 0.51 | 3.23 ± 0.21 | 20.30 ± 0.27 | 0.20 ± 0.00 | 122.50 (M/D/1) |
| eventloop_py312 | 1 | 25 | 0.50 | 5 | 25.02 ± 0.70 | 135.61 ± 1.90 | 181.11 ± 9.80 | 149.39 ± 2.69 | 15.29 ± 1.90 | 20.32 ± 0.13 | 0.51 ± 0.01 | 130.00 (M/D/1) |
| eventloop_py312 | 1 | 40 | 0.80 | 5 | 40.34 ± 0.53 | 196.20 ± 13.03 | 349.14 ± 44.84 | 268.42 ± 24.49 | 75.87 ± 13.03 | 20.33 ± 0.06 | 0.82 ± 0.01 | 160.00 (M/D/1) |
| eventloop_py312 | 1 | 45 | 0.90 | 5 | 45.23 ± 0.47 | 309.44 ± 39.26 | 626.09 ± 99.69 | 493.46 ± 75.37 | 189.11 ± 39.23 | 20.33 ± 0.07 | 0.92 ± 0.01 | 210.00 (M/D/1) |
| threads_py313 | 1 | 10 | 0.20 | 5 | 10.06 ± 0.16 | 123.21 ± 0.18 | 138.32 ± 0.66 | 124.64 ± 0.20 | 2.92 ± 0.11 | 20.29 ± 0.20 | 0.20 ± 0.00 | 122.50 (M/D/1) |
| threads_py313 | 1 | 25 | 0.50 | 5 | 25.02 ± 0.70 | 130.60 ± 1.10 | 161.57 ± 4.10 | 132.04 ± 1.10 | 10.32 ± 1.13 | 20.29 ± 0.07 | 0.51 ± 0.01 | 130.00 (M/D/1) |
| threads_py313 | 1 | 40 | 0.80 | 5 | 40.34 ± 0.53 | 166.25 ± 2.77 | 270.15 ± 13.95 | 167.68 ± 2.77 | 45.94 ± 2.81 | 20.31 ± 0.04 | 0.82 ± 0.01 | 160.00 (M/D/1) |
| threads_py313 | 1 | 45 | 0.90 | 5 | 45.23 ± 0.47 | 225.80 ± 6.28 | 425.45 ± 23.99 | 227.24 ± 6.29 | 105.51 ± 6.29 | 20.30 ± 0.04 | 0.92 ± 0.01 | 210.00 (M/D/1) |
| threads_py313 | 2 | 20 | 0.20 | 5 | 20.20 ± 0.61 | 120.62 ± 0.15 | 123.72 ± 2.18 | 121.80 ± 0.14 | 0.53 ± 0.14 | 20.09 ± 0.08 | 0.20 ± 0.01 | 120.83 (M/M/c approx.) |
| threads_py313 | 2 | 50 | 0.50 | 5 | 50.16 ± 0.56 | 123.76 ± 0.15 | 139.08 ± 0.92 | 124.95 ± 0.16 | 3.66 ± 0.17 | 20.10 ± 0.04 | 0.50 ± 0.01 | 126.67 (M/M/c approx.) |
| threads_py313 | 2 | 80 | 0.80 | 5 | 80.10 ± 1.25 | 138.84 ± 2.40 | 187.40 ± 7.66 | 140.02 ± 2.40 | 18.75 ± 2.37 | 20.08 ± 0.04 | 0.80 ± 0.01 | 155.56 (M/M/c approx.) |
| threads_py313 | 2 | 90 | 0.90 | 5 | 89.59 ± 0.88 | 161.13 ± 6.88 | 249.55 ± 18.12 | 162.31 ± 6.88 | 41.05 ± 6.84 | 20.08 ± 0.05 | 0.90 ± 0.01 | 205.26 (M/M/c approx.) |
| threads_py313 | 4 | 40 | 0.20 | 5 | 40.34 ± 0.53 | 120.55 ± 0.05 | 122.53 ± 0.30 | 121.50 ± 0.05 | 0.04 ± 0.02 | 20.51 ± 0.03 | 0.21 ± 0.00 | 120.06 (M/M/c approx.) |
| threads_py313 | 4 | 100 | 0.50 | 5 | 99.84 ± 0.82 | 121.64 ± 0.09 | 129.70 ± 0.54 | 122.59 ± 0.10 | 1.16 ± 0.09 | 20.49 ± 0.04 | 0.51 ± 0.00 | 121.74 (M/M/c approx.) |
| threads_py313 | 4 | 160 | 0.80 | 5 | 159.28 ± 0.69 | 129.48 ± 1.11 | 155.19 ± 4.33 | 130.42 ± 1.11 | 8.99 ± 1.12 | 20.49 ± 0.02 | 0.82 ± 0.00 | 134.91 (M/M/c approx.) |
| threads_py313 | 4 | 180 | 0.90 | 5 | 179.26 ± 0.43 | 146.97 ± 5.09 | 206.60 ± 20.51 | 147.91 ± 5.09 | 26.47 ± 5.09 | 20.50 ± 0.01 | 0.92 ± 0.00 | 159.39 (M/M/c approx.) |
| virtual_java21 | 1 | 10 | 0.20 | 5 | 10.06 ± 0.16 | 124.36 ± 0.50 | 141.16 ± 1.12 | 128.38 ± 0.66 | 3.46 ± 0.23 | 20.90 ± 0.33 | 0.21 ± 0.00 | 122.50 (M/D/1) |
| virtual_java21 | 1 | 25 | 0.50 | 5 | 25.02 ± 0.70 | 138.05 ± 2.60 | 188.28 ± 13.21 | 153.68 ± 4.05 | 17.13 ± 2.60 | 20.92 ± 0.14 | 0.52 ± 0.01 | 130.00 (M/D/1) |
| virtual_java21 | 1 | 40 | 0.80 | 5 | 40.34 ± 0.53 | 216.83 ± 22.01 | 410.76 ± 86.03 | 306.78 ± 41.57 | 95.89 ± 21.97 | 20.94 ± 0.08 | 0.85 ± 0.01 | 160.00 (M/D/1) |
| virtual_java21 | 1 | 45 | 0.90 | 5 | 45.23 ± 0.47 | 409.64 ± 111.62 | 872.41 ± 367.19 | 694.11 ± 216.78 | 288.70 ± 111.56 | 20.94 ± 0.09 | 0.95 ± 0.01 | 210.00 (M/D/1) |
| virtual_java21 | 2 | 20 | 0.20 | 5 | 20.20 ± 0.61 | 121.50 ± 0.14 | 125.73 ± 1.81 | 123.03 ± 0.22 | 0.63 ± 0.14 | 20.87 ± 0.09 | 0.21 ± 0.01 | 120.83 (M/M/c approx.) |
| virtual_java21 | 2 | 50 | 0.50 | 5 | 50.16 ± 0.56 | 126.35 ± 0.38 | 145.44 ± 2.30 | 132.50 ± 0.52 | 5.46 ± 0.36 | 20.89 ± 0.06 | 0.52 ± 0.01 | 126.67 (M/M/c approx.) |
| virtual_java21 | 2 | 80 | 0.80 | 5 | 80.10 ± 1.25 | 164.75 ± 8.90 | 254.67 ± 27.64 | 206.38 ± 16.82 | 43.87 ± 8.87 | 20.88 ± 0.05 | 0.84 ± 0.01 | 155.56 (M/M/c approx.) |
| virtual_java21 | 2 | 90 | 0.90 | 5 | 89.59 ± 0.88 | 249.41 ± 21.92 | 456.53 ± 65.35 | 376.47 ± 44.70 | 128.54 ± 21.87 | 20.87 ± 0.05 | 0.94 ± 0.01 | 205.26 (M/M/c approx.) |
| virtual_java21 | 4 | 40 | 0.20 | 5 | 40.34 ± 0.53 | 120.68 ± 0.05 | 121.26 ± 0.01 | 121.57 ± 0.05 | 0.04 ± 0.02 | 20.63 ± 0.04 | 0.21 ± 0.00 | 120.06 (M/M/c approx.) |
| virtual_java21 | 4 | 100 | 0.50 | 5 | 99.84 ± 0.82 | 122.03 ± 0.14 | 131.07 ± 0.89 | 124.25 ± 0.26 | 1.41 ± 0.12 | 20.61 ± 0.04 | 0.51 ± 0.01 | 121.74 (M/M/c approx.) |
| virtual_java21 | 4 | 160 | 0.80 | 5 | 159.28 ± 0.69 | 137.49 ± 2.77 | 176.34 ± 10.11 | 154.14 ± 5.07 | 16.87 ± 2.77 | 20.61 ± 0.02 | 0.82 ± 0.00 | 134.91 (M/M/c approx.) |
| virtual_java21 | 4 | 180 | 0.90 | 5 | 179.26 ± 0.43 | 177.99 ± 10.98 | 289.98 ± 58.76 | 234.56 ± 21.70 | 57.37 ± 10.98 | 20.62 ± 0.01 | 0.92 ± 0.00 | 159.39 (M/M/c approx.) |

theory r: M/D/1 for c = 1; for c > 1 M/M/c is an approximation that does not hold for deterministic service. ⚠hw: c + 1 > physical cores, hardware limit, not validation evidence.

## (b) Validation sim vs real

| mechanism | c | lam | metric | real | sim (95% CI) | rel. err | real − sim (95% CI) | result |
|---|---|---|---|---|---|---|---|---|
| eventloop_py312 | 1 | 10.0 | throughput | 10.06 | 10.06 ± 0.16 | +0.0% | 0.00 ± 0.18 | PASS |
| eventloop_py312 | 1 | 10.0 | r_server_mean | 124.97 | 123.54 ± 0.42 | -1.1% | 1.44 ± 0.68 | PASS |
| eventloop_py312 | 1 | 10.0 | r_server_p95 | 141.59 | 139.65 ± 0.92 | -1.4% | 1.94 ± 1.44 | PASS |
| eventloop_py312 | 1 | 10.0 | r_client_mean | 130.08 | 127.19 ± 0.51 | -2.2% | 2.88 ± 1.11 | PASS |
| eventloop_py312 | 1 | 25.0 | throughput | 25.02 | 25.02 ± 0.70 | +0.0% | 0.00 ± 0.79 | PASS |
| eventloop_py312 | 1 | 25.0 | r_server_mean | 169.93 | 135.61 ± 1.90 | -20.2% | 34.32 ± 57.03 | FAIL |
| eventloop_py312 | 1 | 25.0 | r_server_p95 | 353.46 | 181.11 ± 9.80 | -48.8% | 172.35 ± 377.05 | FAIL |
| eventloop_py312 | 1 | 25.0 | r_client_mean | 221.78 | 149.39 ± 2.69 | -32.6% | 72.39 ± 123.92 | FAIL |
| eventloop_py312 | 1 | 40.0 | throughput | 40.34 | 40.34 ± 0.53 | +0.0% | 0.00 ± 0.60 | PASS |
| eventloop_py312 | 1 | 40.0 | r_server_mean | 344.75 | 196.20 ± 13.03 | -43.1% | 148.54 ± 25.66 | FAIL |
| eventloop_py312 | 1 | 40.0 | r_server_p95 | 637.33 | 349.14 ± 44.84 | -45.2% | 288.19 ± 48.27 | FAIL |
| eventloop_py312 | 1 | 40.0 | r_client_mean | 548.49 | 268.42 ± 24.49 | -51.1% | 280.07 ± 50.45 | FAIL |
| eventloop_py312 | 1 | 45.0 | throughput | 45.22 | 45.23 ± 0.47 | +0.0% | -0.00 ± 0.54 | PASS |
| eventloop_py312 | 1 | 45.0 | r_server_mean | 716.46 | 309.44 ± 39.26 | -56.8% | 407.02 ± 131.21 | FAIL |
| eventloop_py312 | 1 | 45.0 | r_server_p95 | 1534.56 | 626.09 ± 99.69 | -59.2% | 908.47 ± 475.31 | FAIL |
| eventloop_py312 | 1 | 45.0 | r_client_mean | 1281.66 | 493.46 ± 75.37 | -61.5% | 788.20 ± 264.24 | FAIL |
| threads_py313 | 1 | 10.0 | throughput | 10.06 | 10.06 ± 0.16 | +0.0% | 0.00 ± 0.18 | PASS |
| threads_py313 | 1 | 10.0 | r_server_mean | 130.03 | 123.21 ± 0.18 | -5.2% | 6.82 ± 0.41 | PASS |
| threads_py313 | 1 | 10.0 | r_server_p95 | 146.25 | 138.32 ± 0.66 | -5.4% | 7.93 ± 0.91 | PASS |
| threads_py313 | 1 | 10.0 | r_client_mean | 131.56 | 124.64 ± 0.20 | -5.3% | 6.92 ± 0.34 | PASS |
| threads_py313 | 1 | 25.0 | throughput | 25.02 | 25.02 ± 0.70 | +0.0% | -0.00 ± 0.79 | PASS |
| threads_py313 | 1 | 25.0 | r_server_mean | 136.86 | 130.60 ± 1.10 | -4.6% | 6.25 ± 1.39 | PASS |
| threads_py313 | 1 | 25.0 | r_server_p95 | 165.92 | 161.57 ± 4.10 | -2.6% | 4.35 ± 4.61 | PASS |
| threads_py313 | 1 | 25.0 | r_client_mean | 138.07 | 132.04 ± 1.10 | -4.4% | 6.04 ± 1.35 | PASS |
| threads_py313 | 1 | 40.0 | throughput | 40.34 | 40.34 ± 0.53 | +0.0% | 0.00 ± 0.60 | PASS |
| threads_py313 | 1 | 40.0 | r_server_mean | 165.93 | 166.25 ± 2.77 | +0.2% | -0.31 ± 9.45 | PASS |
| threads_py313 | 1 | 40.0 | r_server_p95 | 254.71 | 270.15 ± 13.95 | +6.1% | -15.45 ± 29.80 | PASS |
| threads_py313 | 1 | 40.0 | r_client_mean | 166.86 | 167.68 ± 2.77 | +0.5% | -0.82 ± 9.44 | PASS |
| threads_py313 | 1 | 45.0 | throughput | 45.22 | 45.23 ± 0.47 | +0.0% | -0.00 ± 0.54 | PASS |
| threads_py313 | 1 | 45.0 | r_server_mean | 202.52 | 225.80 ± 6.28 | +11.5% | -23.29 ± 32.18 | FAIL |
| threads_py313 | 1 | 45.0 | r_server_p95 | 350.42 | 425.45 ± 23.99 | +21.4% | -75.03 ± 79.54 | FAIL |
| threads_py313 | 1 | 45.0 | r_client_mean | 203.38 | 227.24 ± 6.29 | +11.7% | -23.86 ± 32.16 | FAIL |
| threads_py313 | 2 | 20.0 | throughput | 20.20 | 20.20 ± 0.61 | +0.0% | 0.00 ± 0.70 | PASS |
| threads_py313 | 2 | 20.0 | r_server_mean | 127.33 | 120.62 ± 0.15 | -5.3% | 6.71 ± 1.03 | PASS |
| threads_py313 | 2 | 20.0 | r_server_p95 | 131.77 | 123.72 ± 2.18 | -6.1% | 8.05 ± 2.54 | PASS |
| threads_py313 | 2 | 20.0 | r_client_mean | 128.69 | 121.80 ± 0.14 | -5.4% | 6.89 ± 1.04 | PASS |
| threads_py313 | 2 | 50.0 | throughput | 50.16 | 50.16 ± 0.56 | -0.0% | 0.00 ± 0.64 | PASS |
| threads_py313 | 2 | 50.0 | r_server_mean | 130.01 | 123.76 ± 0.15 | -4.8% | 6.24 ± 0.54 | PASS |
| threads_py313 | 2 | 50.0 | r_server_p95 | 145.75 | 139.08 ± 0.92 | -4.6% | 6.67 ± 1.77 | PASS |
| threads_py313 | 2 | 50.0 | r_client_mean | 131.07 | 124.95 ± 0.16 | -4.7% | 6.11 ± 0.53 | PASS |
| threads_py313 | 2 | 80.0 | throughput | 80.10 | 80.10 ± 1.25 | +0.0% | -0.00 ± 1.42 | PASS |
| threads_py313 | 2 | 80.0 | r_server_mean | 142.74 | 138.84 ± 2.40 | -2.7% | 3.90 ± 5.02 | PASS |
| threads_py313 | 2 | 80.0 | r_server_p95 | 188.58 | 187.40 ± 7.66 | -0.6% | 1.18 ± 12.74 | PASS |
| threads_py313 | 2 | 80.0 | r_client_mean | 143.63 | 140.02 ± 2.40 | -2.5% | 3.61 ± 4.99 | PASS |
| threads_py313 | 2 | 90.0 | throughput | 89.58 | 89.59 ± 0.88 | +0.0% | -0.00 ± 1.01 | PASS |
| threads_py313 | 2 | 90.0 | r_server_mean | 183.15 | 161.13 ± 6.88 | -12.0% | 22.01 ± 25.29 | FAIL |
| threads_py313 | 2 | 90.0 | r_server_p95 | 352.43 | 249.55 ± 18.12 | -29.2% | 102.88 ± 211.71 | FAIL |
| threads_py313 | 2 | 90.0 | r_client_mean | 185.62 | 162.31 ± 6.88 | -12.6% | 23.31 ± 28.32 | FAIL |
| threads_py313 | 4 | 40.0 | throughput | 40.34 | 40.34 ± 0.53 | +0.0% | 0.00 ± 0.60 | PASS |
| threads_py313 | 4 | 40.0 | r_server_mean | 127.07 | 120.55 ± 0.05 | -5.1% | 6.52 ± 0.96 | PASS |
| threads_py313 | 4 | 40.0 | r_server_p95 | 130.91 | 122.53 ± 0.30 | -6.4% | 8.38 ± 1.09 | PASS |
| threads_py313 | 4 | 40.0 | r_client_mean | 128.21 | 121.50 ± 0.05 | -5.2% | 6.71 ± 0.90 | PASS |
| threads_py313 | 4 | 100.0 | throughput | 99.83 | 99.84 ± 0.82 | +0.0% | -0.01 ± 0.93 | PASS |
| threads_py313 | 4 | 100.0 | r_server_mean | 126.97 | 121.64 ± 0.09 | -4.2% | 5.33 ± 1.31 | PASS |
| threads_py313 | 4 | 100.0 | r_server_p95 | 135.16 | 129.70 ± 0.54 | -4.0% | 5.46 ± 2.80 | PASS |
| threads_py313 | 4 | 100.0 | r_client_mean | 127.95 | 122.59 ± 0.10 | -4.2% | 5.37 ± 1.45 | PASS |
| threads_py313 | 4 | 160.0 | throughput | 159.26 | 159.28 ± 0.69 | +0.0% | -0.02 ± 0.79 | PASS |
| threads_py313 | 4 | 160.0 | r_server_mean | 133.00 | 129.48 ± 1.11 | -2.7% | 3.53 ± 1.30 | PASS |
| threads_py313 | 4 | 160.0 | r_server_p95 | 156.52 | 155.19 ± 4.33 | -0.8% | 1.33 ± 5.62 | PASS |
| threads_py313 | 4 | 160.0 | r_client_mean | 133.86 | 130.42 ± 1.11 | -2.6% | 3.44 ± 1.31 | PASS |
| threads_py313 | 4 | 180.0 | throughput | 179.24 | 179.26 ± 0.43 | +0.0% | -0.01 ± 0.48 | PASS |
| threads_py313 | 4 | 180.0 | r_server_mean | 149.26 | 146.97 ± 5.09 | -1.5% | 2.29 ± 10.01 | PASS |
| threads_py313 | 4 | 180.0 | r_server_p95 | 204.08 | 206.60 ± 20.51 | +1.2% | -2.52 ± 29.81 | PASS |
| threads_py313 | 4 | 180.0 | r_client_mean | 150.19 | 147.91 ± 5.09 | -1.5% | 2.28 ± 10.05 | PASS |
| virtual_java21 | 1 | 10.0 | throughput | 10.06 | 10.06 ± 0.16 | +0.0% | 0.00 ± 0.18 | PASS |
| virtual_java21 | 1 | 10.0 | r_server_mean | 128.07 | 124.36 ± 0.50 | -2.9% | 3.71 ± 0.75 | PASS |
| virtual_java21 | 1 | 10.0 | r_server_p95 | 145.36 | 141.16 ± 1.12 | -2.9% | 4.20 ± 1.38 | PASS |
| virtual_java21 | 1 | 10.0 | r_client_mean | 132.59 | 128.38 ± 0.66 | -3.2% | 4.21 ± 1.05 | PASS |
| virtual_java21 | 1 | 25.0 | throughput | 25.02 | 25.02 ± 0.70 | +0.0% | 0.00 ± 0.79 | PASS |
| virtual_java21 | 1 | 25.0 | r_server_mean | 142.50 | 138.05 ± 2.60 | -3.1% | 4.45 ± 3.42 | PASS |
| virtual_java21 | 1 | 25.0 | r_server_p95 | 186.47 | 188.28 ± 13.21 | +1.0% | -1.81 ± 12.79 | PASS |
| virtual_java21 | 1 | 25.0 | r_client_mean | 158.38 | 153.68 ± 4.05 | -3.0% | 4.70 ± 5.52 | PASS |
| virtual_java21 | 1 | 40.0 | throughput | 40.34 | 40.34 ± 0.53 | +0.0% | 0.00 ± 0.60 | PASS |
| virtual_java21 | 1 | 40.0 | r_server_mean | 201.90 | 216.83 ± 22.01 | +7.4% | -14.93 ± 21.35 | PASS |
| virtual_java21 | 1 | 40.0 | r_server_p95 | 347.48 | 410.76 ± 86.03 | +18.2% | -63.27 ± 85.64 | PASS |
| virtual_java21 | 1 | 40.0 | r_client_mean | 273.45 | 306.78 ± 41.57 | +12.2% | -33.33 ± 40.30 | PASS |
| virtual_java21 | 1 | 45.0 | throughput | 45.22 | 45.23 ± 0.47 | +0.0% | -0.00 ± 0.54 | PASS |
| virtual_java21 | 1 | 45.0 | r_server_mean | 302.93 | 409.64 ± 111.62 | +35.2% | -106.70 ± 109.13 | PASS |
| virtual_java21 | 1 | 45.0 | r_server_p95 | 598.01 | 872.41 ± 367.19 | +45.9% | -274.40 ± 353.37 | PASS |
| virtual_java21 | 1 | 45.0 | r_client_mean | 474.94 | 694.11 ± 216.78 | +46.1% | -219.18 ± 211.40 | FAIL |
| virtual_java21 | 2 | 20.0 | throughput | 20.20 | 20.20 ± 0.61 | +0.0% | 0.00 ± 0.70 | PASS |
| virtual_java21 | 2 | 20.0 | r_server_mean | 127.19 | 121.50 ± 0.14 | -4.5% | 5.69 ± 0.28 | PASS |
| virtual_java21 | 2 | 20.0 | r_server_p95 | 132.57 | 125.73 ± 1.81 | -5.2% | 6.84 ± 1.81 | PASS |
| virtual_java21 | 2 | 20.0 | r_client_mean | 129.46 | 123.03 ± 0.22 | -5.0% | 6.43 ± 0.51 | PASS |
| virtual_java21 | 2 | 50.0 | throughput | 50.16 | 50.16 ± 0.56 | +0.0% | 0.00 ± 0.64 | PASS |
| virtual_java21 | 2 | 50.0 | r_server_mean | 139.59 | 126.35 ± 0.38 | -9.5% | 13.24 ± 6.23 | PASS |
| virtual_java21 | 2 | 50.0 | r_server_p95 | 183.70 | 145.44 ± 2.30 | -20.8% | 38.26 ± 23.32 | FAIL |
| virtual_java21 | 2 | 50.0 | r_client_mean | 155.18 | 132.50 ± 0.52 | -14.6% | 22.68 ± 12.41 | FAIL |
| virtual_java21 | 2 | 80.0 | throughput | 80.09 | 80.10 ± 1.25 | +0.0% | -0.01 ± 1.42 | PASS |
| virtual_java21 | 2 | 80.0 | r_server_mean | 237.98 | 164.75 ± 8.90 | -30.8% | 73.23 ± 93.92 | FAIL |
| virtual_java21 | 2 | 80.0 | r_server_p95 | 402.00 | 254.67 ± 27.64 | -36.6% | 147.33 ± 169.29 | FAIL |
| virtual_java21 | 2 | 80.0 | r_client_mean | 336.41 | 206.38 ± 16.82 | -38.7% | 130.03 ± 170.71 | FAIL |
| virtual_java21 | 2 | 90.0 | throughput | 89.58 | 89.59 ± 0.88 | +0.0% | -0.01 ± 1.00 | PASS |
| virtual_java21 | 2 | 90.0 | r_server_mean | 365.00 | 249.41 ± 21.92 | -31.7% | 115.58 ± 224.95 | FAIL |
| virtual_java21 | 2 | 90.0 | r_server_p95 | 659.33 | 456.53 ± 65.35 | -30.8% | 202.80 ± 409.13 | FAIL |
| virtual_java21 | 2 | 90.0 | r_client_mean | 585.04 | 376.47 ± 44.70 | -35.6% | 208.56 ± 421.07 | FAIL |
| virtual_java21 | 4 | 40.0 | throughput | 40.34 | 40.34 ± 0.53 | +0.0% | 0.00 ± 0.60 | PASS |
| virtual_java21 | 4 | 40.0 | r_server_mean | 124.89 | 120.68 ± 0.05 | -3.4% | 4.21 ± 0.12 | PASS |
| virtual_java21 | 4 | 40.0 | r_server_p95 | 131.12 | 121.26 ± 0.01 | -7.5% | 9.85 ± 0.04 | PASS |
| virtual_java21 | 4 | 40.0 | r_client_mean | 126.08 | 121.57 ± 0.05 | -3.6% | 4.51 ± 0.15 | PASS |
| virtual_java21 | 4 | 100.0 | throughput | 99.83 | 99.84 ± 0.82 | +0.0% | -0.01 ± 0.93 | PASS |
| virtual_java21 | 4 | 100.0 | r_server_mean | 128.27 | 122.03 ± 0.14 | -4.9% | 6.25 ± 2.67 | PASS |
| virtual_java21 | 4 | 100.0 | r_server_p95 | 151.01 | 131.07 ± 0.89 | -13.2% | 19.94 ± 14.59 | FAIL |
| virtual_java21 | 4 | 100.0 | r_client_mean | 133.89 | 124.25 ± 0.26 | -7.2% | 9.65 ± 5.16 | PASS |
| virtual_java21 | 4 | 160.0 | throughput | 159.27 | 159.28 ± 0.69 | +0.0% | -0.01 ± 0.79 | PASS |
| virtual_java21 | 4 | 160.0 | r_server_mean | 281.69 | 137.49 ± 2.77 | -51.2% | 144.21 ± 78.83 | FAIL |
| virtual_java21 | 4 | 160.0 | r_server_p95 | 471.19 | 176.34 ± 10.11 | -62.6% | 294.86 ± 99.28 | FAIL |
| virtual_java21 | 4 | 160.0 | r_client_mean | 417.60 | 154.14 ± 5.07 | -63.1% | 263.46 ± 146.16 | FAIL |
| virtual_java21 | 4 | 180.0 | throughput | 179.24 | 179.26 ± 0.43 | +0.0% | -0.02 ± 0.49 | PASS |
| virtual_java21 | 4 | 180.0 | r_server_mean | 466.37 | 177.99 ± 10.98 | -61.8% | 288.39 ± 207.02 | FAIL |
| virtual_java21 | 4 | 180.0 | r_server_p95 | 830.50 | 289.98 ± 58.76 | -65.1% | 540.53 ± 384.73 | FAIL |
| virtual_java21 | 4 | 180.0 | r_client_mean | 780.34 | 234.56 ± 21.70 | -69.9% | 545.78 ± 396.57 | FAIL |

FAIL: ('eventloop_py312', 1, 25.0) r_server_mean, ('eventloop_py312', 1, 25.0) r_server_p95, ('eventloop_py312', 1, 25.0) r_client_mean, ('eventloop_py312', 1, 40.0) r_server_mean, ('eventloop_py312', 1, 40.0) r_server_p95, ('eventloop_py312', 1, 40.0) r_client_mean, ('eventloop_py312', 1, 45.0) r_server_mean, ('eventloop_py312', 1, 45.0) r_server_p95, ('eventloop_py312', 1, 45.0) r_client_mean, ('threads_py313', 1, 45.0) r_server_mean, ('threads_py313', 1, 45.0) r_server_p95, ('threads_py313', 1, 45.0) r_client_mean, ('threads_py313', 2, 90.0) r_server_mean, ('threads_py313', 2, 90.0) r_server_p95, ('threads_py313', 2, 90.0) r_client_mean, ('virtual_java21', 1, 45.0) r_client_mean, ('virtual_java21', 2, 50.0) r_server_p95, ('virtual_java21', 2, 50.0) r_client_mean, ('virtual_java21', 2, 80.0) r_server_mean, ('virtual_java21', 2, 80.0) r_server_p95, ('virtual_java21', 2, 80.0) r_client_mean, ('virtual_java21', 2, 90.0) r_server_mean, ('virtual_java21', 2, 90.0) r_server_p95, ('virtual_java21', 2, 90.0) r_client_mean, ('virtual_java21', 4, 100.0) r_server_p95, ('virtual_java21', 4, 160.0) r_server_mean, ('virtual_java21', 4, 160.0) r_server_p95, ('virtual_java21', 4, 160.0) r_client_mean, ('virtual_java21', 4, 180.0) r_server_mean, ('virtual_java21', 4, 180.0) r_server_p95, ('virtual_java21', 4, 180.0) r_client_mean

## (c) Mechanism comparison (real)

| c | lam | pair | metric | difference (95% CI) | significant |
|---|---|---|---|---|---|
| 1 | 10 | eventloop_py312 − threads_py313 | r_server_mean | -5.06 ± 0.68 | yes |
| 1 | 10 | eventloop_py312 − threads_py313 | r_client_mean | -1.49 ± 1.12 | yes |
| 1 | 10 | eventloop_py312 − threads_py313 | throughput | 0.00 ± 0.18 | no |
| 1 | 10 | eventloop_py312 − virtual_java21 | r_server_mean | -3.09 ± 0.83 | yes |
| 1 | 10 | eventloop_py312 − virtual_java21 | r_client_mean | -2.52 ± 1.28 | yes |
| 1 | 10 | eventloop_py312 − virtual_java21 | throughput | 0.00 ± 0.18 | no |
| 1 | 10 | threads_py313 − virtual_java21 | r_server_mean | 1.97 ± 0.73 | yes |
| 1 | 10 | threads_py313 − virtual_java21 | r_client_mean | -1.03 ± 1.03 | no |
| 1 | 10 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.18 | no |
| 1 | 25 | eventloop_py312 − threads_py313 | r_server_mean | 33.08 ± 57.05 | no |
| 1 | 25 | eventloop_py312 − threads_py313 | r_client_mean | 83.71 ± 123.96 | no |
| 1 | 25 | eventloop_py312 − threads_py313 | throughput | 0.00 ± 0.79 | no |
| 1 | 25 | eventloop_py312 − virtual_java21 | r_server_mean | 27.43 ± 56.94 | no |
| 1 | 25 | eventloop_py312 − virtual_java21 | r_client_mean | 63.39 ± 123.80 | no |
| 1 | 25 | eventloop_py312 − virtual_java21 | throughput | 0.00 ± 0.79 | no |
| 1 | 25 | threads_py313 − virtual_java21 | r_server_mean | -5.64 ± 3.17 | yes |
| 1 | 25 | threads_py313 − virtual_java21 | r_client_mean | -20.31 ± 5.29 | yes |
| 1 | 25 | threads_py313 − virtual_java21 | throughput | -0.00 ± 0.79 | no |
| 1 | 40 | eventloop_py312 − threads_py313 | r_server_mean | 178.81 ± 25.66 | yes |
| 1 | 40 | eventloop_py312 − threads_py313 | r_client_mean | 381.63 ± 51.82 | yes |
| 1 | 40 | eventloop_py312 − threads_py313 | throughput | 0.00 ± 0.60 | no |
| 1 | 40 | eventloop_py312 − virtual_java21 | r_server_mean | 142.85 ± 25.66 | yes |
| 1 | 40 | eventloop_py312 − virtual_java21 | r_client_mean | 275.04 ± 50.44 | yes |
| 1 | 40 | eventloop_py312 − virtual_java21 | throughput | 0.00 ± 0.60 | no |
| 1 | 40 | threads_py313 − virtual_java21 | r_server_mean | -35.97 ± 13.18 | yes |
| 1 | 40 | threads_py313 − virtual_java21 | r_client_mean | -106.59 ± 23.20 | yes |
| 1 | 40 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.60 | no |
| 1 | 45 | eventloop_py312 − threads_py313 | r_server_mean | 513.94 ± 132.18 | yes |
| 1 | 45 | eventloop_py312 − threads_py313 | r_client_mean | 1078.28 ± 271.08 | yes |
| 1 | 45 | eventloop_py312 − threads_py313 | throughput | 0.00 ± 0.54 | no |
| 1 | 45 | eventloop_py312 − virtual_java21 | r_server_mean | 413.53 ± 133.90 | yes |
| 1 | 45 | eventloop_py312 − virtual_java21 | r_client_mean | 806.73 ± 268.86 | yes |
| 1 | 45 | eventloop_py312 − virtual_java21 | throughput | 0.00 ± 0.54 | no |
| 1 | 45 | threads_py313 − virtual_java21 | r_server_mean | -100.42 ± 32.70 | yes |
| 1 | 45 | threads_py313 − virtual_java21 | r_client_mean | -271.55 ± 47.10 | yes |
| 1 | 45 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.54 | no |
| 2 | 20 | threads_py313 − virtual_java21 | r_server_mean | 0.14 ± 1.01 | no |
| 2 | 20 | threads_py313 − virtual_java21 | r_client_mean | -0.77 ± 1.01 | no |
| 2 | 20 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.70 | no |
| 2 | 50 | threads_py313 − virtual_java21 | r_server_mean | -9.58 ± 6.22 | yes |
| 2 | 50 | threads_py313 − virtual_java21 | r_client_mean | -24.11 ± 12.41 | yes |
| 2 | 50 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.64 | no |
| 2 | 80 | threads_py313 − virtual_java21 | r_server_mean | -95.24 ± 94.27 | yes |
| 2 | 80 | threads_py313 − virtual_java21 | r_client_mean | -192.78 ± 171.67 | yes |
| 2 | 80 | threads_py313 − virtual_java21 | throughput | 0.00 ± 1.42 | no |
| 2 | 90 | threads_py313 − virtual_java21 | r_server_mean | -181.85 ± 224.41 | no |
| 2 | 90 | threads_py313 − virtual_java21 | r_client_mean | -399.41 ± 422.76 | no |
| 2 | 90 | threads_py313 − virtual_java21 | throughput | 0.00 ± 1.01 | no |
| 4 | 40 | threads_py313 − virtual_java21 | r_server_mean | 2.18 ± 0.95 | yes |
| 4 | 40 | threads_py313 − virtual_java21 | r_client_mean | 2.13 ± 0.88 | yes |
| 4 | 40 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.60 | no |
| 4 | 100 | threads_py313 − virtual_java21 | r_server_mean | -1.30 ± 2.56 | no |
| 4 | 100 | threads_py313 − virtual_java21 | r_client_mean | -5.94 ± 4.99 | yes |
| 4 | 100 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.92 | no |
| 4 | 160 | threads_py313 − virtual_java21 | r_server_mean | -148.69 ± 78.88 | yes |
| 4 | 160 | threads_py313 − virtual_java21 | r_client_mean | -283.74 ± 146.27 | yes |
| 4 | 160 | threads_py313 − virtual_java21 | throughput | -0.00 ± 0.79 | no |
| 4 | 180 | threads_py313 − virtual_java21 | r_server_mean | -317.11 ± 207.05 | yes |
| 4 | 180 | threads_py313 − virtual_java21 | r_client_mean | -630.15 ± 397.17 | yes |
| 4 | 180 | threads_py313 − virtual_java21 | throughput | 0.00 ± 0.48 | no |

## (d) Figures

### r_server_mean vs rho_offered

![r_server_mean vs rho_offered](r_vs_rho.png)

### r_client_mean vs rho_offered

![r_client_mean vs rho_offered](r_client_vs_rho.png)

### r_server_p95 vs rho_offered

![r_server_p95 vs rho_offered](r_p95_vs_rho.png)

### w_mean vs rho_offered

![w_mean vs rho_offered](w_vs_rho.png)

### s_mean vs rho_offered

![s_mean vs rho_offered](s_vs_rho.png)

### throughput vs rho_offered

![throughput vs rho_offered](throughput_vs_rho.png)

### utilization vs rho_offered

![utilization vs rho_offered](utilization_vs_rho.png)

### (b) as a figure: relative error sim vs real

![(b) as a figure: relative error sim vs real](validation_rel_err.png)

### (c) as a figure: difference between mechanisms (real)

![(c) as a figure: difference between mechanisms (real)](mechanism_diff.png)
