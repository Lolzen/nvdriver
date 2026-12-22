
## fp16_gemm: 6.6636 ms (Stock) / 7.5196 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 6349.701 | 7160.858 | 1.128 | gleich |

## fp32_gemm: 20.4399 ms (Stock) / 19.9812 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_simt_sgemm_256x128_8x4_nn_align1>(...` | 10/10 | 21584.565 | 19712.934 | 0.913 | gleich |

## transformer: 5.6503 ms (Stock) / 6.4486 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_relu_f2f_stages_32x1_tn` | 30/30 | 264.288 | 339.45 | 1.284 | gleich |
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nt` | 20/20 | 366.307 | 440.67 | 1.203 | gleich |
| `ampere_fp16_s1688gemm_fp16_64x128_sliced1x2_ldg8_f2f_nt` | 20/20 | 197.428 | 267.944 | 1.357 | gleich |
| `void cutlass::Kernel2<cutlass_80_tensorop_f16_s16816gemm_relu_f16_6...` | 10/10 | 441.778 | 471.222 | 1.067 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 326.49 | 441.916 | 1.354 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::CUDAF...` | 40/40 | 98.496 | 83.554 | 0.848 | gleich |
| `ampere_fp16_s1688gemm_fp16_256x64_ldg8_f2f_nn` | 20/20 | 141.807 | 197.779 | 1.395 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 70/70 | 42.574 | 53.732 | 1.262 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_tn` | 10/10 | 289.495 | 363.317 | 1.255 | gleich |
| `void pytorch_flash::flash_bwd_dq_dk_dv_loop_seqk_parallel_kernel<Fl...` | 10/10 | 250.893 | 355.013 | 1.415 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 30/30 | 72.983 | 70.23 | 0.962 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::Binar...` | 10/10 | 192.687 | 191.683 | 0.995 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::(anon...` | 10/10 | 135.279 | 234.314 | 1.732 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::FillF...` | 40/40 | 42.524 | 30.156 | 0.709 | gleich |
| `void at::native::reduce_kernel<128, 4, at::native::ReduceOp<c10::Ha...` | 40/40 | 28.381 | 29.514 | 1.040 | gleich |
| `void pytorch_flash::flash_fwd_kernel<Flash_fwd_kernel_traits<64, 12...` | 10/10 | 80.254 | 117.845 | 1.468 | gleich |
| `void at::native::(anonymous namespace)::GammaBetaBackwardCUDAKernel...` | 20/20 | 27.498 | 31.12 | 1.132 | gleich |
| `void pytorch_flash::flash_bwd_convert_dq_kernel<Flash_bwd_kernel_tr...` | 10/10 | 34.858 | 65.55 | 1.880 | gleich |
| `void pytorch_flash::flash_bwd_dot_do_o_kernel<true, Flash_bwd_kerne...` | 10/10 | 34.973 | 37.072 | 1.060 | gleich |
| `void at::native::(anonymous namespace)::layer_norm_grad_input_kerne...` | 20/20 | 17.568 | 18.336 | 1.044 | gleich |
| `void at::native::(anonymous namespace)::vectorized_layer_norm_kerne...` | 20/20 | 16.351 | 16.341 | 0.999 | gleich |
| `void at::native::reduce_kernel<512, 1, at::native::ReduceOp<c10::Ha...` | 10/10 | 7.235 | 7.239 | 1.001 | gleich |

## fp16_gemm_4096: 0.7277 ms (Stock) / 0 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nn` | nur Stock: 10 | 637.217 |  | - | {'grid': [32, 32, 3], 'block': [128, 1, 1], 'registers per thread': 234, 'shared memory': 32768, 'est. achieved occupancy %': 17} |

## tf32_gemm_4096: 1.0156 ms (Stock) / 0 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_tensorop_s1688gemm_256x128_16x3_nn...` | nur Stock: 10 | 920.034 |  | - | {'grid': [256, 2, 1], 'block': [256, 1, 1], 'registers per thread': 220, 'shared memory': 73728, 'est. achieved occupancy %': 0} |

## fp8_gemm_4096: 0.3174 ms (Stock) / 0 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `sm89_xmma_gemm_e4m3f16_e4m3f32_f32_tn_n_tilesize128x128x64_stage3_w...` | nur Stock: 10 | 255.761 |  | - | {'grid': [32, 32, 1], 'block': [256, 1, 1], 'registers per thread': 210, 'shared memory': 49152, 'est. achieved occupancy %': 17} |
