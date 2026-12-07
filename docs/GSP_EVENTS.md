# GSP-RM events and asynchronous RPCs, per release

What CPU-RM does with each message GSP-RM sends it unasked, in each supported release, and how
nvidia_rs matches that.

- **Releases covered:** 580.178.04 (no profile), 615.71.09, 620.85.02 and 621.73.03.
- **Evidence:** the stock `_kgspProcessRpcEvent` handlers and their callees in the open-gpu-kernel-modules tree of
  each release. Every row names the handler.
- **Status:** the per-item status, with notes, is in `docs/PARITY_LEDGER.md` (domain `gsp_rm_rpcs`).
- **Testing:** nothing on this page has run on hardware. It is checked offline only (`gsp_event_tests`,
  `driver_profile.py generate --check`).

## How the release is followed

1. **Extraction.** `tools/gsp_rpc_profile.py` reads each release's tree and records:
   - the function and event numbers (`rpc_global_enums.h`);
   - which events `_kgspProcessRpcEvent` dispatches, and to which handler (with a digest of its body);
   - the events processed at boot without the API lock;
   - the C layout of every handled event's structure and of every request structure the kernel sends;
   - `OS_BUG_CHECK_BUGCODE_STR`;
   - `GPU_RECOVERY_EVENT_TYPE`.

   It writes `analysis/gsp-rpc/580.178.04.json` and `analysis/driver-profiles/<release>/rpc.json`.

2. **Generated tables.** `tools/driver_profile.py` renders `profile/v*/rpc.rs`, and `--base` renders
   `gpu/gsp_event_base.rs`. Each is a `gsp_event::RpcAbi`.

3. **Decoding by name.** The kernel decodes every message with `gsp_event::decode(active(), function, payload)`. It
   looks up the event by name and reads fields by name at the release's offsets. The numbering is per release:
   - 580.178.04 has `NVLINK_ABM_FABRIC_HEALTH_MASK_UPDATE` at `0x1022`; 615.71.09 has `RECOVERY_ACTION` there.
   - The `GPU_RECOVERY_EVENT_TYPE` members are numbered differently: 580.178.04 `SYS_REBOOT = 2`, 615.71.09+
     `SYS_OS_REBOOT = 2`.

4. **Guard for a new release.** It fails `gsp_event_tests` if:
   - `_kgspProcessRpcEvent` dispatches an event not in `HANDLED`;
   - a structure lacks a field `decode` reads (`REQUIRED`);
   - it has a recovery type not in `RECOVERY_TYPES`.

   `driver_profile.py` reports it as well:
   - section 8 lists events whose handler body changed;
   - `references.json` lists every stock function the code cites, by digest.

## Events

| Event | Releases | Stock handler | nvidia_rs |
|-------|----------|---------------|-----------|
| `GSP_INIT_DONE` | all | consumed by `_kgspRpcRecvPoll` at boot | same |
| `GSP_RUN_CPU_SEQUENCER` | 580 (615+ do not dispatch it) | `_kgspRpcRunCpuSequencer` | CPU sequencer (`run_sequencer`) |
| `POST_EVENT` | all, list dispatch differs from 615 | `_kgspRpcPostEvent`: `bNotifyList=0` the one `hEvent`; `bNotifyList=1` every subdevice (`gpuNotifySubDeviceEvent`) in 580, in 615+ only when the event's notifier is a subdevice, else that notifier's own list (`osEventNotificationWithInfo`) | the same (`gsp_event::post_event_target`), queued, then posted to OS events and kernel callbacks; ECC_DBE page offlining not ported (PARTIAL) |
| `RC_TRIGGERED` | all, layout grows in 615 | `_kgspRpcRCTriggered` | see "RC" below (PARTIAL) |
| `MMU_FAULT_QUEUED` | 580 | `nv_schedule_uvm_isr` | logged; the GA10x path registers no UVM ISR (PARTIAL) |
| `OS_ERROR_LOG` | all | `nvErrorLog`: Xid text | Xid text to the kernel log (PARTIAL: no journal) |
| `UCODE_LIBOS_PRINT` | all | the ucode's print buffer | logged |
| `GSP_LOCKDOWN_NOTICE` | all | `bInLockdown` | kept |
| `GSP_POST_NOCAT_RECORD` | all | `rcdbNocatInsertNocatError` | logged, no NOCAT journal (PARTIAL) |
| `ECC_POSSIBLE_ERR_FAST_PATH` | 615+ | `NV_RM_RPC_ECC_NOTIFIER_WRITE_ACK` (async) | ack sent once the message is handled |
| `PMU_HALTED` | 615+ | `bFatalError = NV_TRUE` | `fatal`: every later RPC refused with ENODEV |
| `FORCED_DRIVER_SHUTDOWN` | 615+ | `gpuMarkDeviceForReset`, then `bFatalError` | `PBUS_SW_SCRATCH(30)` bit 0 on TU10x..GH100 (`gpuWritePBusScratch_TU102`), then `fatal`; GB10x+ use another register (not written) |
| `TRIGGER_BUGCHECK` | 615+ | `os_bug_check`: `panic(OS_BUG_CHECK_BUGCODE_STR[code])` | the same panic, the release's text |
| `RECOVERY_ACTION` | all (number differs) | `gpuSetRecovery*` / `sysSetRecovery*` by type | flags kept by the release's type name; `gpuRefreshRecoveryAction` not ported (PARTIAL) |
| `FECS_ERROR` | all | `fecsHandleFecsLoggingError` resets the FECS trace buffer | no FECS trace buffer is bound (PARTIAL) |
| `UPDATE_GSP_TRACE` | all | records to the bound GSP trace buffer (RATS) | none bound (PARTIAL) |
| `SIM_READ`, `SIM_WRITE` | all | only under `IS_SIMULATION` | excluded |
| `VGPU_CONFIG`, `VGPU_GSP_PLUGIN_TRIGGERED`, `MIG_CI_CONFIG_UPDATE` | all | vGPU host / plugin offload only | excluded |
| `SEMAPHORE_SCHEDULE_CALLBACK` | all | `dispswReleaseSemaphoreAndNotifierFill` | MISSING (below) |
| `TIMED_SEMAPHORE_RELEASE` | all | `tsemaRelease` | MISSING |
| `GPUACCT_PERFMON_UTIL_SAMPLES` | all | GPU accounting samples | MISSING |
| `PERF_GPU_BOOST_SYNC_LIMITS_CALLBACK`, `PERF_BRIDGELESS_INFO_UPDATE` | all | SLI GPU boost sync | MISSING |
| `EXTDEV_INTR_SERVICE` | all | G-Sync board (`OBJGSYNC`) | MISSING |
| `PFM_REQ_HNDLR_STATE_SYNC_CALLBACK` | all | platform request handler | MISSING |
| `UPDATE_GRID_DISPLAYLESS_PARAMS` | 620+ | `OBJGRIDDISPLAYLESS`, then `NV2080_NOTIFIERS_HOTPLUG` | MISSING |
| `NVLINK_*`, `GPU_GFM_STATE_CHANGE` | all | `KernelNvlink` | MISSING (AD10x has no NVLink, never sent on Ada) |

Every MISSING event is still received and decoded. It is logged once per event (`Event::Absent`) and nothing else
is done with it.

## RC (`RC_TRIGGERED`)

The kernel side runs in two steps:

1. `ga10x_gsp::Ga10xGsp::rc_triggered` decodes the record and queues it.
2. `ga10x_objects::rc_triggered` runs at the GPU level, under the RM API lock, before the queued posted events are
   delivered. Steps 1 to 5 below happen here.

Step by step:

0. **580.178.04 only.** A record whose `exceptType` is `ROBUST_CHANNEL_FAST_PATH_ERROR` (141) is only acknowledged
   with `ECC_NOTIFIER_WRITE_ACK`. 580 has no `ECC_POSSIBLE_ERR_FAST_PATH` event, so the ack rides on
   `RC_TRIGGERED`. 615+ do not check for it.

1. **Find the channel.**
   - The channel is looked up only on a PF (gfid 0).
   - It is the channel with `chid` on the runlist of `nv2080EngineType`.
   - 615.71.09+ with `rcChannelInfoType` not `CHANNEL_INFO`: the channel whose instance block matches
     `instblkAddr` (VRAM aperture, gfid).
   - No channel: `NV_ERR_INVALID_CHANNEL`, and nothing is notified.
   - A VF record: 580 notifies the subdevices; 615+ return before any notification.

2. **615.71.09+ (`krcErrorSetNotifier`): write the error notifier.**
   - Which channels: each channel of the TSG when `scope` is TSG, else the one channel.
   - What is written: slot 0 of the error notifier. info32 = `exceptType`, info16 = the NV2080 engine,
     status = 0xffff.
   - Through a context DMA (`NOTIFICATION`: TimeLo at +0), its index-0 events are also notified.
   - Through memory (`NvNotification`, `nanoseconds[0]` = TimeHi, as `notifyFillNvNotification` writes it).
   - A channel with no error context fails the call, and nothing further is notified.
   - 580.178.04 leaves this write to GSP-RM (CPU-RM writes only under confidential compute).

3. **Notify each channel (`krcErrorSendEventNotificationsCtxDma`).**
   - With a context DMA as error context: that context DMA's index-0 events, data = its handle.
   - Otherwise: the channel's `NV*6F_NOTIFIERS_RC` (0) events.
   - In 615+ a context DMA is therefore notified twice, as in stock.

4. **Notify the subdevices.** `NV2080_NOTIFIERS_RC_ERROR` (37) goes to every subdevice of the GPU whose
   `notifyActions[37]` is not DISABLE.
   - CPU-RM records the action when GSP-RM accepts `NV2080_CTRL_CMD_EVENT_SET_NOTIFICATION`.
   - A SINGLE action falls back to DISABLE after firing.

5. **Not done:**
   - `krcCheckBusError`;
   - the RC diagnostic journal;
   - 620.85.02's `_kgspCtxswDumpJournal`;
   - `sysSetRecoveryOsRebootRequired` for UVM-owned channels;
   - the subdevice's `SET_MEMORY_NOTIFIES` memory;
   - info32/info16 in OS-event data: nvidia_rs's OS-event post carries no data, for every event.

## Requests the kernel sends without waiting

`Ga10xGsp::send_async` (`_issueRpcAsync`) works on both the 580 queue framing and the GMCAPI framing.

- Its reply is dropped when it arrives (`mark_stale` / `take_stale`).
- `ECC_NOTIFIER_WRITE_ACK` has no payload, and its number comes from the release's `RpcAbi`.
- It goes out once the message that asked for it has been handled: after a drain pass, and after each RPC reply.

## Requests CPU-RM sends on its own

Besides `GSP_RM_CONTROL`, `GSP_RM_ALLOC` and `FREE`, stock CPU-RM sends some requests of its own.

- **Encoding.** `gpu::gsp_request` encodes each one by field name in the release's layout. `tools/gsp_rpc_profile.py`
  (`SENT`) extracts these layouts.
- **Sending.** `Ga10xGpu::rpc_request` takes the function number from the release's `RpcAbi`.
- **Missing function or field.** A release without the function, or whose layout lacks a field nvidia_rs writes, gets
  `NV_ERR_NOT_SUPPORTED` rather than a request at old offsets.
- **New release.** `driver_profile.py` reports a request layout that changed (`rpc:request:*`) and a change in what
  `kgspInitRm` sends (`rpc:boot:*`).

| Request | Stock sender | nvidia_rs |
|---------|--------------|-----------|
| `IDLE_CHANNELS` | `NV_ESC_RM_IDLE_CHANNELS` → `RmIdleChannels` → `rpcIdleChannels_v03_00` | `NVOS30_FLAGS_CHANNEL_SINGLE` on a mirrored device or subdevice (PARTIAL, see below) |
| `SWITCH_TO_VGA` | control `0x00800290` (`deviceCtrlCmdGpuVirtualizationSwitchToVga_IMPL`, not ROUTE_TO_PHYSICAL) | the RPC, no payload; its result is the control's status |
| `SET_GUEST_SYSTEM_INFO` | 580.178.04 `kgspInitRm` before `GET_GSP_STATIC_INFO`; 615.71.09+ vGPU only | sent at the same point where `Boot::guest_system_info` says so; another VGX version fails the boot (PARTIAL, see below) |
| `INIT_GSP_TRACE_CRASH_BUFFER` | `kgspInitGspTraceCrashBuffer` / `kgspInitRatsCrashBuffer`, on by default; 620.85.02+ add a LIBOS buffer | sent at the same point with the release's buffers; logged raw at the first RPC timeout (PARTIAL, see below) |
| `GPU_EXEC_REG_OPS` | control `0x20800122`: offsets checked against the user register access map, operations sent inline | the same checks in the same order; the operations go inline in chunks of 100 and the user pointer never reaches GSP-RM (see below) |

`IDLE_CHANNELS` in detail:

- **Same in every release.** `RmIdleChannels` is the same in all four releases.
- **Device and subdevice.** A subdevice is replaced by its device. Any other class is `NV_ERR_INVALID_OBJECT_HANDLE`.
- **What GSP-RM does.** It checks the channel and waits with the caller's timeout.
- **Not covered: `CHANNEL_LIST` with entries.** It stays `NOT_SUPPORTED` because its three handle arrays are user
  pointers the adapter does not copy. An empty list is `NV_OK`, as in stock.

`SET_GUEST_SYSTEM_INFO` in detail (`RmRpcSetGuestSystemInfo`, `Ga10xGpu::guest_system_info`):

- **Request.** The driver identity (`NV_VERSION_STRING`, `NV_BUILD_BRANCH_VERSION`, `NV_DISPLAY_DRIVER_TITLE`,
  `NV_BUILD_CHANGELIST_NUM`), each string buffer length 256, and the release's VGX version.
- **Answer.** `_issueRpcAndWait` fails on `rpc_result`. After that, `rpc_result_private` is the version verdict.
  The transport keeps it as `Ga10xGsp::last_result_private`, and `gsp_request::guest_system_info_verdict` decides
  as stock does:
  - agreed;
  - retry with the version GSP-RM asks for, if it is not below `NV_VGPU_GRIDSW_VERSION_MIN_SUPPORTED_INTERNAL`
    (`Boot::vgx_min_supported`, 0x25.0x0E);
  - refused.
- **Not ported: a version other than the release's.** Stock sends the request again and switches its RPC layouts
  (`rpcSetIpVersion`). Below the minimum it sends three `LOG` lines. nvidia_rs's layouts are the release's own, so any
  other version fails the boot before anything more is sent.
- **Not sent: `SET_GUEST_SYSTEM_INFO_EXT`.** It is vGPU-only (`GPU_GET_VGPU_RPC`).

`INIT_GSP_TRACE_CRASH_BUFFER` in detail (`Ga10xGpu::trace_crash_buffer`, `Ga10xGsp::alloc_rats`):

- **When.** 580.178.04 sends it right after `GET_GSP_STATIC_INFO`. 615.71.09 and later send it first after boot.
  nvidia_rs sends it right after `static_info()` on both paths.
- **Buffers.** `Boot::trace_records` × `Boot::trace_record_bytes` (50 × 32 in every release so far), zeroed coherent
  system memory. 620.85.02 and later have a second buffer for LIBOS (`libosPa`, `libosSize`;
  `gsp_request::trace_crash_buffers`). A release whose default turns it off has 0 records and sends nothing.
- **Failure.** If the RPC fails, the boot fails, as stock's `NV_ASSERT_OK_OR_GOTO` does. The buffers are freed with
  the GSP state.
- **Log.** At the first RPC timeout every record is logged, as `_kgspLogGspTraceCrashBuffer` /
  `_kgspLogRatsCrashBuffer` do. The difference: nvidia_rs logs each record as its four raw 64-bit words. The record
  layout differs between releases (`NV_RATS_GSP_TRACE_RECORD_V1`, `NV_RATS_RECORD_V2`), and 620.85.02's oldest-first
  ordering is not applied.
- **Not ported.** The registry keys `RmGspTraceCrashLogging` and `RmGspTraceCrashLoggingBufferSize` (the defaults
  apply), and the Confidential Computing exclusion.

`GPU_EXEC_REG_OPS` in detail (`gsp_route::exec_reg_ops`, `gpu::regops`, `Ga10xGpu::exec_reg_ops`):

- **Same in every release.** The control path, `gpuValidateRegOps` and `rpcGpuExecRegOps_v12_01` are unchanged from
  580.178.04 to 621.73.03. Only the access map's compressed buffer grows, from 4096 to 16384 bytes in 615.71.09
  (`RegOps::access_map_compressed_max` in the profile).
- **Access map at boot.** `gpuStatePreInit` → `gpuConstructUserRegisterAccessMap` asks GSP-RM with
  `NV2080_CTRL_CMD_INTERNAL_GPU_GET_USER_REGISTER_ACCESS_MAP` (0x20800a41). nvidia_rs does this in `boot_rm` right
  after the memory setup:
  - Size 0 means the chip has no map, and none is kept.
  - No compressed data means everything is allowed.
  - Otherwise the map is inflated with `gpu::gz_inflate`, which follows stock `inflate.c` (oracle vectors from all
    four releases).
  - Unless `unpriv_profiling=1` (`RmProfilingAdminOnly` 0), the profiling ranges are then denied.
  - A failure fails the boot, as in stock.
- **The control, in stock order.**
  1. `CHECK_PARAMS_OR_RETURN`: the parameters must be 48 bytes.
  2. `rmapiParamsAcquire` on `regOps`: `regOpCount` × 32 must fit in `NvU32`, there must be no size without a pointer
     and no pointer without a size, and the size must be at most 1 MiB. The C side copies the list in through
     `nested_plan` (a fault is `INVALID_ADDRESS`) and out again whatever the status.
  3. The control's flags.
  4. `_cmn`: the list checks, `initRegStatus`, then `gpuValidateRegOps`. That checks offsets against the BAR0 length
     and, for a caller without `CAP_SYS_ADMIN`, against the map.
  5. The RPC.
- **RPC.**
  - The operations go inline after the 56-byte request.
  - The header declares only the request; the operations travel in the element's pages. On 580 that is
    `GspMsgQueueSendCommand`'s whole-element copy; on 615+ it is the GMC record.
  - Chunks of 100; a chunk that fails is skipped, and the last chunk's status is the control's.
  - The difference: stock sends later chunks from the reply buffer GSP-RM echoed, while nvidia_rs rebuilds each chunk
    from the request. For an echoing GSP-RM the bytes are the same.
- **Not yet run on a card.** The first test belongs in a VFIO VM. Every GSP reply now reads whole pages, and the boot
  makes one more internal control call.

## Known gap: `SEMAPHORE_SCHEDULE_CALLBACK`

`GF100_DISP_SW` (0x9072) can be allocated on GA10x/AD10x and is forwarded to GSP-RM, so this event can arrive.

Stock (`dispswReleaseSemaphoreAndNotifierFill`) does the following:

- With `F_SEMAPHORE_ADDR_VALID`, it only looks the address up.
- With `F_SEMAPHORE_RELEASE`, it writes an `NvGpuSemaphore` at `GPUVA`: data[0], timestamp lo, timestamp hi.
- With `F_NOTIFIER_FILL`, it writes a `NOTIFICATION` at index `NV9072_NOTIFIERS_NOTIFY_ON_VBLANK` (9).
- The target is found with `CliGetDmaMappingInfo(hVASpace, GPUVA)`, through the mapping's kernel address.

nvidia_rs does not write yet. Its DMA-mapping records do not keep the mapping's offset into its memory object, and
a write through a wrongly resolved mapping would corrupt kernel or client memory.
