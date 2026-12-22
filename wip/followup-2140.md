# Follow-ups to #2140 (uvm-r620-instances-v6)

## Plan (decided 2026-12-21)

Two PRs, both cut from master after #2140 merges:

1. **Targeted PR: owed GR release flush / stale packets** (thread 4997492770). REA first, then decide
   whether to diverge from stock. Nothing else goes into this PR, so it stays small.
2. **Collection PR "uvm r620: instance table"**, for the small items:
   - an instance table that grows on demand instead of the fixed 512 entries per GPU
     (`INSTANCE_TABLE_ENTRIES`, round-4 architecture finding; stock has no bound, because
     `uvm_parent_gpu_add_user_channel` embeds the instance node in `uvm_user_channel_t` and fails
     only on the subctx-info allocation);
   - the VA-space check on the native retain path (`rmapi_node::lookup_channel`), as
     `nvGpuOpsVerifyChannel`.

## Done in #2140 round 2 (02eb9c78): channel-to-VA-space binding at retain

CodeRabbit round 1 (architecture finding) and round 2 (inline 4997684583) asked for it.
The GA10x retain now runs `va_space::verify_channel_va_space`, which mirrors
`nvGpuOpsVerifyChannel` (nv_gpu_ops.c:10034-10093, identical in 580.178.04 through 621.73.03):

- `NV_ERR_INVALID_CHANNEL` when the channel's RM VA space differs from the GPU VA space's
  `rm_space_id`;
- `NV_ERR_OTHER_DEVICE_FOUND` when they are on different GPUs.

Round 2 inline 4997684593 was also fixed: the UVM detach removes only its own registration
(token plus GPU VA space key).

Still open: the native (non-GA10x) retain path (`rmapi_node::lookup_channel`) has the same gap.
It does not feed the R620 instance table, so it is not urgent, but stock checks it on every GPU.

## Open: stale replayable packets after a skipped release flush (thread 4997492770)

The release flush of a GR channel (`uvm_r620::flush_buffer`) is skipped when GSP-RM does not
hold the buffer or the UVM kernel channel is not ready. Its failure is only logged.

- Stock behaviour: stock ignores the flush status too (uvm_va_space.c:2058-2061).
- CodeRabbit's concern: CodeRabbit accepts stock parity for now, but asks whether a packet of
  the old instance block can reach a new channel that reuses the block before the flush
  completes.
- Next step: REA whether GSP-RM itself orders instance block reuse after the channel's
  faults, then decide whether to diverge.

Round 2 architecture findings (b) and (d) are stock behaviour:

- `fault_buffer_flush_locked` skips every entry up to PUT for all channels, writes GET, then
  replays START (uvm_gpu_replayable_faults.c:600-658).

## Collection PR built (2026-12-21): pr/uvm-r620-table-v1 = 121aae4f

- No growable table needed: one entry per live GA10x channel (token key, removed in
  chan_release -> channel_gone), and the object table caps channels at MAX_CHAN = 2048.
  INSTANCE_TABLE_ENTRIES = 2048, with a const assert in ga10x_objects.rs.
- Left out on purpose:
  - Native (V100) retain-path VA-space check: no way to verify space-id resolution without hardware.
  - Refusing a registration when uvm_instance() is None: unproven that it never happens for a
    channel without a TSG, so it could break CUDA.
  - Link ordering (link() once per GSP session from publish_facts): not proven to be a gap.
- Targeted PR (thread 4997492770, stale packets after a skipped GR release flush) is still open.
