#!/usr/bin/env python3
"""Bounded synthetic SOC benchmark, inside the verified staging backend only."""
import concurrent.futures
import json
import math
from pathlib import Path
import statistics
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib

MODES={
    "colour": "gray=false",
    "basic": "carbon=true",
    "enhanced": "carbon=true&texture=sandy",
    "enhanced_gray": "carbon=true&texture=sandy&gray=true&gray_roi=0.08,0.8,0.88,0.88",
    "fallback": "carbon=true&texture=other",
}


def synthetic_png(scale=1):
    if scale not in (1,3,4):
        raise ValueError('Image scale must be 1, 3 or 4')
    def chunk(name,data):
        return struct.pack("!I",len(data))+name+data+struct.pack("!I",zlib.crc32(name+data)&0xffffffff)
    w,h=550*scale,800*scale
    rows=[]
    for y in range(h):
        row=bytearray(bytes([125,90,60])*w)
        if 640*scale<=y<704*scale:
            for i in range(11):
                row[(44*3+i*120)*scale:(44*3+(i+1)*120)*scale]=bytes([20+20*i])*(120*scale)
        rows.append(b"\0"+row)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack("!2I5B",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows)))+chunk(b"IEND",b"")


def valid_result(r,mode,release):
    if not isinstance(r.get("lab"),list) or len(r["lab"])!=3 or r.get("carbon_proxy") is not None:
        return False
    if mode=="colour":
        return "carbon" not in r
    c=r.get("carbon",{})
    expected="enhanced" if mode.startswith("enhanced") else "basic"
    reason={"basic":"texture_not_provided","fallback":"texture_low_support"}.get(mode)
    if (c.get("status")!="experimental" or c.get("release_id")!=release or c.get("mode")!=expected
            or c.get("fallback_reason")!=reason or c.get("feature_source")!="raw_lab"
            or c.get("independent_validation") is not False):
        return False
    if mode=="enhanced_gray" and r.get("gray_calibration")!="applied":
        return False
    v=c.get("soc_pct")
    interval=c.get("soc_intervals",{}).get("standard_90",{})
    lo,hi=interval.get("lower_pct"),interval.get("upper_pct")
    return all(type(x) in (float,int) and math.isfinite(x) for x in (v,lo,hi)) and 0<=lo<=v<=hi<=100


def summarize(results,elapsed):
    counts={}
    for status,mode,seconds in results:
        counts[status]=counts.get(status,0)+1
    lat=sorted(t for status,mode,t in results if status=="200")
    by_mode={}
    for mode in MODES:
        subset=[(s,t) for s,m,t in results if m==mode]
        ok=[t for s,t in subset if s=="200"]
        by_mode[mode]={"offered":len(subset),"succeeded":len(ok),
                       "mean_success_seconds":statistics.mean(ok) if ok else None}
    return {"offered":len(results),"status_counts":counts,"wall_seconds":elapsed,
            "success_per_second":len(lat)/elapsed if elapsed>0 else None,
            "success_mean_seconds":statistics.mean(lat) if lat else None,
            "success_p95_nearest_rank_seconds":lat[math.ceil(.95*len(lat))-1] if lat else None,
            "success_max_seconds":max(lat) if lat else None,"by_mode":by_mode}


def run(n,concurrency,release,scale=1):
    if not 1<=n<=100 or not 1<=concurrency<=50 or n<concurrency:
        raise ValueError("Bounded benchmark: at most 100 requests and 50 threads per round")
    key=Path("/run/soilvision/proxy-key").read_text().strip()
    body=synthetic_png(scale)
    modes=list(MODES)
    def request(i):
        mode=modes[i%len(modes)]
        start=time.monotonic()
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):
                return None
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        req=urllib.request.Request("http://127.0.0.1:8080/api/v1/analyze?"+MODES[mode],
                                   data=body,headers={"Content-Type":"image/png","X-SoilVision-Proxy-Key":key})
        try:
            with opener.open(req,timeout=30) as response:
                r=json.load(response)
                status=str(response.status) if valid_result(r,mode,release) else "invalid_result"
        except urllib.error.HTTPError as exc:
            status=str(exc.code)
        except Exception:
            status="transport_error"
        return status,mode,time.monotonic()-start
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        results=list(pool.map(request,range(n)))
    result=summarize(results,time.monotonic()-start)
    result.update(image_width=550*scale,image_height=800*scale,image_bytes=len(body))
    return result


if __name__=="__main__":
    print(json.dumps(run(int(sys.argv[1]),int(sys.argv[2]),sys.argv[3],int(sys.argv[4]) if len(sys.argv)>4 else 1),allow_nan=False))
