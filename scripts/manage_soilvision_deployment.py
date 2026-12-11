#!/usr/bin/env python3
"""Private deployment profiles for existing SoilVision staging and restricted pilot."""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
ID=re.compile(r"sha256:[0-9a-f]{64}")
DIGEST=re.compile(r"[0-9a-f]{64}")
RELEASE=re.compile(r"soc-v1-experimental-[0-9a-f]{16}")
TARGETS=("staging","pilot")
MOUNTS={"SOIL_COLOUR_REFERENCE":"/reference/munsell.csv",
        "SOILVISION_SOC_BASIC_FILE":"/models/basic.json",
        "SOILVISION_SOC_ENHANCED_FILE":"/models/enhanced.json"}
SOC_KEYS=("SOILVISION_SOC_RELEASE_ID","SOILVISION_SOC_BASIC_SHA256","SOILVISION_SOC_ENHANCED_SHA256",
          "SOILVISION_SOC_BASIC_FILE","SOILVISION_SOC_ENHANCED_FILE")
PROBE="""import json,urllib.request
from pathlib import Path
key=Path('/run/soilvision/proxy-key').read_text().strip()
req=urllib.request.Request('http://127.0.0.1:8080/api/v1/models',headers={'X-SoilVision-Proxy-Key':key})
with urllib.request.urlopen(req,timeout=10) as r:
    m=json.load(r)
print(json.dumps({k:m.get(k) for k in ('reference_sha256','carbon_prediction','carbon_release_id')}))
"""


def run(*args,env=None,timeout=120):
    return subprocess.check_output(args,cwd=ROOT,env=env,text=True,timeout=timeout,stderr=subprocess.PIPE).strip()


def inspect(ident):
    return json.loads(run("docker","inspect",ident))[0]


def image_id(ref):
    value=run("docker","image","inspect","--format","{{.Id}}",ref)
    if not ID.fullmatch(value):
        raise ValueError("Invalid local image identity")
    return value


def file_hash(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def container(target,service="soil-colour"):
    ids=run("docker","ps","-q","--filter","label=com.docker.compose.project=soilvision-"+target,
            "--filter","label=com.docker.compose.service="+service).splitlines()
    if len(ids)!=1:
        raise ValueError("Expected one running container in selected project")
    d=inspect(ids[0])
    labels=d["Config"]["Labels"]
    if labels.get("com.docker.compose.project")!="soilvision-"+target or labels.get("com.docker.compose.service")!=service:
        raise ValueError("Container project mismatch")
    return d


def mount(d,dest):
    matches=[m for m in d["Mounts"] if m["Destination"]==dest and m["Type"]=="bind" and not m["RW"]]
    if len(matches)!=1:
        raise ValueError("Expected read-only bind mount")
    return matches[0]["Source"]


def binding(d,port):
    ports=d["HostConfig"]["PortBindings"] or {}
    if set(ports)!={port} or len(ports[port])!=1:
        raise ValueError("Unexpected container port bindings")
    b=ports[port][0]
    return b["HostIp"],b["HostPort"]


def private_ip(value):
    ip=ipaddress.ip_address(value)
    # Explicitly permit only loopback or RFC1918 IPv4, not all private-ish ranges.
    allowed=[ipaddress.ip_network(n) for n in ("127.0.0.0/8","10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
    if not any(ip in n for n in allowed):
        raise ValueError("Public/wildcard binding is forbidden")
    return value


def capture(target):
    d=container(target)
    env=dict(v.split("=",1) for v in d["Config"]["Env"] if "=" in v)
    v={"SOIL_COLOUR_REFERENCE":mount(d,MOUNTS["SOIL_COLOUR_REFERENCE"])}
    if target=="pilot":
        ip,port=binding(d,"8080/tcp")
        v.update(SOILVISION_BIND_IP=private_ip(ip),SOIL_COLOUR_PORT=port,
                 SOILVISION_PROXY_KEY_PATH=mount(d,"/run/soilvision/proxy-key"))
    else:
        if d["HostConfig"]["PortBindings"]:
            raise ValueError("Staging backend must not publish ports")
        edge=container(target,"nginx")
        ip,port=binding(edge,"8443/tcp")
        if ip!="127.0.0.1":
            raise ValueError("Staging edge must bind loopback")
        key=Path(mount(d,"/run/soilvision/proxy-key"))
        if key.name!="proxy-key":
            raise ValueError("Unexpected staging key filename")
        v.update(SOILVISION_STAGING_DIR=str(key.parent),SOILVISION_STAGING_PORT=port,
                 SOILVISION_STAGING_NGINX_IMAGE=edge["Config"]["Image"])
    soc=env.get("SOILVISION_SOC_ENABLED")=="true"
    if soc:
        for k in SOC_KEYS:
            v[k]=mount(d,MOUNTS[k]) if k in MOUNTS else env[k]
    p={"schema":1,"target":target,"image_id":d["Image"],"soc_enabled":soc,
       "reference_sha256":file_hash(v["SOIL_COLOUR_REFERENCE"]),"variables":v}
    if target=="staging":
        p["nginx_image_id"]=edge["Image"]
    validate(p)
    return p


def validate(p):
    if p.get("schema")!=1 or p.get("target") not in TARGETS or not ID.fullmatch(p["image_id"]):
        raise ValueError("Invalid deployment profile")
    if type(p.get("soc_enabled")) is not bool or not DIGEST.fullmatch(p["reference_sha256"]):
        raise ValueError("Invalid model/reference configuration")
    v=p["variables"]
    allowed={"SOIL_COLOUR_REFERENCE"}
    if p["target"]=="pilot":
        allowed.update(("SOILVISION_BIND_IP","SOIL_COLOUR_PORT","SOILVISION_PROXY_KEY_PATH"))
        private_ip(v["SOILVISION_BIND_IP"])
        port=v["SOIL_COLOUR_PORT"]
    else:
        allowed.update(("SOILVISION_STAGING_DIR","SOILVISION_STAGING_PORT","SOILVISION_STAGING_NGINX_IMAGE"))
        port=v["SOILVISION_STAGING_PORT"]
        if not ID.fullmatch(p["nginx_image_id"]):
            raise ValueError("Invalid Nginx identity")
    if not port.isdecimal() or not 1024<=int(port)<=65535:
        raise ValueError("Invalid published port")
    if p["soc_enabled"]:
        allowed.update(SOC_KEYS)
        if not RELEASE.fullmatch(v["SOILVISION_SOC_RELEASE_ID"]):
            raise ValueError("Invalid frozen release ID")
        for mode in ("BASIC","ENHANCED"):
            digest=v["SOILVISION_SOC_"+mode+"_SHA256"]
            if not DIGEST.fullmatch(digest) or file_hash(v["SOILVISION_SOC_"+mode+"_FILE"])!=digest:
                raise ValueError("Private model digest mismatch")
    if set(v)!=allowed or not all(isinstance(s,str) and s and "\n" not in s and "\r" not in s and "\0" not in s for s in v.values()):
        raise ValueError("Unexpected deployment variables")
    for k in ("SOIL_COLOUR_REFERENCE","SOILVISION_PROXY_KEY_PATH","SOILVISION_STAGING_DIR",
              "SOILVISION_SOC_BASIC_FILE","SOILVISION_SOC_ENHANCED_FILE"):
        if k in v and not Path(v[k]).is_absolute():
            raise ValueError("Mount paths must be absolute")
    if file_hash(v["SOIL_COLOUR_REFERENCE"])!=p["reference_sha256"]:
        raise ValueError("Reference digest mismatch")
    if p["target"]=="pilot":
        if not Path(v["SOILVISION_PROXY_KEY_PATH"]).is_file():
            raise ValueError("Missing pilot proxy key")
    else:
        state=Path(v["SOILVISION_STAGING_DIR"])
        for name in ("proxy-key","proxy.inc","htpasswd","server.crt","server.key","ca.crt","password"):
            if not (state/name).is_file():
                raise ValueError("Missing existing staging state")
        if image_id(v["SOILVISION_STAGING_NGINX_IMAGE"])!=p["nginx_image_id"]:
            raise ValueError("Staging Nginx tag no longer matches captured image")
    if image_id(p["image_id"])!=p["image_id"]:
        raise ValueError("Application image not present locally")
    return p


def load(path):
    return validate(json.loads(path.read_text()))


def save(path,p):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Never overwrite rollback or another approved profile.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f:
        json.dump(p,f,indent=2,sort_keys=True)
        f.write("\n")


def promotion(pilot,staging,manifest,evidence,manifest_digest):
    if pilot["target"]!="pilot" or staging["target"]!="staging" or not staging["soc_enabled"]:
        raise ValueError("Expected pilot and SOC-enabled staging profiles")
    if manifest.get("nonroot_runtime_smoke_passed") is not True:
        raise ValueError("Candidate runtime smoke not passed")
    if evidence.get("status")!="LOCAL_CHECKS_PASSED_WITH_OPEN_GATES":
        raise ValueError("Local operational assessment not passed")
    passed={v["check"] for v in evidence["checks"] if v["status"]=="PASS"}
    required={"locked candidate identity matches staging","authenticated expected model release",
              "Python advisory audit","restart and exact model release recovery",
              "mixed SOC backend round concurrency 1","mixed SOC backend round concurrency 2"}
    if not required<=passed or any(v["status"]=="FAIL" for v in evidence["checks"]):
        raise ValueError("Required operational evidence missing")
    if (staging["image_id"]!=manifest["image_id"] or
            staging["image_id"]!=evidence["containers"]["soil-colour"]["image_id"] or
            evidence["release_manifest_sha256"]!=manifest_digest):
        raise ValueError("Candidate identity/evidence mismatch")
    if (pilot["reference_sha256"]!=staging["reference_sha256"] or
            evidence["reference_sha256"]!=staging["reference_sha256"] or
            evidence["carbon_release_id"]!=staging["variables"]["SOILVISION_SOC_RELEASE_ID"]):
        raise ValueError("Reference/model release mismatch")
    result={**pilot,"image_id":staging["image_id"],"soc_enabled":True,
            "variables":{**pilot["variables"],**{k:staging["variables"][k] for k in SOC_KEYS}}}
    return result


def same_network(p,current):
    keys=("SOILVISION_BIND_IP","SOIL_COLOUR_PORT","SOILVISION_PROXY_KEY_PATH","SOIL_COLOUR_REFERENCE") if p["target"]=="pilot" else (
        "SOILVISION_STAGING_DIR","SOILVISION_STAGING_PORT","SOILVISION_STAGING_NGINX_IMAGE","SOIL_COLOUR_REFERENCE")
    if any(p["variables"][k]!=current["variables"][k] for k in keys):
        raise ValueError("Network, key or reference path change refused")
    if p["reference_sha256"]!=current["reference_sha256"]:
        raise ValueError("Reference change refused")


def compose_env(p,tag):
    # Explicit values take precedence over repository .env and stale exports.
    env={k:v for k,v in os.environ.items() if not k.startswith(("SOILVISION_","SOIL_COLOUR_","COMPOSE_"))}
    env.update(p["variables"],SOILVISION_IMAGE=tag)
    return env


def compose(p,tag,*args):
    cmd=["docker","compose","--env-file","/dev/null","-p","soilvision-"+p["target"],
         "-f","docker-compose."+p["target"]+".yml"]
    if p["soc_enabled"]:cmd+=["-f","docker-compose.soc.yml"]
    return run(*cmd,*args,env=compose_env(p,tag),timeout=240)


def summary(p):
    return {"target":p["target"],"image_id":p["image_id"],"soc_enabled":p["soc_enabled"],
            "carbon_release_id":p["variables"].get("SOILVISION_SOC_RELEASE_ID"),
            "reference_sha256":p["reference_sha256"],
            "port":p["variables"].get("SOIL_COLOUR_PORT",p["variables"].get("SOILVISION_STAGING_PORT"))}


def probe(p):
    d=container(p["target"])
    if d["Image"]!=p["image_id"]:
        raise ValueError("Running image differs from selected profile")
    m=json.loads(run("docker","exec",d["Id"],"python","-c",PROBE))
    if m["reference_sha256"]!=p["reference_sha256"]:
        raise ValueError("Runtime reference digest mismatch")
    if p["soc_enabled"]:
        if m["carbon_prediction"]!="experimental" or m["carbon_release_id"]!=p["variables"]["SOILVISION_SOC_RELEASE_ID"]:
            raise ValueError("Runtime SOC release unavailable or incompatible")
    elif m["carbon_prediction"]!="disabled":
        raise ValueError("Unexpected carbon status")
    return m


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    c=sub.add_parser("capture");c.add_argument("--target",choices=TARGETS,required=True);c.add_argument("--out",type=Path,required=True)
    p=sub.add_parser("prepare-promotion")
    for key in ("pilot","staging","manifest","evidence","out"):p.add_argument("--"+key,type=Path,required=True)
    for action in ("plan","apply"):
        p=sub.add_parser(action);p.add_argument("--profile",type=Path,required=True)
        if action=="apply":
            p.add_argument("--rollback-out",type=Path,required=True)
            p.add_argument("--ack-restricted-deployment",choices=["yes"],required=True)
    args=parser.parse_args()
    os.umask(0o077)
    try:
        if args.action=="capture":
            p=capture(args.target);save(args.out,p)
        elif args.action=="prepare-promotion":
            p=promotion(load(args.pilot),load(args.staging),json.loads(args.manifest.read_text()),
                        json.loads(args.evidence.read_text()),file_hash(args.manifest))
            validate(p);save(args.out,p)
        else:
            p=load(args.profile)
            current=capture(p["target"])
            same_network(p,current)
            tag="soilvision:managed-"+p["image_id"].split(":")[1]
            # Config validation is read-only and does not print resolved paths.
            compose(p,tag,"config","--quiet")
            if args.action=="apply":
                save(args.rollback_out,current)
                run("docker","tag",p["image_id"],tag)
                if image_id(tag)!=p["image_id"]:
                    raise ValueError("Managed tag identity mismatch")
                compose(p,tag,"up","-d","--wait","--no-build","--pull","never")
                probe(p)
        print(json.dumps({"action":args.action,"status":"PASS",**summary(p)},indent=2))
    except Exception as exc:
        # Docker/HTTP exception details may contain private mount paths or headers.
        print(json.dumps({"action":args.action,"status":"FAIL","error_type":type(exc).__name__,
                          "detail":str(exc) if isinstance(exc,ValueError) and not isinstance(exc,json.JSONDecodeError) else "Review local configuration and container logs."}),file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
