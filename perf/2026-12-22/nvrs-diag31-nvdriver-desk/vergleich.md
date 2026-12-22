
## fp16_gemm: 6.6036 ms (Stock) / 7.1206 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 6209.402 | 6850.197 | 1.103 | gleich |

## fp32_gemm: 19.7526 ms (Stock) / 19.3922 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `void cutlass::Kernel2<cutlass_80_simt_sgemm_256x128_8x4_nn_align1>(...` | 10/10 | 20253.033 | 19473.024 | 0.961 | gleich |

## transformer: 5.616 ms (Stock) / 6.3318 ms (nvdriver) pro Iteration
| Kernel | Anzahl S/N | Mittel µs S | Mittel µs N | N/S | Startparameter |
|---|---|---|---|---|---|
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_relu_f2f_stages_32x1_tn` | 30/30 | 258.561 | 326.831 | 1.264 | gleich |
| `ampere_fp16_s1688gemm_fp16_128x128_ldg8_f2f_stages_32x1_nt` | 20/20 | 343.809 | 426.979 | 1.242 | gleich |
| `void cutlass::Kernel2<cutlass_80_tensorop_f16_s16816gemm_relu_f16_6...` | 10/10 | 451.5 | 459.101 | 1.017 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_nn` | 10/10 | 326.661 | 442.62 | 1.355 | gleich |
| `ampere_fp16_s1688gemm_fp16_64x128_sliced1x2_ldg8_f2f_nt` | 20/20 | 164.611 | 203.918 | 1.239 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::CUDAF...` | 40/40 | 93.324 | 90.351 | 0.968 | gleich |
| `ampere_fp16_s1688gemm_fp16_256x64_ldg8_f2f_nn` | 20/20 | 158.766 | 197.675 | 1.245 | gleich |
| `ampere_fp16_s16816gemm_fp16_128x64_ldg8_f2f_tn` | 10/10 | 277.671 | 315.473 | 1.136 | gleich |
| `void pytorch_flash::flash_bwd_dq_dk_dv_loop_seqk_parallel_kernel<Fl...` | 10/10 | 258.474 | 333.854 | 1.292 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 70/70 | 37.719 | 46.754 | 1.240 | gleich |
| `void at::native::elementwise_kernel<128, 4, at::native::gpu_kernel_...` | 30/30 | 72.594 | 73.011 | 1.006 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::Binar...` | 10/10 | 191.518 | 193.017 | 1.008 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::(anon...` | 10/10 | 162.28 | 137.292 | 0.846 | gleich |
| `void at::native::vectorized_elementwise_kernel<4, at::native::FillF...` | 40/40 | 38.78 | 29.917 | 0.771 | gleich |
| `void at::native::reduce_kernel<128, 4, at::native::ReduceOp<c10::Ha...` | 40/40 | 28.435 | 28.704 | 1.009 | gleich |
| `void pytorch_flash::flash_fwd_kernel<Flash_fwd_kernel_traits<64, 12...` | 10/10 | 87.404 | 118.187 | 1.352 | gleich |
| `void at::native::(anonymous namespace)::GammaBetaBackwardCUDAKernel...` | 20/20 | 27.412 | 46.346 | 1.691 | gleich |
| `void pytorch_flash::flash_bwd_dot_do_o_kernel<true, Flash_bwd_kerne...` | 10/10 | 35.566 | 60.625 | 1.705 | gleich |
| `void at::native::(anonymous namespace)::layer_norm_grad_input_kerne...` | 20/20 | 18.052 | 18.751 | 1.039 | gleich |
| `void pytorch_flash::flash_bwd_convert_dq_kernel<Flash_bwd_kernel_tr...` | 10/10 | 34.257 | 35.626 | 1.040 | gleich |
| `void at::native::(anonymous namespace)::vectorized_layer_norm_kerne...` | 20/20 | 16.381 | 16.453 | 1.004 | gleich |
| `void at::native::reduce_kernel<512, 1, at::native::ReduceOp<c10::Ha...` | 10/10 | 7.245 | 7.408 | 1.022 | gleich |
