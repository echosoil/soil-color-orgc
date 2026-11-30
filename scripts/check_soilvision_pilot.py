#!/usr/bin/env python3
"""Bounded loopback pilot smoke check with synthetic image; never print proxy key."""
import argparse
import json
from pathlib import Path
import re
import struct
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import zlib


def png():
    def chunk(name,data):
        return struct.pack("!I",len(data))+name+data+struct.pack("!I",zlib.crc32(name+data)&0xffffffff)
    w,h=300,400
    raw=(b"\x00"+bytes([125,90,60])*w)*h
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack("!2I5B",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",default="http://127.0.0.1:8086")
    p.add_argument("--key-file",required=True,type=Path)
    args=p.parse_args()
    u=urlsplit(args.base)
    if u.scheme!="http" or u.hostname!="127.0.0.1" or u.username or u.password or u.query or u.fragment or u.path not in ("","/"):
        p.error("Use a literal loopback HTTP URL, never a public host")
    key=args.key_file.read_text().strip()
    if not re.fullmatch("[0-9a-f]{64}",key):
        p.error("Invalid key")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**kw):
            return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def check(path,expected,auth=False,body=None,media="image/png"):
        headers={"X-SoilVision-Proxy-Key":key} if auth else {}
        if body is not None:
            headers["Content-Type"]=media
        request=urllib.request.Request(args.base.rstrip("/")+path,data=body,headers=headers)
        try:
            response=opener.open(request,timeout=30)
        except urllib.error.HTTPError as e:
            response=e
        with response:
            status=response.status
            content=response.read(4*1024*1024)
            assert status==expected,f"{path}: expected {expected}, got {status}"
            assert response.headers.get("Cache-Control")=="no-store",path
        print("PASS",path,expected)
        return content
    assert json.loads(check("/health",200))=={"status":"ok"}
    for path in ("/","/docs","/openapi.json","/api/v1/models","/ops/metrics","/assets/soilvision.js"):
        check(path,403)
    for path in ("/api/v1/analyze","/api/v1/preview","/api/v1/gray-preview"):
        check(path,403,body=b"bad")
    assert b"SoilVision" in check("/",200,True)
    assert json.loads(check("/api/v1/models",200,True))["carbon_prediction"]=="disabled"
    assert check("/api/v1/preview",200,True,png()).startswith(b"\x89PNG")
    r=json.loads(check("/api/v1/analyze",200,True,png()))
    assert r["lab"] is not None and r["carbon_proxy"] is None
    check("/api/v1/analyze",422,True,b"invalid")
    check("/api/v1/analyze",415,True,b"invalid","text/plain")
    metrics=json.loads(check("/ops/metrics",200,True))
    assert metrics["scope"]=="single_process_since_start"
    print("Restricted local pilot smoke passed; not a public deployment check.")


if __name__=="__main__":
    main()
