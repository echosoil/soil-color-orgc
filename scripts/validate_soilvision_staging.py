#!/usr/bin/env python3
"""Local-only acceptance evidence for the independent SoilVision staging stack."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time

import httpx

from benchmark_soilvision_backend import synthetic_png

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker","compose","-p","soilvision-staging","-f",str(ROOT/"docker-compose.staging.yml")]


def command(*args, timeout=60, input=None):
    return subprocess.run(args,cwd=ROOT,input=input,text=True,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True).stdout


def inspect_stack(port):
    ids={}
    evidence={}
    for service in ("soil-colour","nginx"):
        ident=command(*COMPOSE,"ps","-q",service).strip()
        if not ident or "\n" in ident:
            raise ValueError("Expected exactly one staging container")
        details=json.loads(command("docker","inspect",ident))[0]
        labels=details["Config"]["Labels"]
        if labels.get("com.docker.compose.project")!="soilvision-staging" or labels.get("com.docker.compose.service")!=service:
            raise ValueError("Not the staging project")
        if not details["State"]["Running"]:
            raise ValueError("Staging container not running")
        ports=details["NetworkSettings"]["Ports"] or {}
        bindings=[(k,p["HostIp"],p["HostPort"]) for k,arr in ports.items() for p in (arr or [])]
        expected=[] if service=="soil-colour" else [("8443/tcp","127.0.0.1",str(port))]
        if bindings!=expected:
            raise ValueError("Unexpected published port; stop and review staging configuration")
        ids[service]=ident
        evidence[service]={"image_id":details["Image"],"image_tag":details["Config"]["Image"],
                           "published_ports":bindings,"health":details["State"].get("Health",{}).get("Status"),
                           "memory_limit_bytes":details["HostConfig"]["Memory"],
                           "nano_cpus":details["HostConfig"]["NanoCpus"]}
    return ids,evidence


def browser_check(base,password,body):
    from playwright.sync_api import sync_playwright, expect
    # Only staging origin; the API has already verified the generated local CA.
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            context=browser.new_context(http_credentials={"username":"staging","password":password},
                                        ignore_https_errors=True,accept_downloads=True,
                                        service_workers="block")
            external=[]
            def route_request(route):
                url=route.request.url
                if url==base or url.startswith(base+"/"):
                    route.continue_()
                else:
                    external.append("non_staging_request")
                    route.abort()
            context.route("**/*",route_request)
            page=context.new_page()
            page.set_default_timeout(30000)
            errors=[]
            page.on("pageerror",lambda error:errors.append("javascript_error"))
            page.goto(base+"/")
            expect(page.locator("h1")).to_contain_text("Explore the colour")
            page.locator("#photo").set_input_files({"name":"synthetic.png","mimeType":"image/png","buffer":body})
            expect(page.locator("#preview")).to_be_visible()
            expect(page.locator("#analyze")).to_be_enabled()
            # Legacy colour-only regression, even with SOC enabled.
            expect(page.locator("#carbon-availability")).not_to_contain_text("Checking")
            if page.locator("#carbon-request").is_checked():
                page.locator("#carbon-request").uncheck()
            # Draw a soil ROI with pointer interaction; assert inputs change.
            page.locator("#stage").scroll_into_view_if_needed()
            box=page.locator("#stage").bounding_box()
            page.mouse.move(box["x"]+box["width"]*.35,box["y"]+box["height"]*.45)
            page.mouse.down()
            page.mouse.move(box["x"]+box["width"]*.65,box["y"]+box["height"]*.7,steps=8)
            page.mouse.up()
            assert abs(float(page.locator("#x0").input_value())-.35)<.03
            page.locator("#reset").click()
            page.locator("#detect-gray").click()
            expect(page.locator("#gray-box")).to_be_visible()
            expect(page.locator("#detect-gray")).to_be_enabled()
            page.locator("#manual-gray").check()
            for ident,value in (("gx0",".08"),("gy0",".8"),("gx1",".88"),("gy1",".88")):
                page.locator("#"+ident).fill(value)
            page.locator("#check-gray").click()
            expect(page.locator("#gray-info")).to_contain_text("ramp accepted")
            expect(page.locator(".gray-patch")).to_have_count(11)
            page.locator("#gray").check()
            page.locator("#analyze").click()
            expect(page.locator("#results")).to_be_visible()
            expect(page.locator("#used-box")).to_be_visible()
            expect(page.locator("#metrics")).to_contain_text("applied")
            expect(page.locator("#gray-details")).to_be_visible()
            with page.expect_download() as info:
                page.locator("#json").click()
            data=json.loads(Path(info.value.path()).read_text())
            assert data["gray_calibration"]=="applied" and data["carbon_proxy"] is None
            assert data["gray_region"]["source"]=="manual" and "carbon" not in data
            with page.expect_download() as info:
                page.locator("#csv").click()
            with Path(info.value.path()).open(newline="",encoding="utf-8") as handle:
                rows=list(csv.DictReader(handle))
            assert len(rows)==1 and rows[0]["gray_calibration"]=="applied"
            page.locator("#x0").fill("0.38")
            expect(page.locator("#results")).to_be_hidden()
            assert not external and not errors
            context.close()
        finally:
            browser.close()


def carbon_browser_check(base,password,body,release):
    from playwright.sync_api import sync_playwright, expect
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        try:
            ctx=browser.new_context(http_credentials={"username":"staging","password":password},
                                    ignore_https_errors=True,accept_downloads=True,service_workers="block")
            external=[]; errors=[]
            def route_request(route):
                if route.request.url==base or route.request.url.startswith(base+"/"):
                    route.continue_()
                else:
                    external.append(True);route.abort()
            ctx.route("**/*",route_request)
            page=ctx.new_page()
            page.on("pageerror",lambda error:errors.append(True))
            page.goto(base+"/")
            expect(page.locator("#carbon-request")).to_be_checked()
            expect(page.locator("#texture")).to_be_enabled()
            page.locator("#photo").set_input_files({"name":"synthetic.png","mimeType":"image/png","buffer":body})
            expect(page.locator("#analyze")).to_be_enabled()
            def analyze(mode,reason):
                # Respect 12/min rate limit even during repeated analyses.
                time.sleep(5.3)
                page.locator("#analyze").click()
                expect(page.locator("#carbon-values")).to_be_visible(timeout=30000)
                expect(page.locator("#carbon-mode")).to_contain_text("Texture-enhanced" if mode=="enhanced" else "Image-only")
                with page.expect_download() as info:
                    page.locator("#json").click()
                data=json.loads(Path(info.value.path()).read_text())
                c=data["carbon"]
                assert c["release_id"]==release and c["mode"]==mode and c["fallback_reason"]==reason
                assert c["feature_source"]=="raw_lab" and c["independent_validation"] is False
                assert 0<=c["soc_intervals"]["standard_90"]["lower_pct"]<=c["soc_pct"]<=c["soc_intervals"]["standard_90"]["upper_pct"]<=100
                expect(page.locator("#soc-value")).to_have_text(f"{c['soc_pct']:.2f}%")
                return c
            basic=analyze("basic","texture_not_provided")
            page.locator("#texture").select_option("sandy")
            expect(page.locator("#results")).to_be_hidden()
            enhanced=analyze("enhanced",None)
            page.locator("#gray").check()
            gray=analyze("enhanced",None)
            assert gray==enhanced
            page.locator("#gray").uncheck()
            page.locator("#texture").select_option("other")
            fallback=analyze("basic","texture_low_support")
            assert fallback["soc_pct"]==basic["soc_pct"]
            expect(page.locator("#carbon-fallback")).to_be_visible()
            with page.expect_download() as info:
                page.locator("#csv").click()
            with Path(info.value.path()).open(newline="",encoding="utf-8") as handle:
                rows=list(csv.DictReader(handle))
            assert len(rows)==1 and rows[0]["carbon_mode"]=="basic"
            assert float(rows[0]["soc_pct"])==fallback["soc_pct"] and rows[0]["carbon_release_id"]==release
            page.locator("#carbon-request").uncheck()
            expect(page.locator("#results")).to_be_hidden()
            expect(page.locator("#texture")).to_be_disabled()
            time.sleep(5.3)
            page.locator("#analyze").click()
            expect(page.locator("#results")).to_be_visible()
            expect(page.locator("#carbon-values")).to_be_hidden()
            expect(page.locator("#carbon-status")).to_have_text("Not requested.")
            assert not external and not errors
            ctx.close()
        finally:
            browser.close()


def write_report(out, report):
    (out/"staging-validation.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    lines=["# SoilVision local staging validation","",
           f"Revision: {report['revision']}","",
           f"Result: {report['status']}","",
           "| Check | Status | Detail |","|---|---|---|"]
    for row in report["checks"]:
        lines.append("| "+row["check"]+" | "+row["status"]+" | "+row.get("detail","")+" |")
    lines+=["","Backend benchmark (synthetic, direct container):","",
            "```json",json.dumps(report.get("benchmark"),indent=2),"```","",
            "Local evidence only. No external DNS, public certificate, firewall, production availability or EOSC acceptance claim.",
            "Resource samples are not measured peaks. Python advisory scan does not cover OS/Nginx packages."]
    (out/"staging-validation.md").write_text("\n".join(lines)+"\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--browser",action="store_true")
    p.add_argument("--soc-release",help="Require enabled frozen release; run additional SOC browser acceptance with --browser")
    p.add_argument("--restart",action="store_true")
    p.add_argument("--audit",action="store_true")
    p.add_argument("--requests",type=int,default=12)
    p.add_argument("--concurrency",type=int,default=2)
    args=p.parse_args()
    if not 1<=args.requests<=24 or not 1<=args.concurrency<=4:
        p.error("Use <=24 requests, <=4 concurrent clients")
    state=Path(os.environ["SOILVISION_STAGING_DIR"]).resolve()
    port=int(os.getenv("SOILVISION_STAGING_PORT","8443"))
    if not 1024<=port<=65535:
        p.error("Use unprivileged loopback port")
    base=f"https://127.0.0.1:{port}"
    password=(state/"password").read_text().strip()
    if not password:
        p.error("Missing staging password")
    os.umask(0o077)
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False,mode=0o700)
    report={"revision":command("git","rev-parse","HEAD").strip(),"scope":"localhost staging only","checks":[]}
    def record(name,status,detail=""):
        report["checks"].append({"check":name,"status":status,"detail":detail})
        print(status,name,detail,flush=True)
    def check(name,func):
        try:
            func()
            record(name,"PASS")
            return True
        except Exception as exc:
            # Never log exception text: HTTP headers/credentials may be present.
            record(name,"FAIL",type(exc).__name__)
            return False
    def expect_status(response,expected):
        assert response.status_code==expected, f"HTTP {response.status_code}"
        return response
    auth=("staging",password)
    tls=ssl.create_default_context(cafile=str(state/"ca.crt"))
    body=synthetic_png()
    try:
        ids,evidence=inspect_stack(port)
        report["containers"]=evidence
        record("staging isolation and port bindings","PASS")
        with httpx.Client(verify=tls,trust_env=False,follow_redirects=False,timeout=45) as client:
            def get(path,authorized=True,**kwargs):
                return client.get(base+path,auth=auth if authorized else None,**kwargs)
            def post(path,payload=body,media="image/png",**kwargs):
                return client.post(base+path,auth=auth,content=payload,headers={"Content-Type":media},**kwargs)
            def tls_health():
                r=None
                for _ in range(12):
                    try:
                        r=get("/health")
                        if r.status_code not in (502,503):
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(1)
                assert r is not None
                expect_status(r,200)
                assert r.json()["status"]=="ok"
                report["reference_sha256"]=r.json()["reference_sha256"]
                assert len(report["reference_sha256"])==64
            if not check("TLS CA verification and authenticated health",tls_health):
                raise RuntimeError("Cannot proceed without verified TLS")
            def unauth():
                for path in ("/","/health","/docs","/openapi.json","/api/v1/models","/assets/soilvision.js"):
                    r=expect_status(get(path,False),401)
                    assert r.headers.get("www-authenticate","").startswith("Basic")
                expect_status(client.post(base+"/api/v1/analyze",content=b"invalid",headers={"Content-Type":"image/png"}),401)
            check("edge authentication",unauth)
            check("wrong password rejected",lambda:expect_status(client.get(base+"/",auth=("staging","wrong")),401))
            def headers():
                r=expect_status(get("/"),200)
                assert "SoilVision" in r.text
                assert r.headers["cache-control"]=="no-store"
                assert r.headers["x-content-type-options"]=="nosniff"
                assert r.headers["x-frame-options"]=="DENY"
                assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
            check("root and security headers",headers)
            def spoof():
                expect_status(get("/",False,headers={"X-SoilVision-Proxy-Key":"fake"}),401)
                expect_status(get("/",headers={"X-SoilVision-Proxy-Key":"fake"}),200)
            check("proxy key overwritten; cannot bypass user authentication",spoof)
            def metadata():
                r=expect_status(get("/api/v1/models"),200).json()
                assert r["service_mode"]=="pilot"
                if args.soc_release:
                    assert r["carbon_prediction"]=="experimental" and r["carbon_release_id"]==args.soc_release
                    report["carbon_release_id"]=r["carbon_release_id"]
                else:
                    assert r["carbon_prediction"]=="disabled"
                for path in ("/docs","/openapi.json","/assets/soilvision.css","/assets/soilvision.js"):
                    expect_status(get(path),200)
                expect_status(get("/ops/metrics"),404)
                expect_status(get("/ops/metrics?format=prometheus"),404)
            check("metadata, assets, OpenAPI and hidden metrics",metadata)
            # Refill rate tokens between individual upload checks.
            def paced(path,payload=body,media="image/png"):
                time.sleep(5.3)
                return post(path,payload,media)
            def preview():
                r=expect_status(paced("/api/v1/preview"),200)
                assert r.content.startswith(b"\x89PNG") and r.headers["cache-control"]=="no-store"
            check("oriented PNG preview",preview)
            def raw():
                r=expect_status(paced("/api/v1/analyze?gray=false"),200).json()
                assert len(r["lab"])==3 and r["carbon_proxy"] is None
                assert r["gray_calibration"]=="not_requested"
            check("raw colour analysis",raw)
            def gray():
                r=expect_status(paced("/api/v1/gray-preview?gray_roi=0.08,0.8,0.88,0.88"),200).json()
                assert r["gray_region"]["usable"] and len(r["gray_region"]["patch_rects"])==11
                a=expect_status(paced("/api/v1/analyze?gray=true&gray_roi=0.08,0.8,0.88,0.88"),200).json()
                assert a["gray_calibration"]=="applied" and a["gray_region"]["rect"]==r["gray_region"]["rect"]
            check("manual grey region and patch geometry",gray)
            for name,path,payload,media,code in (
                ("malformed image","/api/v1/analyze",b"invalid","image/png",422),
                ("unsupported media","/api/v1/analyze",b"invalid","text/plain",415),
                ("invalid ROI","/api/v1/analyze?roi=0,0,2,1",body,"image/png",422),
                ("oversized upload","/api/v1/analyze",b"x"*(8*1024*1024+1),"image/png",413),
            ):
                check(name,lambda:expect_status(paced(path,payload,media),code))
            if args.browser:
                time.sleep(26)
                check("Chromium upload, ROI, grey overlay and downloads",lambda:browser_check(base,password,body))
                if args.soc_release:
                    time.sleep(26)
                    check("Chromium SOC opt-in, texture, raw invariance and exports",lambda:carbon_browser_check(base,password,body,args.soc_release))
            else:
                record("Chromium acceptance","NOT_RUN","--browser not selected")
            time.sleep(26)
            def rate():
                def send(i):
                    return post("/api/v1/analyze",b"invalid").status_code
                with ThreadPoolExecutor(max_workers=4) as pool:
                    codes=list(pool.map(send,range(12)))
                report["edge_burst_status_counts"]={str(c):codes.count(c) for c in sorted(set(codes))}
                assert 429 in codes and set(codes)<={422,429,503}
            check("edge burst rate limiting",rate)
            def benchmark():
                source=(ROOT/"scripts/benchmark_soilvision_backend.py").read_text()
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future=pool.submit(command,"docker","exec","-i",ids["soil-colour"],
                                       "python","-",str(args.requests),str(args.concurrency),
                                       timeout=180,input=source)
                    samples=[]
                    for i in range(5):
                        if future.done() and samples:
                            break
                        try:
                            rows=command("docker","stats","--no-stream","--format","{{json .}}",
                                         ids["soil-colour"],ids["nginx"],timeout=15)
                            samples.append([{"cpu":r["CPUPerc"],"memory":r["MemUsage"],"memory_pct":r["MemPerc"]}
                                            for r in map(json.loads,rows.splitlines())])
                        except Exception:
                            samples.append([])
                        if not future.done():
                            time.sleep(.5)
                    report["resource_samples"]=samples
                    report["benchmark"]=json.loads(future.result())
                counts=report["benchmark"]["status_counts"]
                assert counts.get("200",0)>0 and set(counts)<={"200","503"}
                if args.concurrency<=2:
                    assert counts.get("200",0)==args.requests
            check("bounded direct backend benchmark",benchmark)
            if args.restart:
                def restart():
                    command("docker","restart",ids["soil-colour"],timeout=45)
                    for _ in range(30):
                        try:
                            if get("/health").status_code==200:
                                if args.soc_release:
                                    metadata=get("/api/v1/models").json()
                                    if metadata.get("carbon_prediction")!="experimental" or metadata.get("carbon_release_id")!=args.soc_release:
                                        continue
                                return
                        except httpx.HTTPError:
                            pass
                        time.sleep(2)
                    raise RuntimeError("Backend did not recover")
                check("staging backend restart and HTTPS recovery",restart)
            else:
                record("staging restart","NOT_RUN","--restart not selected")
        def inventory():
            freeze=command("docker","exec",ids["soil-colour"],"python","-m","pip","freeze","--all")
            # Service build uses public pinned/ranged packages, never commit private URLs.
            if any("://" in line or " @ " in line for line in freeze.splitlines()):
                raise ValueError("Non-index dependency; review inventory privately")
            (out/"dependencies.txt").write_text(freeze)
            report["dependencies_sha256"]=hashlib.sha256(freeze.encode()).hexdigest()
            command("docker","exec",ids["soil-colour"],"python","-m","pip","check")
        inventory_ok=check("installed dependency inventory and pip check",inventory)
        if args.audit and inventory_ok:
            try:
                dest=out/"python-advisories.json"
                proc=subprocess.run([sys.executable,"-m","pip_audit","-r",str(out/"dependencies.txt"),
                                     "--no-deps","--disable-pip","--format","json","--output",str(dest)],
                                    cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=180)
                audit=json.loads(dest.read_text())
                deps=audit["dependencies"]
                vulns=sum(len(d.get("vulns",[])) for d in deps)
                skips=sum("skip_reason" in d for d in deps)
                report["python_audit"]={"exit_code":proc.returncode,"vulnerabilities":vulns,"skipped_packages":skips}
                record("Python advisory audit","PASS" if proc.returncode==0 and not vulns and not skips else "REVIEW",
                       f"{vulns} findings; {skips} skipped packages")
            except Exception as exc:
                record("Python advisory audit","NOT_RUN",type(exc).__name__)
        else:
            record("Python advisory audit","NOT_RUN","not selected or inventory unavailable")
    except Exception as exc:
        record("staging setup or execution","FAIL",type(exc).__name__)
    report["status"]="FAIL" if any(r["status"]=="FAIL" for r in report["checks"]) else (
        "PASS_WITH_OPEN_GATES" if any(r["status"]!="PASS" for r in report["checks"]) else "LOCAL_CHECKS_PASSED")
    write_report(out,report)
    print("Evidence:",out/"staging-validation.json")
    return 1 if report["status"]=="FAIL" else 0


if __name__=="__main__":
    raise SystemExit(main())
