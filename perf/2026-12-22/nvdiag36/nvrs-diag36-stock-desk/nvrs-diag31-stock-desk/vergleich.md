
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
