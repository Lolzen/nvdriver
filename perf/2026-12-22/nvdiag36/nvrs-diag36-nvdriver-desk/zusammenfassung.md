# Leistungs-Thesentests, nvdriver, desk, 2026-12-22 17:36:19
Fall 34 rc=1
Fall 35 rc=1
Fall 33 rc=0
Fall 31 rc=0
Fall 32 rc=0
Fall 30 rc=0

# Fall 34
(kein Vergleich: das Gegenstück des anderen Treibers fehlt noch)

# Fall 35
(kein Vergleich: das Gegenstück des anderen Treibers fehlt noch)

# Fall 33
## FP16 GEMM n x n (TFLOPS)
| n | Stock | nvdriver | nvdriver/Stock |
|---|---|---|---|
| 1024 | 119.44 | 94.01 | 0.787 |
| 2048 | 184.21 | 141.43 | 0.768 |
| 4096 | 235.13 | 155.4 | 0.661 |
| 6144 | 228.44 | 155.01 | 0.679 |
| 8192 | 164.42 | 152.13 | 0.925 |
| 12288 | 175.85 | 156.86 | 0.892 |
| 16384 | 181.1 | 153.43 | 0.847 |

## Zufällige 4-Byte-Zugriffe (ns je Zugriff, niedriger ist besser)
| Bereich MiB | Stock | nvdriver | nvdriver/Stock |
|---|---|---|---|
| 8 | 0.0134 | 0.0187 | 1.396 |
| 32 | 0.0168 | 0.0141 | 0.839 |
| 64 | 0.0494 | 0.0589 | 1.192 |
| 128 | 0.1346 | 0.1355 | 1.007 |
| 256 | 0.1467 | 0.1484 | 1.012 |
| 512 | 0.1575 | 0.1537 | 0.976 |
| 1024 | 0.158 | 0.1632 | 1.033 |
| 2048 | 0.1607 | 0.169 | 1.052 |
| 4096 | 0.1569 | 0.1625 | 1.036 |
| 8192 | 0.1665 | 0.1688 | 1.014 |

# Fall 31

## fp16_gemm: 6.4721 ms (Stock) / 7.5196 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 6088.736 | 7160.858 | 1.176 | gleich |

## fp32_gemm: 19.4599 ms (Stock) / 19.9812 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_simt_sgemm_256x128_8x4_nn_align1>(...` | 10/10 | 19820.576 | 19712.934 | 0.995 | gleich |

## transformer: 5.4953 ms (Stock) / 6.4486 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_relu_f2f_stages_32x1_tn` | 30/30 | 257.306 | 339.45 | 1.319 | gleich |
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nt` | 20/20 | 317.156 | 440.67 | 1.389 | gleich |
| `void cutlass::Kernel2<cutlass_80_tensorop_f16_s16816gemm_relu_f16_6...` | 10/10 | 460.164 | 471.222 | 1.024 | gleich |
| `ampere_fp16_s1688gemm_fp16_64x128_sliced1x2_ldg8_f2f_nt` | 20/20 | 177.099 | 267.944 | 1.513 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 344.096 | 441.916 | 1.284 | gleich |
| `ampere_fp16_s1688gemm_fp16_256x64_ldg8_f2f_nn` | 20/20 | 156.61 | 197.779 | 1.263 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 70/70 | 41.817 | 53.732 | 1.285 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::CUDAF...` | 40/40 | 83.657 | 83.554 | 0.999 | gleich |
| `void pytorch_flash::flash_bwd_dq_dk_dv_loop_seqk_parallel_kernel<Fl...` | 10/10 | 311.578 | 355.013 | 1.139 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_tn` | 10/10 | 252.451 | 363.317 | 1.439 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 30/30 | 69.71 | 70.23 | 1.007 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::Binar...` | 10/10 | 193.095 | 191.683 | 0.993 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::(anon...` | 10/10 | 135.171 | 234.314 | 1.733 | gleich |
| `void pytorch_flash::flash_fwd_kernel<Flash_fwd_kernel_traits<64, 12...` | 10/10 | 134.128 | 117.845 | 0.879 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::FillF...` | 40/40 | 29.228 | 30.156 | 1.032 | gleich |
| `void at::native::reduce_kernel<128, 4, at::native::ReduceOp<c10::Ha...` | 40/40 | 26.911 | 29.514 | 1.097 | gleich |
| `void at::native::(anonymous namespace)::GammaBetaBackwardCUDAKernel...` | 20/20 | 27.454 | 31.12 | 1.134 | gleich |
| `void pytorch_flash::flash_bwd_convert_dq_kernel<Flash_bwd_kernel_tr...` | 10/10 | 34.445 | 65.55 | 1.903 | gleich |
| `void at::native::(anonymous namespace)::layer_norm_grad_input_kerne...` | 20/20 | 18.568 | 18.336 | 0.988 | gleich |
| `void pytorch_flash::flash_bwd_dot_do_o_kernel<true, Flash_bwd_kerne...` | 10/10 | 34.759 | 37.072 | 1.067 | gleich |
| `void at::native::(anonymous namespace)::vectorized_layer_norm_kerne...` | 20/20 | 17.939 | 16.341 | 0.911 | gleich |
| `void at::native::reduce_kernel<512, 1, at::native::ReduceOp<c10::Ha...` | 10/10 | 7.344 | 7.239 | 0.986 | gleich |

# Fall 32

## fp16_gemm
| Wert | Stock | nvdriver |
|---|---|---|
| tflops_median | 167.6 | 151.14 |
| tflops_min | 163.51 | 145.3 |
| tflops_first_last_s | [171.09, 167.1] | [152.69, 151.14] |
| sm_mhz_median | 2565.0 | 2655.0 |
| sm_mhz_min | 2535.0 | 2610.0 |
| power_w_median | 498.9 | 497.7 |
| temp_c_max | 75.0 | 74.0 |
| tflops_per_ghz | 65.34 | 56.93 |
| pstates | {'P2': 147} | {'P2': 146} |
| reasons | {'0x0000000000000004': 147} | {'0x0000000000000000': 2, '0x0000000000000004': 144} |

## fp32_gemm
| Wert | Stock | nvdriver |
|---|---|---|
| tflops_median | 51.53 | 51.22 |
| tflops_min | 46.94 | 46.48 |
| tflops_first_last_s | [52.85, 49.59] | [53.19, 50.23] |
| sm_mhz_median | 2355.0 | 2370.0 |
| sm_mhz_min | 2235.0 | 2250.0 |
| power_w_median | 449.1 | 458.7 |
| temp_c_max | 80.0 | 80.0 |
| tflops_per_ghz | 21.88 | 21.61 |
| pstates | {'P2': 147} | {'P2': 146} |
| reasons | {'0x0000000000000004': 32, '0x0000000000000020': 115} | {'0x0000000000000004': 14, '0x0000000000000020': 127, '0x0000000000000068': 5} |

# Fall 30
Report: nvrs-diag30-nvdriver-desk/report.html
