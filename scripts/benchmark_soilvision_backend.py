#!/usr/bin/env python3
"""Run INSIDE the isolated staging container, never against a public endpoint."""
import concurrent.futures
import json
from pathlib import Path
import statistics
import struct
import sys
import time
import urllib.error
import urllib.request
import zlib


def synthetic_png():
    def chunk(name,data):
        return struct.pack("!I",len(data))+name+data+struct.pack("!I",zlib.crc32(name+data)&0xffffffff)
    w,h=550,800
    rows=[]
    for y in range(h):
        row=bytearray(bytes([125,90,60])*w)
        if 640<=y<704:
            for i in range(11):
                row[44*3+i*120:44*3+(i+1)*120]=bytes([20+20*i])*120
        rows.append(b"\0"+row)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack("!2I5B",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows)))+chunk(b"IEND",b"")


def run(n, concurrency):
    if not 1<=n<=24 or not 1<=concurrency<=4:
        raise ValueError("Bounded staging benchmark: <=24 requests and <=4 clients")
    key=Path("/run/soilvision/proxy-key").read_text().strip()
    body=synthetic_png()
    def request(_):
        start=time.monotonic()
        # No proxy or redirects, fixed loopback inside the backend container.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):
                return None
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        req=urllib.request.Request("http://127.0.0.1:8080/api/v1/analyze?gray=true&gray_roi=0.08,0.8,0.88,0.88",
                                   data=body,headers={"Content-Type":"image/png","X-SoilVision-Proxy-Key":key})
        try:
            with opener.open(req,timeout=45) as response:
                r=json.load(response)
                status=response.status if r.get("lab") is not None and r.get("carbon_proxy") is None and r.get("gray_calibration")=="applied" else "invalid_result"
        except urllib.error.HTTPError as exc:
            status=exc.code
        except Exception:
            status="transport_error"
        return str(status),time.monotonic()-start
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        results=list(pool.map(request,range(n)))
    elapsed=time.monotonic()-start
    lat=sorted(t for status,t in results if status=="200")
    counts={s:sum(status==s for status,_ in results) for s,_ in results}
    return {"requests":n,"concurrency":concurrency,"status_counts":counts,
            "wall_seconds":elapsed,"success_per_second":len(lat)/elapsed,
            "success_mean_seconds":statistics.mean(lat) if lat else None,
            "success_p95_nearest_rank_seconds":lat[max(0,(95*len(lat)+99)//100-1)] if lat else None,
            "success_max_seconds":max(lat) if lat else None,
            "scope":"synthetic direct backend only; no proxy rate limit; not an SLA"}


if __name__=="__main__":
    print(json.dumps(run(int(sys.argv[1]),int(sys.argv[2]))))
