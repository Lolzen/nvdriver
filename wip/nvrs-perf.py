import sys, json
sys.path.insert(0, sys.argv[1] + "/tools")
import torch, perf_bench as p
torch.empty(1, device="cuda")
torch.cuda.synchronize()
r = {"device": torch.cuda.get_device_name(0), "torch": torch.__version__}
r.update(p.bench_pcie_and_d2d())
r.update(p.bench_pytorch())
print(json.dumps(r))