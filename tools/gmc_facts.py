#!/usr/bin/env python3
"""Compiler-exact facts of the GSP-RM 615.71.09 interface, checked against nvdriver's constants.

The kernel-side RM in NVIDIA's open kernel modules at tag 615.71.09 is the code that talks to the very
`gsp_ga10x.bin` of that release, so its headers are the reference for the transport (MCTP/NVDM queue elements),
the GMCAPI boot handshake, `GSP_ARGUMENTS_CACHED` and the `GspStaticConfigInfo` layout. This tool

  1. derives the include paths and defines from the tree's own `src/nvidia/Makefile`,
  2. compiles a probe with the same include prelude as `src/kernel/gpu/gsp/message_queue_cpu.c`,
  3. prints every size, offset and constant the 615 port relies on (`--emit`), and
  4. compares them with the values nvdriver uses (`EXPECTED` below; the Rust side is
     `src/nvidia/src/gpu/gsp_615.rs` and the shared MCTP/GMCAPI constants in `gsp_rpc.rs`).

Usage:
    OPEN_GPU_ROOT_615=/path/to/open-gpu-kernel-modules@615.71.09 python3 tools/oracle_gsp_615.py
    python3 tools/oracle_gsp_615.py --root DIR --emit        # facts as JSON, no comparison

Exit status 0 = every expected value matches; 1 = a difference (listed); 2 = the tree is missing or not 615.71.09.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

EXPECTED_SOURCE_VERSION = "615.71.09"

# key -> C expression (evaluated as unsigned long long in the probe)
FACTS = {
    # message queue element (message_queue_priv.h): MCTP/NVDM framing, no checksum
    "elem.sizeof": "sizeof(GSP_MSG_QUEUE_ELEMENT)",
    "elem.mctpMagic": "offsetof(GSP_MSG_QUEUE_ELEMENT, mctpMagic)",
    "elem.mctpPayloadSize": "offsetof(GSP_MSG_QUEUE_ELEMENT, mctpPayloadSize)",
    "elem.mctpHeader": "offsetof(GSP_MSG_QUEUE_ELEMENT, mctpHeader)",
    "elem.nvdmHeader": "offsetof(GSP_MSG_QUEUE_ELEMENT, nvdmHeader)",
    "elem.noEncryption.nvdmPayloadSize": "offsetof(GSP_MSG_QUEUE_ELEMENT, noEncryption.nvdmPayloadSize)",
    "elem.noEncryption.payload": "offsetof(GSP_MSG_QUEUE_ELEMENT, noEncryption.payload)",
    "elem.withEncryption.payload": "offsetof(GSP_MSG_QUEUE_ELEMENT, withEncryption.payload)",
    "elem.SIZE_NO_ENCRYPTION": "GSP_MSG_QUEUE_ELEMENT_SIZE_NO_ENCRYPTION",
    "elem.SIZE_WITH_ENCRYPTION": "GSP_MSG_QUEUE_ELEMENT_SIZE_WITH_ENCRYPTION",
    "elem.ENCRYPTION_OFFSET": "GSP_MSG_QUEUE_ELEMENT_ENCRYPTION_OFFSET",
    "MCTP_MAGIC": "MCTP_MAGIC",
    "MCTP_MAGIC_SEEN": "MCTP_MAGIC_SEEN",
    "mctp.transport_som_eom": "mctpCreateTransportHeader(1, 1, 0, 0, 0)",
    "mctp.nvdm_rm_rpc": "mctpCreateNvdmHeader(NVDM_TYPE_RM_RPC)",
    "mctp.nvdm_gmcapi": "mctpCreateNvdmHeader(NVDM_TYPE_GMCAPI)",
    "NVDM_TYPE_RM_RPC": "NVDM_TYPE_RM_RPC",
    "NVDM_TYPE_GMCAPI": "NVDM_TYPE_GMCAPI",
    # vGPU-style RPC header carried as the NVDM payload
    "rpc.sizeof": "sizeof(rpc_message_header_v)",
    "rpc.function": "offsetof(rpc_message_header_v, function)",
    "rpc.length": "offsetof(rpc_message_header_v, length)",
    "rpc.rpc_result": "offsetof(rpc_message_header_v, rpc_result)",
    "rpc.sequence": "offsetof(rpc_message_header_v, sequence)",
    # queue headers (msgq_priv.h)
    "msgqTx.sizeof": "sizeof(msgqTxHeader)",
    "msgqTx.entryOff": "offsetof(msgqTxHeader, entryOff)",
    # GMCAPI (gmcapi_base.h, gmcapi_table.h)
    "gmcapi.sizeof": "sizeof(GMCAPI_HEADER)",
    "gmcapi.command": "offsetof(GMCAPI_HEADER, command)",
    "gmcapi.size": "offsetof(GMCAPI_HEADER, size)",
    "gmcapi.sequence": "offsetof(GMCAPI_HEADER, sequence)",
    "gmcapi.status": "offsetof(GMCAPI_HEADER, response.status)",
    "gmcapi.data": "offsetof(GMCAPI_HEADER, data)",
    "GMCAPI_HEADER_COMMAND_ID_MASK": "GMCAPI_HEADER_COMMAND_ID_MASK",
    "GMCAPI_CMD_GSP_INIT": "GMCAPI_CMD_GSP_INIT",
    "GMCAPI_CMD_EXEC_GENERIC_BOOTLOADER": "GMCAPI_CMD_EXEC_GENERIC_BOOTLOADER",
    "GMCAPI_CMD_EXEC_HS_BINARY": "GMCAPI_CMD_EXEC_HS_BINARY",
    "GMCAPI_CMD_GSP_SUSPEND": "GMCAPI_CMD_GSP_SUSPEND",
    "GMCAPI_CMD_GSP_RESUME_DONE": "GMCAPI_CMD_GSP_RESUME_DONE",
    # RPC function / event numbers the GA10x path uses (rpc_global_enums.h)
    "fn.FREE": "NV_VGPU_MSG_FUNCTION_FREE",
    "fn.UNLOADING_GUEST_DRIVER": "NV_VGPU_MSG_FUNCTION_UNLOADING_GUEST_DRIVER",
    "fn.GET_GSP_STATIC_INFO": "NV_VGPU_MSG_FUNCTION_GET_GSP_STATIC_INFO",
    "fn.GSP_SET_SYSTEM_INFO": "NV_VGPU_MSG_FUNCTION_GSP_SET_SYSTEM_INFO",
    "fn.SET_REGISTRY": "NV_VGPU_MSG_FUNCTION_SET_REGISTRY",
    "fn.GSP_RM_CONTROL": "NV_VGPU_MSG_FUNCTION_GSP_RM_CONTROL",
    "fn.GSP_RM_ALLOC": "NV_VGPU_MSG_FUNCTION_GSP_RM_ALLOC",
    "ev.GSP_INIT_DONE": "NV_VGPU_MSG_EVENT_GSP_INIT_DONE",
    "ev.GSP_RUN_CPU_SEQUENCER": "NV_VGPU_MSG_EVENT_GSP_RUN_CPU_SEQUENCER",
    "ev.POST_EVENT": "NV_VGPU_MSG_EVENT_POST_EVENT",
    "ev.RC_TRIGGERED": "NV_VGPU_MSG_EVENT_RC_TRIGGERED",
    "ev.MMU_FAULT_QUEUED": "NV_VGPU_MSG_EVENT_MMU_FAULT_QUEUED",
    "ev.OS_ERROR_LOG": "NV_VGPU_MSG_EVENT_OS_ERROR_LOG",
    "ev.UCODE_LIBOS_PRINT": "NV_VGPU_MSG_EVENT_UCODE_LIBOS_PRINT",
    "ev.PERF_BRIDGELESS_INFO_UPDATE": "NV_VGPU_MSG_EVENT_PERF_BRIDGELESS_INFO_UPDATE",
    "ev.GSP_LOCKDOWN_NOTICE": "NV_VGPU_MSG_EVENT_GSP_LOCKDOWN_NOTICE",
    "ev.GSP_POST_NOCAT_RECORD": "NV_VGPU_MSG_EVENT_GSP_POST_NOCAT_RECORD",
    # GSP_ARGUMENTS_CACHED (gsp_init_args.h)
    "args.sizeof": "sizeof(GSP_ARGUMENTS_CACHED)",
    "args.magic": "offsetof(GSP_ARGUMENTS_CACHED, magic)",
    "args.size": "offsetof(GSP_ARGUMENTS_CACHED, size)",
    "args.flags": "offsetof(GSP_ARGUMENTS_CACHED, flags)",
    "args.mq.flags": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.flags)",
    "args.mq.sharedMemPhysAddr": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.sharedMemPhysAddr)",
    "args.mq.pageTableEntryCount": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.pageTableEntryCount)",
    "args.mq.cmdQueueOffset": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.cmdQueueOffset)",
    "args.mq.statQueueOffset": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.statQueueOffset)",
    "args.mq.queueElementHdrSize": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.queueElementHdrSize)",
    "args.mq.queueElementSizeMin": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.queueElementSizeMin)",
    "args.mq.queueElementSizeMax": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.queueElementSizeMax)",
    "args.mq.queueHeaderAlign": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.queueHeaderAlign)",
    "args.mq.queueElementAlign": "offsetof(GSP_ARGUMENTS_CACHED, messageQueueInitArguments.queueElementAlign)",
    "args.srInitArguments": "offsetof(GSP_ARGUMENTS_CACHED, srInitArguments)",
    "args.gpuInstance": "offsetof(GSP_ARGUMENTS_CACHED, gpuInstance)",
    "args.profilerArgs": "offsetof(GSP_ARGUMENTS_CACHED, profilerArgs)",
    "args.sysmemHeapArgs": "offsetof(GSP_ARGUMENTS_CACHED, sysmemHeapArgs)",
    "args.rmStateMonitorBufferArgs": "offsetof(GSP_ARGUMENTS_CACHED, rmStateMonitorBufferArgs)",
    "args.bindataArgs": "offsetof(GSP_ARGUMENTS_CACHED, bindataArgs)",
    "args.vbiosOverrideArgs": "offsetof(GSP_ARGUMENTS_CACHED, vbiosOverrideArgs)",
    "GSP_ARGUMENTS_MAGIC_VALUE": "GSP_ARGUMENTS_MAGIC_VALUE",
    "GSP_ARGUMENTS_FLAG_IN_PM_TRANSITION": "GSP_ARGUMENTS_FLAG_IN_PM_TRANSITION",
    "GSP_ARGUMENTS_FLAG_STACK_IN_DMEM": "GSP_ARGUMENTS_FLAG_STACK_IN_DMEM",
    "MESSAGE_QUEUE_INIT_FLAG_ENCRYPTION": "MESSAGE_QUEUE_INIT_FLAG_ENCRYPTION",
    "RM_PAGE_SIZE": "RM_PAGE_SIZE",
    "RM_PAGE_SHIFT": "RM_PAGE_SHIFT",
    # GspFwWprMeta (gsp_fw_wpr_meta.h)
    "wpr.sizeof": "sizeof(GspFwWprMeta)",
    "wpr.revision": "offsetof(GspFwWprMeta, revision)",
    "wpr.pagingConfig": "offsetof(GspFwWprMeta, pagingConfig)",
    "wpr.flags": "offsetof(GspFwWprMeta, flags)",
    "GSP_FW_WPR_META_REVISION": "GSP_FW_WPR_META_REVISION",
    # GspStaticConfigInfo (gsp_static_config.h): the fields the GA10x path reads
    "static.sizeof": "sizeof(GspStaticConfigInfo)",
    "static.gidInfo": "offsetof(GspStaticConfigInfo, gidInfo)",
    "static.fbRegionInfoParams": "offsetof(GspStaticConfigInfo, fbRegionInfoParams)",
    "static.fbRegion0": "offsetof(GspStaticConfigInfo, fbRegionInfoParams.fbRegion)",
    "static.fbRegionStride": "sizeof(((GspStaticConfigInfo *)0)->fbRegionInfoParams.fbRegion[0])",
    "static.engineCaps": "offsetof(GspStaticConfigInfo, engineCaps)",
    "static.fb_length": "offsetof(GspStaticConfigInfo, fb_length)",
    "static.bar1PdeBase": "offsetof(GspStaticConfigInfo, bar1PdeBase)",
    "static.bar2PdeBase": "offsetof(GspStaticConfigInfo, bar2PdeBase)",
    "static.bSplitVasBetweenServerClientRm": "offsetof(GspStaticConfigInfo, bSplitVasBetweenServerClientRm)",
    "static.hInternalClient": "offsetof(GspStaticConfigInfo, hInternalClient)",
    "static.hInternalDevice": "offsetof(GspStaticConfigInfo, hInternalDevice)",
    "static.hInternalSubdevice": "offsetof(GspStaticConfigInfo, hInternalSubdevice)",
    # GMCAPI over the RM queue (gmcapi_base.h, gmcapi_table.h, nvstatuscodes.h, message_queue_priv.h)
    "maxRpcSize": "gspMsgQueueGetMaxRpcSize(RM_PAGE_SIZE * 16, GSP_MSG_QUEUE_ELEMENT_SIZE_NO_ENCRYPTION)",
    "GMCAPI_HEADER_COMMAND_FLAGS_RESPONSE": "GMCAPI_HEADER_COMMAND_FLAGS_RESPONSE",
    "GMCAPI_FLAGS_FIRE_AND_FORGET": "GMCAPI_FLAGS_FIRE_AND_FORGET",
    "NV_ERR_GMCAPI_INVALID_COMMAND_ID": "NV_ERR_GMCAPI_INVALID_COMMAND_ID",
    "NV_ERR_GMCAPI_REQUEST_SIZE_TOO_LARGE": "NV_ERR_GMCAPI_REQUEST_SIZE_TOO_LARGE",
    "NV_ERR_GMCAPI_REQUEST_SIZE_TOO_SMALL": "NV_ERR_GMCAPI_REQUEST_SIZE_TOO_SMALL",
    "NV_ERR_GMCAPI_MAX_RESPONSE_SIZE_TOO_SMALL": "NV_ERR_GMCAPI_MAX_RESPONSE_SIZE_TOO_SMALL",
    "NV_ERR_GMCAPI_INTERNAL_RM_ERROR": "NV_ERR_GMCAPI_INTERNAL_RM_ERROR",
    # GspLoadExecHsBinaryParams (rmgspseq.h), the request of GMCAPI EXEC_HS_BINARY
    "hs.sizeof": "sizeof(GspLoadExecHsBinaryParams)",
    "hs.imemPhysAddr": "offsetof(GspLoadExecHsBinaryParams, imemPhysAddr)",
    "hs.dmemPhysAddr": "offsetof(GspLoadExecHsBinaryParams, dmemPhysAddr)",
    "hs.ucodeImemVA": "offsetof(GspLoadExecHsBinaryParams, ucodeImemVA)",
    "hs.ucodeImemPA": "offsetof(GspLoadExecHsBinaryParams, ucodeImemPA)",
    "hs.ucodeImemSize": "offsetof(GspLoadExecHsBinaryParams, ucodeImemSize)",
    "hs.ucodeDmemVA": "offsetof(GspLoadExecHsBinaryParams, ucodeDmemVA)",
    "hs.ucodeDmemPA": "offsetof(GspLoadExecHsBinaryParams, ucodeDmemPA)",
    "hs.ucodeDmemSize": "offsetof(GspLoadExecHsBinaryParams, ucodeDmemSize)",
    "hs.hsSigDmemAddr": "offsetof(GspLoadExecHsBinaryParams, hsSigDmemAddr)",
    "hs.engineIdMask": "offsetof(GspLoadExecHsBinaryParams, engineIdMask)",
    "hs.ucodeId": "offsetof(GspLoadExecHsBinaryParams, ucodeId)",
    # kernel-side RM controls whose layout changed since 580.178.04 (tools/diff_rm_layouts_615.py)
    "kgr_get_info.sizeof": "sizeof(NV2080_CTRL_INTERNAL_STATIC_KGR_GET_INFO_PARAMS)",
    "NV0080_CTRL_GR_INFO_INDEX_MAX_SUBCONTEXT_COUNT": "NV0080_CTRL_GR_INFO_INDEX_MAX_SUBCONTEXT_COUNT",
    "devinfo.sizeof": "sizeof(NV2080_CTRL_FIFO_GET_DEVICE_INFO_TABLE_PARAMS)",
    "devinfo.entries": "offsetof(NV2080_CTRL_FIFO_GET_DEVICE_INFO_TABLE_PARAMS, entries)",
    "devinfo.entry.sizeof": "sizeof(NV2080_CTRL_FIFO_DEVICE_ENTRY)",
    "ENGINE_INFO_TYPE_RM_ENGINE_TYPE": "ENGINE_INFO_TYPE_RM_ENGINE_TYPE",
    "ENGINE_INFO_TYPE_RUNLIST": "ENGINE_INFO_TYPE_RUNLIST",
    # GR_GET_INFO (v1, list behind a user pointer) answered through GR_GET_INFO_V2 (inline list)
    "gr_info_v2.sizeof": "sizeof(NV2080_CTRL_GR_GET_INFO_V2_PARAMS)",
    "gr_info_v2.grRouteInfo": "offsetof(NV2080_CTRL_GR_GET_INFO_V2_PARAMS, grRouteInfo)",
    "NV2080_CTRL_GR_INFO_MAX_SIZE": "NV2080_CTRL_GR_INFO_MAX_SIZE",
    # allocation blocks the kernel side fills for GSP-RM (alloc/alloc_channel.h, cla06c.h)
    "tsg.sizeof": "sizeof(NV_CHANNEL_GROUP_ALLOCATION_PARAMETERS)",
    "chan.sizeof": "sizeof(NV_CHANNEL_ALLOC_PARAMS)",
    "chan.hObjectEccError.end": "offsetof(NV_CHANNEL_ALLOC_PARAMS, hObjectEccError) + 4",
    "chan.hUserdMemory": "offsetof(NV_CHANNEL_ALLOC_PARAMS, hUserdMemory)",
    "chan.userdOffset": "offsetof(NV_CHANNEL_ALLOC_PARAMS, userdOffset)",
    "chan.engineType": "offsetof(NV_CHANNEL_ALLOC_PARAMS, engineType)",
    "chan.cid": "offsetof(NV_CHANNEL_ALLOC_PARAMS, cid)",
    "chan.subDeviceId": "offsetof(NV_CHANNEL_ALLOC_PARAMS, subDeviceId)",
    "chan.instanceMem": "offsetof(NV_CHANNEL_ALLOC_PARAMS, instanceMem)",
    "chan.userdMem": "offsetof(NV_CHANNEL_ALLOC_PARAMS, userdMem)",
    "chan.ramfcMem": "offsetof(NV_CHANNEL_ALLOC_PARAMS, ramfcMem)",
    "chan.mthdbufMem": "offsetof(NV_CHANNEL_ALLOC_PARAMS, mthdbufMem)",
    "chan.hPhysChannelGroup": "offsetof(NV_CHANNEL_ALLOC_PARAMS, hPhysChannelGroup)",
    "chan.internalFlags": "offsetof(NV_CHANNEL_ALLOC_PARAMS, internalFlags)",
    "chan.errorNotifierMem": "offsetof(NV_CHANNEL_ALLOC_PARAMS, errorNotifierMem)",
    "chan.ProcessID": "offsetof(NV_CHANNEL_ALLOC_PARAMS, ProcessID)",
    "chan.flags": "offsetof(NV_CHANNEL_ALLOC_PARAMS, flags)",
    "chan.hVASpace": "offsetof(NV_CHANNEL_ALLOC_PARAMS, hVASpace)",
    "chan.gpFifoEntries": "offsetof(NV_CHANNEL_ALLOC_PARAMS, gpFifoEntries)",
}

# What nvdriver uses for 615.71.09. Values marked "shared" are the 620 constants in gsp_rpc.rs, which the
# 615 headers must equal for the 620 framing code to be reusable; the others are src/nvidia/src/gpu/gsp_615.rs.
EXPECTED = {
    "elem.sizeof": 40, "elem.mctpMagic": 0, "elem.mctpPayloadSize": 4, "elem.mctpHeader": 8, "elem.nvdmHeader": 12,
    "elem.noEncryption.nvdmPayloadSize": 16, "elem.noEncryption.payload": 24, "elem.withEncryption.payload": 40,
    "elem.SIZE_NO_ENCRYPTION": 0x18,      # shared: MSG_ELEM_HDR_620_NO_ENC
    "elem.SIZE_WITH_ENCRYPTION": 0x28,    # shared: MSG_ELEM_HDR_620_WITH_ENC
    "elem.ENCRYPTION_OFFSET": 0x20,       # shared: MSG_ELEM_620_ENC_OFFSET
    "MCTP_MAGIC": 0x4D435450, "MCTP_MAGIC_SEEN": 0x5345454E,
    "mctp.transport_som_eom": 0xC0000001,  # shared: mctp_create_transport_header(1, 1, 0, 0, 0)
    "mctp.nvdm_rm_rpc": 0x2510DE7E,        # shared: mctp_create_nvdm_header(NVDM_TYPE_RM_RPC)
    "mctp.nvdm_gmcapi": 0x2610DE7E,        # shared: mctp_create_nvdm_header(NVDM_TYPE_GMCAPI)
    "NVDM_TYPE_RM_RPC": 0x25, "NVDM_TYPE_GMCAPI": 0x26,
    "rpc.sizeof": 32, "rpc.function": 12, "rpc.length": 8, "rpc.rpc_result": 16, "rpc.sequence": 24,
    "msgqTx.sizeof": 32, "msgqTx.entryOff": 16,
    "gmcapi.sizeof": 40, "gmcapi.command": 0, "gmcapi.size": 4, "gmcapi.sequence": 8, "gmcapi.status": 16,
    "gmcapi.data": 40, "GMCAPI_HEADER_COMMAND_ID_MASK": 0xFFFFFF,
    "GMCAPI_CMD_GSP_INIT": 0x10001, "GMCAPI_CMD_EXEC_GENERIC_BOOTLOADER": 0x10002,
    "GMCAPI_CMD_EXEC_HS_BINARY": 0x10003, "GMCAPI_CMD_GSP_SUSPEND": 0x10004, "GMCAPI_CMD_GSP_RESUME_DONE": 0x10005,
    "fn.FREE": 10, "fn.UNLOADING_GUEST_DRIVER": 47, "fn.GET_GSP_STATIC_INFO": 65, "fn.GSP_SET_SYSTEM_INFO": 72,
    "fn.SET_REGISTRY": 73, "fn.GSP_RM_CONTROL": 76, "fn.GSP_RM_ALLOC": 103,
    "ev.GSP_INIT_DONE": 0x1001, "ev.GSP_RUN_CPU_SEQUENCER": 0x1002, "ev.POST_EVENT": 0x1003,
    "ev.RC_TRIGGERED": 0x1004, "ev.MMU_FAULT_QUEUED": 0x1005, "ev.OS_ERROR_LOG": 0x1006,
    "ev.UCODE_LIBOS_PRINT": 0x100C, "ev.PERF_BRIDGELESS_INFO_UPDATE": 0x100F, "ev.GSP_LOCKDOWN_NOTICE": 0x101C,
    "ev.GSP_POST_NOCAT_RECORD": 0x1020,
    "GMCAPI_HEADER_COMMAND_FLAGS_RESPONSE": 0x1000000,  # shared: gsp_rpc.rs
    "GMCAPI_FLAGS_FIRE_AND_FORGET": 1,                 # nvgmc_keys.rs gmcapi::FLAGS_FIRE_AND_FORGET
}

PRELUDE_SOURCE = "src/kernel/gpu/gsp/message_queue_cpu.c"
EXTRA_HEADERS = (
    "gsp/gsp_fw_wpr_meta.h", "gpu/gsp/gsp_init_args.h", "libos_init_args.h", "msgq/msgq_priv.h",
    "gpu/gsp/gsp_static_config.h", "gmcapi/gmcapi_base.h", "gmcapi/gmcapi_gsp.h", "mctp_format.h",
    "nvdm_format.h", "vgpu/rpc_global_enums.h", "gpu/mem_mgr/rm_page_size.h", "rmgspseq.h",
    "ctrl/ctrl2080.h", "ctrl/ctrl0080.h", "gpu/fifo/engine_info.h", "alloc/alloc_channel.h", "class/cla06c.h",
)

# gsp_615.rs constant (module::NAME) -> header fact it must equal
RUST_FACTS = {
    "RM_PAGE_SIZE": "RM_PAGE_SIZE", "RM_PAGE_SHIFT": "RM_PAGE_SHIFT",
    "queue::ELEMENT_HDR_BYTES": "elem.SIZE_NO_ENCRYPTION",
    "rm_args::BYTES": "args.sizeof", "rm_args::MAGIC": "args.magic", "rm_args::SIZE": "args.size",
    "rm_args::FLAGS": "args.flags", "rm_args::MQ_FLAGS": "args.mq.flags",
    "rm_args::MQ_SHARED_MEM_PA": "args.mq.sharedMemPhysAddr", "rm_args::MQ_CMD_QUEUE_OFFSET": "args.mq.cmdQueueOffset",
    "rm_args::MQ_STAT_QUEUE_OFFSET": "args.mq.statQueueOffset",
    "rm_args::MQ_ELEMENT_HDR_SIZE": "args.mq.queueElementHdrSize",
    "rm_args::MQ_ELEMENT_SIZE_MIN": "args.mq.queueElementSizeMin",
    "rm_args::MQ_ELEMENT_SIZE_MAX": "args.mq.queueElementSizeMax",
    "rm_args::MQ_HEADER_ALIGN": "args.mq.queueHeaderAlign", "rm_args::MQ_ELEMENT_ALIGN": "args.mq.queueElementAlign",
    "rm_args::MQ_PTE_COUNT": "args.mq.pageTableEntryCount", "rm_args::SR_INIT": "args.srInitArguments",
    "rm_args::GPU_INSTANCE": "args.gpuInstance", "rm_args::PROFILER": "args.profilerArgs",
    "rm_args::SYSMEM_HEAP": "args.sysmemHeapArgs", "rm_args::RM_STATE_MONITOR": "args.rmStateMonitorBufferArgs",
    "rm_args::BINDATA": "args.bindataArgs", "rm_args::VBIOS_OVERRIDE": "args.vbiosOverrideArgs",
    "rm_args::MAGIC_VALUE": "GSP_ARGUMENTS_MAGIC_VALUE",
    "rm_args::FLAG_IN_PM_TRANSITION": "GSP_ARGUMENTS_FLAG_IN_PM_TRANSITION",
    "rm_args::FLAG_STACK_IN_DMEM": "GSP_ARGUMENTS_FLAG_STACK_IN_DMEM",
    "rm_args::MQ_FLAG_ENCRYPTION": "MESSAGE_QUEUE_INIT_FLAG_ENCRYPTION",
    "gmc::MAX_RPC_SIZE": "maxRpcSize",
    "gmc::ERR_INVALID_COMMAND_ID": "NV_ERR_GMCAPI_INVALID_COMMAND_ID",
    "gmc::ERR_REQUEST_SIZE_TOO_LARGE": "NV_ERR_GMCAPI_REQUEST_SIZE_TOO_LARGE",
    "gmc::ERR_REQUEST_SIZE_TOO_SMALL": "NV_ERR_GMCAPI_REQUEST_SIZE_TOO_SMALL",
    "gmc::ERR_MAX_RESPONSE_SIZE_TOO_SMALL": "NV_ERR_GMCAPI_MAX_RESPONSE_SIZE_TOO_SMALL",
    "gmc::ERR_INTERNAL_RM_ERROR": "NV_ERR_GMCAPI_INTERNAL_RM_ERROR",
    "hs_params::BYTES": "hs.sizeof", "hs_params::IMEM_PHYS_ADDR": "hs.imemPhysAddr",
    "hs_params::DMEM_PHYS_ADDR": "hs.dmemPhysAddr", "hs_params::UCODE_IMEM_VA": "hs.ucodeImemVA",
    "hs_params::UCODE_IMEM_PA": "hs.ucodeImemPA", "hs_params::UCODE_IMEM_SIZE": "hs.ucodeImemSize",
    "hs_params::UCODE_DMEM_VA": "hs.ucodeDmemVA", "hs_params::UCODE_DMEM_PA": "hs.ucodeDmemPA",
    "hs_params::UCODE_DMEM_SIZE": "hs.ucodeDmemSize", "hs_params::HS_SIG_DMEM_ADDR": "hs.hsSigDmemAddr",
    "hs_params::ENGINE_ID_MASK": "hs.engineIdMask", "hs_params::UCODE_ID": "hs.ucodeId",
    "rm_layout::KGR_GET_INFO_BYTES": "kgr_get_info.sizeof",
    "rm_layout::GR_INFO_INDEX_MAX_SUBCONTEXT_COUNT": "NV0080_CTRL_GR_INFO_INDEX_MAX_SUBCONTEXT_COUNT",
    "rm_layout::DEVICE_INFO_TABLE_BYTES": "devinfo.sizeof",
    "rm_layout::DEVICE_INFO_ENTRIES": "devinfo.entries",
    "rm_layout::DEVICE_INFO_ENTRY_BYTES": "devinfo.entry.sizeof",
    "rm_layout::ENGINE_INFO_TYPE_RM_ENGINE_TYPE": "ENGINE_INFO_TYPE_RM_ENGINE_TYPE",
    "rm_layout::ENGINE_INFO_TYPE_RUNLIST": "ENGINE_INFO_TYPE_RUNLIST",
    "rm_layout::GR_GET_INFO_V2_BYTES": "gr_info_v2.sizeof",
    "rm_layout::GR_GET_INFO_V2_ROUTE": "gr_info_v2.grRouteInfo",
    "rm_layout::GR_INFO_MAX_SIZE": "NV2080_CTRL_GR_INFO_MAX_SIZE",
    "rm_layout::CHANNEL_GROUP_ALLOC_BYTES": "tsg.sizeof",
    "rm_layout::CHANNEL_ALLOC_615.bytes": "chan.sizeof",
    "rm_layout::CHANNEL_ALLOC_615.user_end": "chan.hObjectEccError.end",
    "rm_layout::CHANNEL_ALLOC_615.h_userd_memory": "chan.hUserdMemory",
    "rm_layout::CHANNEL_ALLOC_615.userd_offset": "chan.userdOffset",
    "rm_layout::CHANNEL_ALLOC_615.engine_type": "chan.engineType",
    "rm_layout::CHANNEL_ALLOC_615.cid": "chan.cid",
    "rm_layout::CHANNEL_ALLOC_615.sub_device_id": "chan.subDeviceId",
    "rm_layout::CHANNEL_ALLOC_615.instance_mem": "chan.instanceMem",
    "rm_layout::CHANNEL_ALLOC_615.userd_mem": "chan.userdMem",
    "rm_layout::CHANNEL_ALLOC_615.ramfc_mem": "chan.ramfcMem",
    "rm_layout::CHANNEL_ALLOC_615.mthdbuf_mem": "chan.mthdbufMem",
    "rm_layout::CHANNEL_ALLOC_615.h_phys_channel_group": "chan.hPhysChannelGroup",
    "rm_layout::CHANNEL_ALLOC_615.internal_flags": "chan.internalFlags",
    "rm_layout::CHANNEL_ALLOC_615.error_notifier_mem": "chan.errorNotifierMem",
    "rm_layout::CHANNEL_ALLOC_615.process_id": "chan.ProcessID",
}

# Values that are local to a .c function, checked against the source text:
# gsp_615.rs constant -> (file under src/nvidia, regex with one group, base)
RUST_SOURCE_FACTS = {
    "queue::COMMAND_QUEUE_BYTES": (PRELUDE_SOURCE, r"defaultCommandQueueSize\s*=\s*(0x[0-9a-fA-F]+);", 16),
    "queue::STATUS_QUEUE_BYTES": (PRELUDE_SOURCE, r"defaultStatusQueueSize\s*=\s*(0x[0-9a-fA-F]+);", 16),
    "queue::HEADER_ALIGN": (PRELUDE_SOURCE, r"queueHeaderAlign\s*=\s*(\d+);", 10),
    "hs_params::DMEM_VA_INVALID": ("inc/kernel/gpu/falcon/falcon_common.h",
                                   r"#define FLCN_DMEM_VA_INVALID\s+(0x[0-9a-fA-F]+)", 16),
}
RUST_SOURCE_EXPR = {
    "queue::ELEMENT_SIZE_MIN": (PRELUDE_SOURCE, r"queueElementSizeMin\s*=\s*RM_PAGE_SIZE;", "RM_PAGE_SIZE"),
    "queue::ELEMENT_SIZE_MAX": (PRELUDE_SOURCE, r"queueElementSizeMax\s*=\s*RM_PAGE_SIZE \* 16;", "RM_PAGE_SIZE*16"),
    "queue::ELEMENT_ALIGN": (PRELUDE_SOURCE, r"queueElementAlign\s*=\s*RM_PAGE_SHIFT;", "RM_PAGE_SHIFT"),
    "gmc::GSP_INIT_MAX_RESPONSE": ("src/kernel/gpu/gsp/kernel_gsp.c",
                                   r"NvU32 maxStaticInfoDataSize = 48 \* 1024;", "48 * 1024"),
}
RUST_FILE = Path(__file__).resolve().parents[1] / "src/nvidia/src/gpu/gsp_615.rs"


def rust_constants(path: Path) -> dict:
    """`pub const NAME: T = <literal or simple expression>;` of gsp_615.rs, keyed `module::NAME` (top level: NAME)."""
    consts, stack, record = {}, [], None
    for line in path.read_text().splitlines():
        # a struct constant `pub const NAME: Type = Type { field: value, ... };` -> `module::NAME.field`
        if record is not None:
            if re.match(r"\s*\};", line):
                record = None
                continue
            m = re.match(r"\s*(\w+): (0x[0-9a-fA-F_]+|\d[\d_]*),", line)
            if m:
                consts[record + "." + m.group(1)] = int(m.group(2).replace("_", ""), 0)
            continue
        m = re.match(r"\s*pub const (\w+): \w+ = \w+ \{$", line)
        if m:
            record = ("::".join(stack) + "::" if stack else "") + m.group(1)
            continue
        m = re.match(r"\s*pub mod (\w+) \{", line)
        if m:
            stack.append(m.group(1))
            continue
        if re.match(r"^\}", line) and stack:
            stack.pop()
            continue
        m = re.match(r"\s*pub const (\w+): \w+ = (.+);", line)
        if not m:
            continue
        expr = re.sub(r"\bas (u\d+|usize)\b", "", m.group(2)).replace("super::", "")
        expr = re.sub(r"(?<=[0-9a-fA-Fx])_(?=[0-9a-fA-F])", "", expr)
        env = {k: v for k, v in consts.items() if "::" not in k}
        env.update({k.split("::")[1]: v for k, v in consts.items() if stack and k.startswith(stack[-1] + "::")})
        try:
            value = eval(expr, {"__builtins__": {}}, env)  # literals and +,*,<< over known names only
        except Exception:
            continue
        if isinstance(value, int):
            consts[("::".join(stack) + "::" if stack else "") + m.group(1)] = value
    return consts
DEFINES = ("-DNVCPU_X86_64", "-DNV_LINUX", "-DNVOS_IS_UNIX")


def tree_version(root: Path) -> str:
    text = (root / "version.mk").read_text()
    m = re.search(r"^NVIDIA_VERSION\s*=\s*(\S+)", text, re.MULTILINE)
    return m.group(1) if m else ""


def makefile_flags(rm: Path) -> list:
    """`CFLAGS +=` include paths, defines and forced includes of src/nvidia/Makefile, made absolute."""
    text = (rm / "Makefile").read_text().splitlines()
    mbed = ""
    for line in text:
        m = re.match(r"\s*MBEDTLS_VERSION\s*\??:?=\s*(\S+)", line)
        if m:
            mbed = m.group(1)
    common = (rm / ".." / "common").resolve()
    flags = []
    for line in text:
        m = re.match(r"\s*CFLAGS\s*\+=\s*(.*)", line)
        if not m:
            continue
        value = m.group(1).replace("$(SRC_COMMON)", str(common)).replace("$(MBEDTLS_VERSION)", mbed)
        if "$(" in value:
            continue
        if value.startswith("-I "):
            path = value[3:].strip()
            flags.append("-I" + (path if path.startswith("/") else str((rm / path).resolve())))
        elif value.startswith("-include "):
            flags += ["-include", value.split(None, 1)[1].strip()]
        elif value.startswith("-D"):
            flags.append(value.strip().replace('"', ''))
    return flags


def probe_source(rm: Path) -> str:
    prelude = []
    for line in (rm / PRELUDE_SOURCE).read_text().splitlines()[:150]:
        if re.match(r"#(include|define|undef)\b", line):
            prelude.append(line)
    lines = ["#include <stdatomic.h>", "#include <stdio.h>", "#include <stddef.h>"] + prelude
    lines += [f'#include "{h}"' for h in EXTRA_HEADERS]
    lines.append("int main(void) {")
    lines.append('    printf("{\\n");')
    keys = list(FACTS)
    for i, key in enumerate(keys):
        sep = "," if i + 1 < len(keys) else ""
        lines.append(f'    printf("  \\"{key}\\": %llu{sep}\\n", (unsigned long long)({FACTS[key]}));')
    lines.append('    printf("}\\n");')
    lines.append("    return 0;")
    lines.append("}")
    return "\n".join(lines) + "\n"


def collect(root: Path) -> dict:
    rm = root / "src" / "nvidia"
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "probe615.c"
        exe = Path(tmp) / "probe615"
        src.write_text(probe_source(rm))
        cmd = ["gcc", "-std=gnu11", "-w", *DEFINES, *makefile_flags(rm), str(src), "-o", str(exe)]
        r = subprocess.run(cmd, cwd=rm, capture_output=True, text=True)
        if r.returncode != 0:
            sys.stderr.write(r.stderr[-4000:])
            raise SystemExit("probe build failed")
        out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.environ.get("OPEN_GPU_ROOT_615", ""),
                    help="open-gpu-kernel-modules checkout at tag 615.71.09 (env OPEN_GPU_ROOT_615)")
    ap.add_argument("--emit", action="store_true", help="print the facts as JSON and do not compare")
    args = ap.parse_args()
    root = Path(args.root) if args.root else None
    if root is None or not (root / "version.mk").is_file():
        print(json.dumps({"passed": False, "error": "set --root or OPEN_GPU_ROOT_615 to a 615.71.09 checkout"}))
        return 2
    version = tree_version(root)
    if version != EXPECTED_SOURCE_VERSION:
        print(json.dumps({"passed": False, "error": f"tree is {version}, need {EXPECTED_SOURCE_VERSION}"}))
        return 2
    facts = collect(root)
    if args.emit:
        print(json.dumps(facts, indent=2, sort_keys=True))
        return 0
    diffs = {k: {"expected": v, "header": facts.get(k)} for k, v in EXPECTED.items() if facts.get(k) != v}
    rust = rust_constants(RUST_FILE)
    checked = len(EXPECTED)
    for name, fact in RUST_FACTS.items():
        checked += 1
        if rust.get(name) != facts.get(fact):
            diffs["gsp_615.rs " + name] = {"rust": rust.get(name), "header": facts.get(fact), "fact": fact}
    rm = root / "src" / "nvidia"
    for name, (rel, pattern, base) in RUST_SOURCE_FACTS.items():
        checked += 1
        m = re.search(pattern, (rm / rel).read_text())
        header = int(m.group(1), base) if m else None
        if rust.get(name) != header:
            diffs["gsp_615.rs " + name] = {"rust": rust.get(name), "source": header, "file": rel}
    for name, (rel, pattern, expr) in RUST_SOURCE_EXPR.items():
        checked += 1
        found = re.search(pattern, (rm / rel).read_text()) is not None
        value = eval(expr, {"__builtins__": {}}, facts) if found else None
        if rust.get(name) != value:
            diffs["gsp_615.rs " + name] = {"rust": rust.get(name), "source": value, "file": rel}
    result = {"passed": not diffs, "source_version": version, "checked": checked, "diffs": diffs}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not diffs else 1


if __name__ == "__main__":
    raise SystemExit(main())
