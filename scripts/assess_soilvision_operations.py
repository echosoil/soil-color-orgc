#!/usr/bin/env python3
"""Local staging-only operational evidence. Never target a public service."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time

import httpx
from validate_soilvision_staging import ROOT, command, inspect_stack

ROUNDS=(1,2,4,8,16,50)


def evaluate_round(result,concurrency):
    counts=result["status_counts"]
    if sum(counts.values())!=result["offered"] or not set(counts)<={"200","503"} or counts.get("200",0)==0:
        return "FAIL"
    if concurrency<=2 and counts.get("200",0)!=result["offered"]:
        return "FAIL"
    # Overload shedding is expected above configured processing capacity.
    # A pass at high concurrency is not a claim that all clients were served.
    return "PASS"


def config_checks(details):
    host=details["HostConfig"]
    mounts=details.get("Mounts",[])
    return {
        "nonroot_uid":details["Config"]["User"]=="10001:10001",
        "read_only_root":host["ReadonlyRootfs"] is True,
        "no_privileged_mode":not host["Privileged"],
        "drop_all_capabilities":"ALL" in (host.get("CapDrop") or []) and not host.get("CapAdd"),
        "no_new_privileges":any(x in {"no-new-privileges","no-new-privileges:true","no-new-privileges=true"}
                                for x in host.get("SecurityOpt") or []),
        "memory_cpu_pid_limits":host.get("Memory",0)>0 and host.get("NanoCpus",0)>0 and host.get("PidsLimit",0)>0,
        "expected_read_only_bind_mounts":{m["Destination"] for m in mounts if m["Type"]=="bind"}==
            {"/reference/munsell.csv","/run/soilvision/proxy-key","/models/basic.json","/models/enhanced.json"}
            and all(not m["RW"] for m in mounts if m["Type"]=="bind"),
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--soc-release",required=True)
    p.add_argument("--release-manifest",type=Path,help="Optional PR #22 manifest; require exact candidate image ID")
    p.add_argument("--max-concurrency",type=int,choices=ROUNDS,default=16)
    p.add_argument("--ack-staging-load",choices=["yes"],required=True)
    p.add_argument("--audit",action="store_true",help="Run Python advisory audit using pip-audit in operator venv")
    p.add_argument("--restart",action="store_true",help="Restart only verified staging backend and check release recovery")
    args=p.parse_args()
    state=Path(os.environ["SOILVISION_STAGING_DIR"]).resolve()
    port=int(os.getenv("SOILVISION_STAGING_PORT","8443"))
    if not 1024<=port<=65535:
        p.error("Expected unprivileged localhost port")
    base=f"https://127.0.0.1:{port}"
    password=(state/"password").read_text().strip()
    if not password:
        p.error("Missing staging credentials")
    os.umask(0o077)
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False,mode=0o700)
    report={"scope":"localhost staging only; synthetic requests; no production load",
            "revision":command("git","rev-parse","HEAD").strip(),"checks":[],"rounds":[],
            "limitations":["Direct backend benchmark bypasses Nginx and authentication edge limits.",
                           "Concurrency is offered requests, not independent researchers or sustained users.",
                           "Rejected 503 requests are counted separately from successful throughput.",
                           "Resource snapshots are not peak measurements; no availability/SLA claim.",
                           "No worker hard-deadline, independent security certification or EOSC acceptance.",
                           "OS/base/Nginx vulnerability scans and public network review remain external gates."]}
    def record(name,status,detail=None):
        row={"check":name,"status":status}
        if detail is not None:row["detail"]=detail
        report["checks"].append(row)
        print(status,name,flush=True)
    try:
        ids,containers=inspect_stack(port)
        report["containers"]=containers
        ident=ids["soil-colour"]
        details=json.loads(command("docker","inspect",ident))[0]
        record("verified staging project and loopback edge","PASS")
        if args.release_manifest:
            payload=args.release_manifest.read_bytes()
            manifest=json.loads(payload)
            if manifest["image_id"]!=containers["soil-colour"]["image_id"]:
                raise ValueError("Running image differs from candidate manifest")
            report["release_manifest_sha256"]=hashlib.sha256(payload).hexdigest()
            record("locked candidate identity matches staging","PASS")
        else:
            record("locked candidate identity","NOT_RUN","No release manifest supplied")
        for k,v in config_checks(details).items():
            record(k,"PASS" if v else "FAIL")
        if any(c["status"]=="FAIL" for c in report["checks"]):
            raise ValueError("Container hardening check failed")
        tls=ssl.create_default_context(cafile=str(state/"ca.crt"))
        with httpx.Client(verify=tls,trust_env=False,follow_redirects=False,timeout=30) as client:
            def metadata():
                r=client.get(base+"/api/v1/models",auth=("staging",password))
                r.raise_for_status()
                m=r.json()
                if m.get("carbon_prediction")!="experimental" or m.get("carbon_release_id")!=args.soc_release:
                    raise ValueError("Unexpected carbon release")
                return m
            m=metadata()
            report["carbon_release_id"]=m["carbon_release_id"]
            report["reference_sha256"]=m["reference_sha256"]
            record("authenticated expected model release","PASS")
            if client.get(base+"/api/v1/models").status_code!=401 or client.get(base+"/ops/metrics",auth=("staging",password)).status_code!=404:
                raise ValueError("Edge access gate failed")
            record("anonymous rejected and private metrics hidden","PASS")
            source=(ROOT/"scripts/benchmark_soilvision_soc.py").read_text()
            for concurrency in ROUNDS:
                if concurrency>args.max_concurrency:break
                n=max(20,2*concurrency)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future=pool.submit(command,"docker","exec","-i",ident,"python","-",str(n),
                                       str(concurrency),args.soc_release,input=source,timeout=180)
                    samples=[]
                    for _ in range(8):
                        if future.done() and samples:break
                        try:
                            raw=command("docker","stats","--no-stream","--format","{{json .}}",ident,timeout=15)
                            v=json.loads(raw)
                            samples.append({"cpu":v["CPUPerc"],"memory":v["MemUsage"],"memory_pct":v["MemPerc"]})
                        except Exception:
                            pass
                        if not future.done():time.sleep(.5)
                    result=json.loads(future.result())
                result.update(concurrency=concurrency,resource_samples=samples)
                report["rounds"].append(result)
                status=evaluate_round(result,concurrency)
                record(f"mixed SOC backend round concurrency {concurrency}",status)
                if status=="FAIL":break
                time.sleep(2)
            if args.restart:
                command("docker","restart",ident,timeout=45)
                start=time.monotonic()
                recovered=False
                for _ in range(30):
                    try:
                        metadata()
                        recovered=True;break
                    except (httpx.HTTPError,ValueError):
                        time.sleep(2)
                report["restart_recovery_seconds"]=time.monotonic()-start
                record("restart and exact model release recovery","PASS" if recovered else "FAIL")
            else:record("restart recovery","NOT_RUN")
        raw=command("docker","exec",ident,"python","-m","pip","freeze")
        if any("://" in line or " @ " in line for line in raw.splitlines()):
            raise ValueError("Non-index dependency inventory")
        pins=out/"dependencies.txt";pins.write_text(raw+"\n")
        report["dependencies_sha256"]=hashlib.sha256(pins.read_bytes()).hexdigest()
        command("docker","exec",ident,"python","-m","pip","check")
        record("installed dependency consistency","PASS")
        if args.audit:
            dest=out/"python-advisories.json"
            try:
                proc=subprocess.run([sys.executable,"-m","pip_audit","-r",str(pins),"--no-deps","--disable-pip",
                                     "--format","json","--output",str(dest)],capture_output=True,timeout=180)
                deps=json.loads(dest.read_text())["dependencies"]
                findings=sum(len(v.get("vulns",[])) for v in deps)
                skipped=sum("skip_reason" in v for v in deps)
                report["python_audit"]={"exit_code":proc.returncode,"findings":findings,"skipped":skipped}
                record("Python advisory audit","PASS" if proc.returncode==0 and not findings and not skipped else "REVIEW")
            except Exception:
                record("Python advisory audit","NOT_RUN","Audit unavailable or failed to produce evidence")
        else:record("Python advisory audit","NOT_RUN")
    except Exception as exc:
        # Never log subprocess output, HTTP headers, file paths or credentials.
        record("operational setup/execution","FAIL",type(exc).__name__)
    record("OS/base/Nginx vulnerability review","NOT_RUN","External approved scanner and review required")
    record("public access and security acceptance","NOT_RUN","Separate administrator acceptance")
    report["status"]="FAIL" if any(v["status"]=="FAIL" for v in report["checks"]) else "LOCAL_CHECKS_PASSED_WITH_OPEN_GATES"
    (out/"operations-summary.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Evidence:",out/"operations-summary.json")
    return int(report["status"]=="FAIL")


if __name__=="__main__":
    raise SystemExit(main())
