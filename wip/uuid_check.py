#!/usr/bin/env python3
# nvdiag 16: does the GPU UUID CUDA reports (cuDeviceGetUuid) match the deviceUUID Vulkan reports (vulkaninfo)?
# mpv's CUDA interop finds the CUDA device of the display by this UUID.
# Usage: python3 uuid_check.py vulkaninfo.txt
import ctypes
import re
import sys

cuda = ctypes.CDLL("libcuda.so.1")
rc = cuda.cuInit(0)
print(f"cuInit: {rc}")
dev = ctypes.c_int()
rc = cuda.cuDeviceGet(ctypes.byref(dev), 0)
print(f"cuDeviceGet: {rc}")
uuid = (ctypes.c_ubyte * 16)()
for name in ("cuDeviceGetUuid_v2", "cuDeviceGetUuid"):
    fn = getattr(cuda, name, None)
    if fn is not None:
        rc = fn(uuid, dev)
        print(f"{name}: {rc}")
        break
cuda_uuid = bytes(uuid).hex()

vk_uuid = None
with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
    for line in f:
        m = re.search(r"deviceUUID\s*=\s*([0-9a-fA-F-]{36})", line)
        if m:
            vk_uuid = m.group(1).replace("-", "").lower()
            break

print(f"CUDA   uuid: {cuda_uuid}")
print(f"Vulkan uuid: {vk_uuid}")
print("RESULT", "MATCH" if vk_uuid == cuda_uuid else "MISMATCH")
