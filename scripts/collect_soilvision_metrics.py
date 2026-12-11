#!/usr/bin/env python3
"""One-shot private collector for a local node_exporter textfile directory.

Requires operator Docker access; never expose Docker socket or proxy credentials
to Prometheus/node_exporter. A failed scrape replaces stale service metrics.
"""
import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from manage_soilvision_deployment import container, run

PROBE="""import urllib.request
from pathlib import Path
key=Path('/run/soilvision/proxy-key').read_text().strip()
req=urllib.request.Request('http://127.0.0.1:8080/ops/metrics?format=prometheus',
                           headers={'X-SoilVision-Proxy-Key':key})
with urllib.request.urlopen(req,timeout=10) as r:
    if 'version=0.0.4' not in r.headers.get('Content-Type',''):
        raise ValueError('Prometheus endpoint not available')
    data=r.read(8*1024*1024+1)
    if len(data)>8*1024*1024:
        raise ValueError('Metrics size limit')
    print(data.decode('ascii'),end='')
"""
METRIC=re.compile(r'(soilvision_[a-z0-9_]+)(\{[^{}\n]*\})? ([0-9.eE+\-]+)')


def number(value):
    v=float(value)
    if not math.isfinite(v) or v<0:
        raise ValueError("Invalid metric value")
    return v


def add_instance(raw,target):
    # The source is our fixed local backend, not arbitrary remote text.
    if target not in ("staging","pilot"):
        raise ValueError("Invalid target")
    lines=[]
    names=set()
    for line in raw.splitlines():
        if line.startswith(("# HELP soilvision_","# TYPE soilvision_")):
            lines.append(line)
            continue
        if not line:
            continue
        match=METRIC.fullmatch(line)
        if not match:
            raise ValueError("Unexpected metrics format")
        name,labels,value=match.groups()
        number(value)
        names.add(name)
        extra=labels[1:-1]+"," if labels and labels!="{}" else ""
        lines.append(name+"{"+extra+'soilvision_instance="'+target+'"} '+value)
    if not {"soilvision_process_uptime_seconds","soilvision_model_state","soilvision_upload_slots"}<=names:
        raise ValueError("Incomplete application metrics")
    return "\n".join(lines)+"\n"


def resource_metrics(details,target):
    # Kernel/engine counters, independent of application latency.
    label='{soilvision_instance="'+target+'"}'
    host=details["HostConfig"]
    rows={
        "soilvision_container_memory_limit_bytes":host["Memory"],
        "soilvision_container_cpu_limit_cores":host["NanoCpus"]/1e9,
        "soilvision_container_restart_count":details["RestartCount"],
        "soilvision_container_healthy":int(details["State"].get("Health",{}).get("Status")=="healthy"),
    }
    # docker stats gives a sampled working-set display, not a peak.
    stats=json.loads(run("docker","stats","--no-stream","--format","{{json .}}",details["Id"],timeout=20))
    rows["soilvision_container_cpu_percent"]=number(stats["CPUPerc"].rstrip("%"))
    rows["soilvision_container_memory_percent"]=number(stats["MemPerc"].rstrip("%"))
    return "".join("# TYPE "+k+" gauge\n"+k+label+" "+str(number(v))+"\n" for k,v in rows.items())


def render_collection(target,now,app=None,resources=None):
    label='{soilvision_instance="'+target+'"}'
    def metric(name,value):
        return "# TYPE "+name+" gauge\n"+name+label+" "+str(value)+"\n"
    return (metric("soilvision_collector_up",int(app is not None))+
            metric("soilvision_collector_resource_up",int(resources is not None))+
            metric("soilvision_collector_timestamp_seconds",now)+(app or "")+(resources or ""))


def atomic_write(path,content):
    # Temporary file lacks .prom suffix; rename only after complete write.
    fd,tmp=tempfile.mkstemp(prefix=".soilvision-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(),0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",choices=("staging","pilot"),required=True)
    p.add_argument("--textfile-dir",type=Path,required=True)
    args=p.parse_args()
    directory=args.textfile_dir.resolve(strict=True)
    if not directory.is_dir():
        p.error("Expected an existing private monitoring directory")
    app=resources=None
    try:
        details=container(args.target)
        try:
            app=add_instance(run("docker","exec",details["Id"],"python","-c",PROBE,timeout=20),args.target)
        except Exception:
            pass
        try:
            resources=resource_metrics(details,args.target)
        except Exception:
            pass
    except Exception:
        pass
    path=directory/("soilvision_"+args.target+".prom")
    atomic_write(path,render_collection(args.target,int(time.time()),app,resources))
    print(json.dumps({"target":args.target,"application_up":app is not None,"resources_up":resources is not None}))
    return int(app is None or resources is None)


if __name__=="__main__":
    raise SystemExit(main())
