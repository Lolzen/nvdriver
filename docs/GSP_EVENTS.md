# GSP-RM events and asynchronous RPCs, per release

What CPU-RM does with each message GSP-RM sends it unasked, in each supported release, and how
nvidia_rs matches that.

- **Releases covered:** 580.178.04 (no profile), 615.71.09, 620.85.02 and 621.73.03.
- **Evidence:** the stock `_kgspProcessRpcEvent` handlers and their callees in the open-gpu-kernel-modules tree of
  each release. Every row names the handler.
- **Status:** the PORTED/PARTIAL/MISSING marks on this page. `docs/PARITY_LEDGER.md` (domain `gsp_rm_rpcs`)
  does not show them yet: it still counts every RPC as PORTED because `gsp_rpc_codec` declares an encoder for it.
  The per-item reclassification is a separate ledger change.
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

2. **Generated tables.** `tools/driver_profile.py` renders `profile/v*/rpc.rs`, and `tools/gsp_rpc_profile.py --base`
   renders `gpu/gsp_event_base.rs`. Each is a `gsp_event::RpcAbi`.

3. **Decoding by name.** The kernel decodes every message with `gsp_event::decode(active(), function, payload)`. It
   looks up the event by name and reads fields by name at the release's offsets. The numbering is per release:
   - 580.178.04 has `NVLINK_ABM_FABRIC_HEALTH_MASK_UPDATE` at `0x1023`; 615.71.09 has `TRIGGER_BUGCHECK` there.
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
| `PMU_HALTED` | 615+ | `bFatalError = NV_TRUE` | `fatal`: every later RPC and GMCAPI command refused with ENODEV (`_kgspRpcSanityCheck`); unload sends no `GSP_SUSPEND` and stops its wait after one drain |
| `FORCED_DRIVER_SHUTDOWN` | 615+ | `gpuMarkDeviceForReset`, then `bFatalError` | `PBUS_SW_SCRATCH(30)` bit 0 on TU10x..GH100 (`gpuWritePBusScratch_TU102`), then `fatal`; GB10x+ use another register (not written) |
| `TRIGGER_BUGCHECK` | 615+ | `os_bug_check`: `panic(OS_BUG_CHECK_BUGCODE_STR[code])` | the same panic, the release's text |
| `RECOVERY_ACTION` | all (type values differ) | `gpuSetRecovery*` / `sysSetRecovery*` by type | flags kept by the release's type name; `gpuRefreshRecoveryAction` not ported (PARTIAL) |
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
   - A queued notification is taken only when every kernel callback it raises fits in the callback ring and the
     deferred table, so no recipient loses it; the SINGLE action falls back only once the callbacks were handed off.
   - RC records wait in a queue of 128 for this pass. The event drains stop reading GSP-RM's message queue while it
     is full, so a record stays with GSP-RM until there is room.
   - An RPC wait has to read past a record to its reply. When the queue is full there, the wait runs this pass on
     the queued records itself, as stock handles the record inside `_kgspRpcRecvPoll`. A record is dropped (and
     logged) only when the posted-event FIFO cannot take the queued records' notifications either.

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

## Known gap: `SEMAPHORE_SCHEDULE_CALLBACK`

`GF100_DISP_SW` (0x9072) can be allocated on GA10x/AD10x and is forwarded to GSP-RM, so this event can arrive.

Stock (`dispswReleaseSemaphoreAndNotifierFill`) does the following:

- With `F_SEMAPHORE_ADDR_VALID`, it only looks the address up.
- With `F_SEMAPHORE_RELEASE`, it writes an `NvGpuSemaphore` at `GPUVA`: data[0], timestamp lo, timestamp hi.
- With `F_NOTIFIER_FILL`, it writes a `NOTIFICATION` at index `NV9072_NOTIFIERS_NOTIFY_ON_VBLANK` (9).
- The target is found with `CliGetDmaMappingInfo(hVASpace, GPUVA)`, through the mapping's kernel address.

nvidia_rs does not write yet. Its DMA-mapping records do not keep the mapping's offset into its memory object, and
a write through a wrongly resolved mapping would corrupt kernel or client memory.
