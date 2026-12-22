
## fp16_gemm: 6.6636 ms (Stock) / 7.4816 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 6349.701 | 7240.363 | 1.140 | gleich |

## fp32_gemm: 20.4399 ms (Stock) / 20.1902 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_simt_sgemm_256x128_8x4_nn_align1>(...` | 10/10 | 21584.565 | 20693.107 | 0.959 | gleich |

## transformer: 5.6503 ms (Stock) / 6.5364 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_relu_f2f_stages_32x1_tn` | 30/30 | 264.288 | 334.142 | 1.264 | gleich |
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nt` | 20/20 | 366.307 | 451.414 | 1.232 | gleich |
| `void cutlass::Kernel2<cutlass_80_tensorop_f16_s16816gemm_relu_f16_6...` | 10/10 | 441.778 | 493.891 | 1.118 | gleich |
| `ampere_fp16_s1688gemm_fp16_64x128_sliced1x2_ldg8_f2f_nt` | 20/20 | 197.428 | 232.897 | 1.180 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 326.49 | 476.048 | 1.458 | gleich |
| `ampere_fp16_s1688gemm_fp16_256x64_ldg8_f2f_nn` | 20/20 | 141.807 | 223.273 | 1.574 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::CUDAF...` | 40/40 | 98.496 | 82.85 | 0.841 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 70/70 | 42.574 | 49.728 | 1.168 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_tn` | 10/10 | 289.495 | 336.468 | 1.162 | gleich |
| `void pytorch_flash::flash_bwd_dq_dk_dv_loop_seqk_parallel_kernel<Fl...` | 10/10 | 250.893 | 345.909 | 1.379 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 30/30 | 72.983 | 82.893 | 1.136 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::Binar...` | 10/10 | 192.687 | 190.447 | 0.988 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::FillF...` | 40/40 | 42.524 | 39.173 | 0.921 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::(anon...` | 10/10 | 135.279 | 162.751 | 1.203 | gleich |
| `void at::native::reduce_kernel<128, 4, at::native::ReduceOp<c10::Ha...` | 40/40 | 28.381 | 28.069 | 0.989 | gleich |
| `void pytorch_flash::flash_fwd_kernel<Flash_fwd_kernel_traits<64, 12...` | 10/10 | 80.254 | 118.453 | 1.476 | gleich |
| `void at::native::(anonymous namespace)::GammaBetaBackwardCUDAKernel...` | 20/20 | 27.498 | 27.453 | 0.998 | gleich |
| `void at::native::(anonymous namespace)::layer_norm_grad_input_kerne...` | 20/20 | 17.568 | 18.378 | 1.046 | gleich |
| `void pytorch_flash::flash_bwd_dot_do_o_kernel<true, Flash_bwd_kerne...` | 10/10 | 34.973 | 36.884 | 1.055 | gleich |
| `void pytorch_flash::flash_bwd_convert_dq_kernel<Flash_bwd_kernel_tr...` | 10/10 | 34.858 | 34.65 | 0.994 | gleich |
| `void at::native::(anonymous namespace)::vectorized_layer_norm_kerne...` | 20/20 | 16.351 | 16.346 | 1.000 | gleich |
| `void at::native::reduce_kernel<512, 1, at::native::ReduceOp<c10::Ha...` | 10/10 | 7.235 | 8.851 | 1.223 | gleich |

## fp16_gemm_4096: 0.7277 ms (Stock) / 1.0419 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nn` | 10/10 | 637.217 | 883.344 | 1.386 | gleich |

## tf32_gemm_4096: 1.0156 ms (Stock) / 1.746 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_tensorop_s1688gemm_256x128_16x3_nn...` | 10/10 | 920.034 | 1676.759 | 1.822 | gleich |

## fp8_gemm_4096: 0.3174 ms (Stock) / 0.4463 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `sm89_xmma_gemm_e4m3f16_e4m3f32_f32_tn_n_tilesize128x128x64_stage3_w...` | 10/10 | 255.761 | 438.921 | 1.716 | gleich |
