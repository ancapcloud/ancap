"""CPU worker with local or SSH transport for fixed isolated tasks."""

import json
import shlex
import subprocess

SSH = [
    "ssh",
    "-T",
    "-o",
    "BatchMode=yes",
    "-o",
    "StrictHostKeyChecking=yes",
    "-o",
    "ConnectTimeout=6",
    "-o",
    "ClearAllForwardings=yes",
    "-o",
    "ForwardAgent=no",
    "ancap-server",
]
SAMPLE_METRICS = """
import json,os,time
def sample():
    with open("/proc/stat") as f:
        v=list(map(int,f.readline().split()[1:9]))
    return sum(v),v[3]+v[4]
a,b=sample()
time.sleep(.25)
c,d=sample()
with open("/proc/meminfo") as f:
    ram={line.split(":")[0]:int(line.split()[1]) for line in f}
print(json.dumps(dict(cpu_count=os.cpu_count(),cpu_percent=round(100*(1-(d-b)/max(1,c-a)),1),
    ram_total_mb=ram["MemTotal"]//1024,ram_used_mb=(ram["MemTotal"]-ram["MemAvailable"])//1024)))
"""


def metrics(*, local=False):
    output = subprocess.run(
        ["python3", "-I", "-S", "-B", "-"] if local else [*SSH, "python3 -I -S -B -"],
        input=SAMPLE_METRICS.encode(),
        stdout=subprocess.PIPE,
        timeout=12,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    data = json.loads(output.stdout)
    if data["ram_total_mb"] - data["ram_used_mb"] < 512:
        raise ValueError("Insufficient server memory")
    return {
        k: data[k] for k in ("cpu_count", "cpu_percent", "ram_total_mb", "ram_used_mb")
    }


def execute(program, payload, *, local=False):
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=16",
        "--memory=128m",
        "--memory-swap=128m",
        "--cpus=0.5",
        "--entrypoint",
        "python",
        "current-api:latest",
        "-I",
        "-S",
        "-B",
        "-c",
        program,
    ]
    result = subprocess.run(
        cmd if local else [*SSH, shlex.join(cmd)],
        input=payload,
        stdout=subprocess.PIPE,
        timeout=18,
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return json.loads(result.stdout)
