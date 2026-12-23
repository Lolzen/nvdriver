# `/dev/nvidia-uvm-tools`: the UVM tools device (REA plan)

Stock source: OGKM 615.71.09 `kernel-open/nvidia-uvm/uvm_tools.c` (2842 lines), `uvm_ioctl.h`, `uvm_types.h`.
Evidence categories as in AGENTS.md §1.3: `[S]` stock source, `[O]` observed on the user's RTX 4090.

## 1. What differs today

- `[O]` Stock 615 creates `/dev/nvidia-uvm-tools` (minor 1 of the `nvidia-uvm` major); CUDA `stat`s it four times at
  start-up. nvidia_rs has no such node: `/dev/nvidia-uvm` is a misc device (`nvidia-rs-uvm`, symlinked), with no
  second minor.
- nvidia_rs implements only the tools commands that go to the **VA-space** fd (`/dev/nvidia-uvm`):
  `UVM_TOOLS_READ/WRITE_PROCESS_MEMORY`, `UVM_TOOLS_GET_PROCESSOR_UUID_TABLE(_V2)` (`nv_rs_core::uvm::tools`).
  `UVM_TOOLS_FLUSH_EVENTS` is routed there as well (to check).
- The **tools device** itself, with its event trackers, is missing. CUPTI / Nsight use it for unified-memory
  profiling (page faults, migrations, counters).

## 2. Stock's tools device `[S]`

- `file_operations` (`uvm_tools.c:2744-2754`): `open` (private_data NULL; fails with the global status),
  `release` (destroys the tracker), `unlocked_ioctl`/`compat_ioctl`, `poll`. No `mmap`.
- `ioctl` (`:670-685`), all `UVM_ROUTE_CMD_STACK_NO_INIT_CHECK`, any other command `-EINVAL`:
  `UVM_TOOLS_INIT_EVENT_TRACKER(_V2)`, `SET_NOTIFICATION_THRESHOLD`, `EVENT_QUEUE_ENABLE_EVENTS`,
  `EVENT_QUEUE_DISABLE_EVENTS`, `ENABLE_COUNTERS`, `DISABLE_COUNTERS`.
- `create_event_tracker` (`:1995-2091`), V1 entry `sizeof(UvmEventEntry)`, V2 `sizeof(UvmEventEntry_V2)`:
  1. `fget(uvmFd)`: none -> `NV_ERR_INSUFFICIENT_PERMISSIONS`; not an nvidia-uvm file -> the same; not
     `UVM_FD_VA_SPACE` -> `NV_ERR_ILLEGAL_ACTION` (no va_space_mm needed).
  2. Queue tracker when `queueBufferSize != 0`: `> UINT_MAX` -> `INVALID_ARGUMENT`; count must be a power of 2 and
     `>= 2`, else `INVALID_ARGUMENT`; `notification_threshold = count / 2`; `map_user_pages` of the queue buffer
     (`count * entry_size`) and of the control buffer (`sizeof(UvmToolsEventControlData)`).
  3. Counter tracker otherwise: `allProcessors`, `processor`; `map_user_pages` of `UVM_TOTAL_COUNTERS` `NvU64`s at
     `controlBuffer`.
  4. `atomic_long_cmpxchg(private_data, 0, tracker)`: a second init on the same fd -> `INVALID_ARGUMENT`.
  5. Any failure destroys the half-made tracker.
- `map_user_pages` (`:255-326`): `uvm_api_range_invalid` -> `INVALID_ADDRESS`; under `mmap_read_lock`,
  `check_vmas` (every VMA of the range exists and is not an nvidia-uvm mapping, else `INVALID_ARGUMENT`);
  `pin_user_pages(FOLL_WRITE)` of all pages, else `INVALID_ARGUMENT`; a page with `page_count > MAX_PAGE_COUNT`
  -> `INVALID_ARGUMENT`; `vmap`, else `NO_MEMORY`. Unmap: `vunmap`, `set_page_dirty` + unpin each page.
- `SET_NOTIFICATION_THRESHOLD` (`:2107-2130`): queue trackers only (else `INVALID_ARGUMENT`); sets the threshold and
  wakes the waiters when `(count + put_behind - get_ahead) & (count - 1) >= threshold` (`queue_needs_wakeup`).
- `EVENT_QUEUE_ENABLE/DISABLE_EVENTS` (`:2242-2316`): queue trackers only; enable refuses a mask with a bit outside
  `1 .. UvmEventNumTypes-1` (test events only with `uvm_enable_builtin_tests`) -> `INVALID_ARGUMENT`; subscribes the
  tracker to the VA space's per-event lists (V1 and V2 lists apart), then `tools_update_status` (perf callbacks);
  disable never fails.
- `ENABLE/DISABLE_COUNTERS` (`:2318-2388`): counter trackers only; the same with `UVM_TOTAL_COUNTERS` lists.
- `poll` (`:692-720`): `POLLERR` on a bad global status or a tracker that is not a queue; else `POLLIN|POLLRDNORM`
  when `queue_needs_wakeup`, and waits on the queue's wait queue.
- `release`/`destroy_event_tracker` (`:384-446`): unsubscribes, unmaps the buffers, `tools_update_status`, `fput`.
- Producers (`uvm_tools_record_*`, `uvm_tools_broadcast_replay*`, `uvm_tools_inc_counter`, `:448-1993`) write
  entries into each subscribed queue (`enqueue_event`, under the queue's spinlock, dropping when full and counting
  drops in the control data) and add to subscribed counters.

## 3. Plan (each step one branch; PRs only once a step is small enough to stand alone)

| Step | Content |
|---|---|
| **T1** | The device and the trackers, no producer yet: the node (misc device + `/dev/nvidia-uvm-tools`, as `/dev/nvidia-uvm`), open/release/ioctl/poll; the core model (`nv_rs_core::uvm::tools_tracker`: parameter layouts, the checks and their order above, the event and counter masks, `queue_needs_wakeup`); the C side's `map_user_pages` (`pin_user_pages` + `vmap`) and the wait queue. A tracker then behaves as stock's on a process with no UVM activity. |
| **T2** | `enqueue_event` and `inc_counter`, with the drop accounting, and `UVM_TOOLS_FLUSH_EVENTS`. |
| **T3** | The producers nvidia_rs has: GPU fatal faults (the R620 servicer's cancels), replays, CPU faults on managed memory, and HMM migrations once H4 exists. |

Open: the exact `UvmEventEntry(_V2)`, `UvmToolsEventControlData` and `UVM_TOTAL_COUNTERS` layouts of 615 (from
`uvm_types.h`), and whether CUDA opens the tools node before any tracker is asked for.
