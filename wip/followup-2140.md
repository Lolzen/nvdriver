# Follow-up to #2140 (uvm-r620-instances-v6): channel-to-VA-space binding at retain

Source: CodeRabbit round 1 on #2140, review 6435504526, Architecture Finding (Minor, security, inferred).
No inline thread.

## Finding

The R620 fault handler trusts the page tree UVM selected (`find_tree(gpu_va_space)`)
as the target of a VA-scoped cancel. Nothing checks that this tree belongs to the
channel's own VA space. The GA10x retain path (`gsp_route::ga10x_retain_into`)
receives no `gpu_va_space` and does not compare it with the channel's RM VAS
(`Chan.vas`).

## Stock behaviour (615.71.09)

`nvGpuOpsRetainChannel` -> `nvGpuOpsVerifyChannel` (src/nvidia/src/kernel/rmapi/nv_gpu_ops.c:10042-10078):

- It resolves the UVM GPU VA space's `OBJVASPACE` (`vaspaceGetByHandleOrDeviceDefault`).
- It refuses the retain with `NV_ERR_INVALID_CHANNEL` when `pKernelChannel->pVAS != pVAS`.

## Gap in nvidia_rs

The check is missing on the GA10x path. The gap existed before #2140: the retain
never checked it. #2140 now relies on the binding for precise cancels.

## Plan

1. REA-confirm `nvGpuOpsVerifyChannel` in 615.71.09 and 580.178.04, including the
   status ordering against `uvm_may_use_rm_object` and the channel lookup.
2. Give the tree the RM VAS it was registered with (UVM_REGISTER_GPU_VASPACE
   hClient/hVaSpace, already dup'd for the tree).
3. Pass `gpu_va_space` into `ga10x_retain_into` and compare it with `Chan.vas`
   (the device-default VAS when the channel names none). Return
   `NV_ERR_INVALID_CHANNEL` on a mismatch.
4. Add a test where the channel's VAS differs from the registered GPU VA space and
   the retain is refused.
