# Leistungs-Thesentests, stock, desk, 2026-12-22 17:40:39
Fall 34 rc=0
Fall 35 rc=0
Fall 33 rc=0
Fall 31 rc=0
Fall 32 rc=0
Fall 30 rc=0

# Fall 34

## idle
| Wert | Stock | nvdriver |
|---|---|---|
| probes | 20 | 20 |
| effective_mhz_median | 2609.4 | 2609.7 |
| effective_mhz_min | 2608.7 | 2609.4 |
| effective_mhz_max | 2609.7 | 2610.1 |
| reported_mhz_median | 2610.0 | 2610.0 |
| effective_over_reported | 1.0 | 1.0 |
| tflops | None | None |
| tflops_per_effective_ghz | None | None |
| sms_seen | 1 | 1 |
| reasons | {'0x0000000000000000': 8} | {'0x0000000000000000': 8} |

## fp16_gemm
| Wert | Stock | nvdriver |
|---|---|---|
| probes | 183 | 171 |
| effective_mhz_median | 2563.5 | 2638.6 |
| effective_mhz_min | 2510.1 | 2578.0 |
| effective_mhz_max | 2667.5 | 2714.9 |
| reported_mhz_median | 2565.0 | 2640.0 |
| effective_over_reported | 0.999 | 0.999 |
| tflops | 160.44 | 149.56 |
| tflops_per_effective_ghz | 62.59 | 56.68 |
| sms_seen | 6 | 63 |
| reasons | {'0x0000000000000000': 3, '0x0000000000000004': 91} | {'0x0000000000000000': 1, '0x0000000000000004': 90, '0x0000000000000400': 5, '0x0000000000000404': 1} |

## fp32_gemm
| Wert | Stock | nvdriver |
|---|---|---|
| probes | 60 | 57 |
| effective_mhz_median | 2353.2 | 2338.5 |
| effective_mhz_min | 2294.3 | 1914.8 |
| effective_mhz_max | 2562.5 | 2594.2 |
| reported_mhz_median | 2355.0 | 2340.0 |
| effective_over_reported | 0.999 | 0.999 |
| tflops | 52.43 | 50.06 |
| tflops_per_effective_ghz | 22.28 | 21.41 |
| sms_seen | 1 | 1 |
| reasons | {'0x0000000000000004': 9, '0x0000000000000020': 88} | {'0x0000000000000004': 9, '0x0000000000000020': 88} |

# Fall 35
## Tensor-Core-Durchsatz je Präzision (TFLOPS bzw. TOPS)
| Präzision@n | Stock | nvdriver | nvdriver/Stock |
|---|---|---|---|
| bf16@4096 | 146.67 | 140.37 | 0.957 |
| fp16_fp32_reduction@4096 | 134.78 | 136.02 | 1.009 |
| fp16_reduced_reduction@4096 | 253.3 | 144.32 | 0.570 |
| fp32@4096 | 55.89 | 54.22 | 0.970 |
| fp8_e4m3@4096 | 458.88 | 283.53 | 0.618 |
| int8@4096 | 519.88 | 492.12 | 0.947 |
| tf32@4096 | 150.97 | 78.04 | 0.517 |
| bf16@8192 | 183.66 | 153.67 | 0.837 |
| fp16_fp32_reduction@8192 | 174.1 | 149.55 | 0.859 |
| fp16_reduced_reduction@8192 | 173.68 | 151.94 | 0.875 |
| fp32@8192 | 57.08 | 56.46 | 0.989 |
| fp8_e4m3@8192 | 513.54 | 294.32 | 0.573 |
| int8@8192 | 540.81 | 571.36 | 1.056 |
| tf32@8192 | 145.36 | 77.65 | 0.534 |

# Fall 33
## FP16 GEMM n x n (TFLOPS)
| n | Stock | nvdriver | nvdriver/Stock |
|---|---|---|---|
| 1024 | 119.91 | 94.01 | 0.784 |
| 2048 | 174.66 | 141.43 | 0.810 |
| 4096 | 245.77 | 155.4 | 0.632 |
| 6144 | 229.62 | 155.01 | 0.675 |
| 8192 | 167.25 | 152.13 | 0.910 |
| 12288 | 180.03 | 156.86 | 0.871 |
| 16384 | 186.87 | 153.43 | 0.821 |

## Zufällige 4-Byte-Zugriffe (ns je Zugriff, niedriger ist besser)
| Bereich MiB | Stock | nvdriver | nvdriver/Stock |
|---|---|---|---|
| 8 | 0.0155 | 0.0187 | 1.206 |
| 32 | 0.0168 | 0.0141 | 0.839 |
| 64 | 0.0519 | 0.0589 | 1.135 |
| 128 | 0.1282 | 0.1355 | 1.057 |
| 256 | 0.1402 | 0.1484 | 1.058 |
| 512 | 0.1446 | 0.1537 | 1.063 |
| 1024 | 0.1522 | 0.1632 | 1.072 |
| 2048 | 0.1618 | 0.169 | 1.044 |
| 4096 | 0.1566 | 0.1625 | 1.038 |
| 8192 | 0.1504 | 0.1688 | 1.122 |

# Fall 31

## fp16_gemm: 6.2264 ms (Stock) / 7.5196 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 6078.89 | 7160.858 | 1.178 | gleich |

## fp32_gemm: 19.3891 ms (Stock) / 19.9812 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_simt_sgemm_256x128_8x4_nn_align1>(...` | 10/10 | 19332.934 | 19712.934 | 1.020 | gleich |

## transformer: 5.4332 ms (Stock) / 6.4486 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_relu_f2f_stages_32x1_tn` | 30/30 | 267.58 | 339.45 | 1.269 | gleich |
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nt` | 20/20 | 315.683 | 440.67 | 1.396 | gleich |
| `void cutlass::Kernel2<cutlass_80_tensorop_f16_s16816gemm_relu_f16_6...` | 10/10 | 437.556 | 471.222 | 1.077 | gleich |
| `ampere_fp16_s1688gemm_fp16_64x128_sliced1x2_ldg8_f2f_nt` | 20/20 | 162.148 | 267.944 | 1.652 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 325.922 | 441.916 | 1.356 | gleich |
| `ampere_fp16_s1688gemm_fp16_256x64_ldg8_f2f_nn` | 20/20 | 148.492 | 197.779 | 1.332 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 70/70 | 43.634 | 53.732 | 1.231 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::CUDAF...` | 40/40 | 82.718 | 83.554 | 1.010 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_tn` | 10/10 | 256.014 | 363.317 | 1.419 | gleich |
| `void pytorch_flash::flash_bwd_dq_dk_dv_loop_seqk_parallel_kernel<Fl...` | 10/10 | 256.935 | 355.013 | 1.382 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 30/30 | 71.917 | 70.23 | 0.977 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::Binar...` | 10/10 | 192.448 | 191.683 | 0.996 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::(anon...` | 10/10 | 132.768 | 234.314 | 1.765 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::FillF...` | 40/40 | 30.306 | 30.156 | 0.995 | gleich |
| `void pytorch_flash::flash_fwd_kernel<Flash_fwd_kernel_traits<64, 12...` | 10/10 | 119.457 | 117.845 | 0.987 | gleich |
| `void at::native::reduce_kernel<128, 4, at::native::ReduceOp<c10::Ha...` | 40/40 | 27.776 | 29.514 | 1.063 | gleich |
| `void at::native::(anonymous namespace)::GammaBetaBackwardCUDAKernel...` | 20/20 | 27.401 | 31.12 | 1.136 | gleich |
| `void pytorch_flash::flash_bwd_convert_dq_kernel<Flash_bwd_kernel_tr...` | 10/10 | 34.622 | 65.55 | 1.893 | gleich |
| `void at::native::(anonymous namespace)::layer_norm_grad_input_kerne...` | 20/20 | 18.616 | 18.336 | 0.985 | gleich |
| `void pytorch_flash::flash_bwd_dot_do_o_kernel<true, Flash_bwd_kerne...` | 10/10 | 34.861 | 37.072 | 1.063 | gleich |
| `void at::native::(anonymous namespace)::vectorized_layer_norm_kerne...` | 20/20 | 16.397 | 16.341 | 0.997 | gleich |
| `void at::native::reduce_kernel<512, 1, at::native::ReduceOp<c10::Ha...` | 10/10 | 7.35 | 7.239 | 0.985 | gleich |

# Fall 32

## fp16_gemm
| Wert | Stock | nvdriver |
|---|---|---|
| tflops_median | 164.72 | 151.14 |
| tflops_min | 159.89 | 145.3 |
| tflops_first_last_s | [168.36, 164.19] | [152.69, 151.14] |
| sm_mhz_median | 2550.0 | 2655.0 |
| sm_mhz_min | 2535.0 | 2610.0 |
| power_w_median | 499.0 | 497.7 |
| temp_c_max | 74.0 | 74.0 |
| tflops_per_ghz | 64.6 | 56.93 |
| pstates | {'P2': 147} | {'P2': 146} |
| reasons | {'0x0000000000000004': 147} | {'0x0000000000000000': 2, '0x0000000000000004': 144} |

## fp32_gemm
| Wert | Stock | nvdriver |
|---|---|---|
| tflops_median | 52.49 | 51.22 |
| tflops_min | 49.15 | 46.48 |
| tflops_first_last_s | [54.22, 52.15] | [53.19, 50.23] |
| sm_mhz_median | 2355.0 | 2370.0 |
| sm_mhz_min | 2250.0 | 2250.0 |
| power_w_median | 455.2 | 458.7 |
| temp_c_max | 79.0 | 80.0 |
| tflops_per_ghz | 22.29 | 21.61 |
| pstates | {'P2': 148} | {'P2': 146} |
| reasons | {'0x0000000000000004': 17, '0x0000000000000020': 131} | {'0x0000000000000004': 14, '0x0000000000000020': 127, '0x0000000000000068': 5} |

# Fall 30
Report: nvrs-diag30-stock-desk/report.html
