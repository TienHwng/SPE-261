## c = 1: mechanism × rho

y = log10 r_server_mean (ms) of one rep; r = 5, N = 60; mu = 2.2937 ± 0.0104 (10^mu = 196.7 ms); s_e = 0.0412, df_e = 48

### Allocation of variation

| term | SS | share of SST |
|---|---|---|
| mechanism | 0.5724 | 19.7% |
| rho | 1.7601 | 60.5% |
| mechanism × rho | 0.4976 | 17.1% |
| error | 0.0816 | 2.8% |
| total (SST) | 2.9116 | 100.0% |

### ANOVA

| term | SS | df | MS | F | F[0.95; df, df_e] | significant |
|---|---|---|---|---|---|---|
| mechanism | 0.5724 | 2 | 0.28618 | 168.32 | 3.19 | yes |
| rho | 1.7601 | 3 | 0.58668 | 345.07 | 2.80 | yes |
| mechanism × rho | 0.4976 | 6 | 0.08293 | 48.78 | 2.29 | yes |
| error | 0.0816 | 48 | 0.00170 |  |  |  |
| total | 2.9116 | 59 |  |  |  |  |

### Effects (CI with t[0.975; df_e]; 10^effect = multiplicative factor on r)

| term | levels | effect | 95% CI | 10^effect | significant |
|---|---|---|---|---|---|
| mechanism | eventloop_py312 | +0.1324 | [+0.1176, +0.1471] | 1.356 | yes |
| mechanism | threads_py313 | -0.1003 | [-0.1151, -0.0856] | 0.794 | yes |
| mechanism | virtual_java21 | -0.0321 | [-0.0468, -0.0173] | 0.929 | yes |
| rho | 0.2 | -0.1876 | [-0.2057, -0.1695] | 0.649 | yes |
| rho | 0.5 | -0.1238 | [-0.1419, -0.1057] | 0.752 | yes |
| rho | 0.8 | +0.0600 | [+0.0419, +0.0781] | 1.148 | yes |
| rho | 0.9 | +0.2514 | [+0.2334, +0.2695] | 1.784 | yes |
| mechanism × rho | eventloop_py312, 0.2 | -0.1417 | [-0.1672, -0.1161] | 0.722 | yes |
| mechanism × rho | eventloop_py312, 0.5 | -0.0826 | [-0.1081, -0.0570] | 0.827 | yes |
| mechanism × rho | eventloop_py312, 0.8 | +0.0508 | [+0.0252, +0.0763] | 1.124 | yes |
| mechanism × rho | eventloop_py312, 0.9 | +0.1735 | [+0.1479, +0.1991] | 1.491 | yes |
| mechanism × rho | threads_py313, 0.2 | +0.1083 | [+0.0827, +0.1338] | 1.283 | yes |
| mechanism × rho | threads_py313, 0.5 | +0.0667 | [+0.0411, +0.0922] | 1.166 | yes |
| mechanism × rho | threads_py313, 0.8 | -0.0338 | [-0.0594, -0.0083] | 0.925 | yes |
| mechanism × rho | threads_py313, 0.9 | -0.1412 | [-0.1667, -0.1156] | 0.723 | yes |
| mechanism × rho | virtual_java21, 0.2 | +0.0334 | [+0.0078, +0.0589] | 1.080 | yes |
| mechanism × rho | virtual_java21, 0.5 | +0.0159 | [-0.0096, +0.0415] | 1.037 | no |
| mechanism × rho | virtual_java21, 0.8 | -0.0170 | [-0.0425, +0.0086] | 0.962 | no |
| mechanism × rho | virtual_java21, 0.9 | -0.0323 | [-0.0579, -0.0068] | 0.928 | yes |

## threads_py313 and virtual_java21: mechanism × c × rho

y = log10 r_server_mean (ms) of one rep; r = 5, N = 120; mu = 2.2235 ± 0.0132 (10^mu = 167.3 ms); s_e = 0.0740, df_e = 96

### Allocation of variation

| term | SS | share of SST |
|---|---|---|
| mechanism | 0.4940 | 14.8% |
| c | 0.0011 | 0.0% |
| rho | 1.6439 | 49.3% |
| mechanism × c | 0.0784 | 2.4% |
| mechanism × rho | 0.4843 | 14.5% |
| c × rho | 0.0116 | 0.3% |
| mechanism × c × rho | 0.0953 | 2.9% |
| error | 0.5256 | 15.8% |
| total (SST) | 3.3342 | 100.0% |

### ANOVA

| term | SS | df | MS | F | F[0.95; df, df_e] | significant |
|---|---|---|---|---|---|---|
| mechanism | 0.4940 | 1 | 0.49397 | 90.22 | 3.94 | yes |
| c | 0.0011 | 2 | 0.00055 | 0.10 | 3.09 | no |
| rho | 1.6439 | 3 | 0.54798 | 100.09 | 2.70 | yes |
| mechanism × c | 0.0784 | 2 | 0.03918 | 7.16 | 3.09 | yes |
| mechanism × rho | 0.4843 | 3 | 0.16143 | 29.48 | 2.70 | yes |
| c × rho | 0.0116 | 6 | 0.00194 | 0.35 | 2.19 | no |
| mechanism × c × rho | 0.0953 | 6 | 0.01589 | 2.90 | 2.19 | yes |
| error | 0.5256 | 96 | 0.00548 |  |  |  |
| total | 3.3342 | 119 |  |  |  |  |

### Effects (CI with t[0.975; df_e]; 10^effect = multiplicative factor on r)

| term | levels | effect | 95% CI | 10^effect | significant |
|---|---|---|---|---|---|
| mechanism | threads_py313 | -0.0642 | [-0.0774, -0.0509] | 0.863 | yes |
| mechanism | virtual_java21 | +0.0642 | [+0.0509, +0.0774] | 1.159 | yes |
| c | 1 | +0.0040 | [-0.0147, +0.0227] | 1.009 | no |
| c | 2 | -0.0033 | [-0.0220, +0.0154] | 0.992 | no |
| c | 4 | -0.0007 | [-0.0194, +0.0180] | 0.998 | no |
| rho | 0.2 | -0.1183 | [-0.1412, -0.0954] | 0.762 | yes |
| rho | 0.5 | -0.0968 | [-0.1197, -0.0739] | 0.800 | yes |
| rho | 0.8 | +0.0431 | [+0.0202, +0.0660] | 1.104 | yes |
| rho | 0.9 | +0.1720 | [+0.1491, +0.1949] | 1.486 | yes |
| mechanism × c | threads_py313, 1 | +0.0300 | [+0.0113, +0.0487] | 1.072 | yes |
| mechanism × c | threads_py313, 2 | +0.0024 | [-0.0163, +0.0211] | 1.006 | no |
| mechanism × c | threads_py313, 4 | -0.0324 | [-0.0512, -0.0137] | 0.928 | yes |
| mechanism × c | virtual_java21, 1 | -0.0300 | [-0.0487, -0.0113] | 0.933 | yes |
| mechanism × c | virtual_java21, 2 | -0.0024 | [-0.0211, +0.0163] | 0.994 | no |
| mechanism × c | virtual_java21, 4 | +0.0324 | [+0.0137, +0.0512] | 1.078 | yes |
| mechanism × rho | threads_py313, 0.2 | +0.0666 | [+0.0437, +0.0895] | 1.166 | yes |
| mechanism × rho | threads_py313, 0.5 | +0.0554 | [+0.0325, +0.0783] | 1.136 | yes |
| mechanism × rho | threads_py313, 0.8 | -0.0365 | [-0.0595, -0.0136] | 0.919 | yes |
| mechanism × rho | threads_py313, 0.9 | -0.0855 | [-0.1084, -0.0625] | 0.821 | yes |
| mechanism × rho | virtual_java21, 0.2 | -0.0666 | [-0.0895, -0.0437] | 0.858 | yes |
| mechanism × rho | virtual_java21, 0.5 | -0.0554 | [-0.0783, -0.0325] | 0.880 | yes |
| mechanism × rho | virtual_java21, 0.8 | +0.0365 | [+0.0136, +0.0595] | 1.088 | yes |
| mechanism × rho | virtual_java21, 0.9 | +0.0855 | [+0.0625, +0.1084] | 1.217 | yes |
| c × rho | 1, 0.2 | +0.0015 | [-0.0309, +0.0340] | 1.004 | no |
| c × rho | 1, 0.5 | +0.0143 | [-0.0181, +0.0467] | 1.033 | no |
| c × rho | 1, 0.8 | -0.0085 | [-0.0409, +0.0239] | 0.981 | no |
| c × rho | 1, 0.9 | -0.0073 | [-0.0397, +0.0251] | 0.983 | no |
| c × rho | 2, 0.2 | +0.0027 | [-0.0297, +0.0352] | 1.006 | no |
| c × rho | 2, 0.5 | +0.0059 | [-0.0266, +0.0383] | 1.014 | no |
| c × rho | 2, 0.8 | -0.0067 | [-0.0391, +0.0258] | 0.985 | no |
| c × rho | 2, 0.9 | -0.0019 | [-0.0344, +0.0305] | 0.996 | no |
| c × rho | 4, 0.2 | -0.0043 | [-0.0367, +0.0282] | 0.990 | no |
| c × rho | 4, 0.5 | -0.0201 | [-0.0526, +0.0123] | 0.955 | no |
| c × rho | 4, 0.8 | +0.0152 | [-0.0173, +0.0476] | 1.036 | no |
| c × rho | 4, 0.9 | +0.0092 | [-0.0232, +0.0417] | 1.021 | no |
| mechanism × c × rho | threads_py313, 1, 0.2 | -0.0291 | [-0.0616, +0.0033] | 0.935 | no |
| mechanism × c × rho | threads_py313, 1, 0.5 | -0.0300 | [-0.0624, +0.0024] | 0.933 | no |
| mechanism × c × rho | threads_py313, 1, 0.8 | +0.0281 | [-0.0043, +0.0605] | 1.067 | no |
| mechanism × c × rho | threads_py313, 1, 0.9 | +0.0311 | [-0.0014, +0.0635] | 1.074 | no |
| mechanism × c × rho | threads_py313, 2, 0.2 | -0.0046 | [-0.0370, +0.0278] | 0.989 | no |
| mechanism × c × rho | threads_py313, 2, 0.5 | -0.0090 | [-0.0414, +0.0235] | 0.980 | no |
| mechanism × c × rho | threads_py313, 2, 0.8 | -0.0040 | [-0.0364, +0.0285] | 0.991 | no |
| mechanism × c × rho | threads_py313, 2, 0.9 | +0.0175 | [-0.0149, +0.0500] | 1.041 | no |
| mechanism × c × rho | threads_py313, 4, 0.2 | +0.0337 | [+0.0013, +0.0662] | 1.081 | yes |
| mechanism × c × rho | threads_py313, 4, 0.5 | +0.0390 | [+0.0066, +0.0714] | 1.094 | yes |
| mechanism × c × rho | threads_py313, 4, 0.8 | -0.0241 | [-0.0566, +0.0083] | 0.946 | no |
| mechanism × c × rho | threads_py313, 4, 0.9 | -0.0486 | [-0.0810, -0.0162] | 0.894 | yes |
| mechanism × c × rho | virtual_java21, 1, 0.2 | +0.0291 | [-0.0033, +0.0616] | 1.069 | no |
| mechanism × c × rho | virtual_java21, 1, 0.5 | +0.0300 | [-0.0024, +0.0624] | 1.072 | no |
| mechanism × c × rho | virtual_java21, 1, 0.8 | -0.0281 | [-0.0605, +0.0043] | 0.937 | no |
| mechanism × c × rho | virtual_java21, 1, 0.9 | -0.0311 | [-0.0635, +0.0014] | 0.931 | no |
| mechanism × c × rho | virtual_java21, 2, 0.2 | +0.0046 | [-0.0278, +0.0370] | 1.011 | no |
| mechanism × c × rho | virtual_java21, 2, 0.5 | +0.0090 | [-0.0235, +0.0414] | 1.021 | no |
| mechanism × c × rho | virtual_java21, 2, 0.8 | +0.0040 | [-0.0285, +0.0364] | 1.009 | no |
| mechanism × c × rho | virtual_java21, 2, 0.9 | -0.0175 | [-0.0500, +0.0149] | 0.960 | no |
| mechanism × c × rho | virtual_java21, 4, 0.2 | -0.0337 | [-0.0662, -0.0013] | 0.925 | yes |
| mechanism × c × rho | virtual_java21, 4, 0.5 | -0.0390 | [-0.0714, -0.0066] | 0.914 | yes |
| mechanism × c × rho | virtual_java21, 4, 0.8 | +0.0241 | [-0.0083, +0.0566] | 1.057 | no |
| mechanism × c × rho | virtual_java21, 4, 0.9 | +0.0486 | [+0.0162, +0.0810] | 1.118 | yes |

## Figures

![factors_c1.png](factors_c1.png)

![factors_c124.png](factors_c124.png)

![residuals.png](residuals.png)
