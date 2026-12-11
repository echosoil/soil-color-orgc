#!/usr/bin/env python3
"""Build a platform-specific locked candidate from a reviewed local image.

No model files, sample data or secrets are part of the context. Building a
candidate is not approval; re-run staging tests and scan the resulting image.
"""
import argparse
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
BASE=re.compile(r"(?:docker\.io/library/|library/)?python(?::[a-zA-Z0-9._-]+)?@sha256:[0-9a-f]{64}")
IMAGE_ID=re.compile(r"sha256:[0-9a-f]{64}")
PIN=re.compile(r"([a-zA-Z0-9][a-zA-Z0-9_.-]*)==([a-zA-Z0-9][a-zA-Z0-9.+!_-]*)")


def run(*args,timeout=300):
    return subprocess.check_output(args,cwd=ROOT,timeout=timeout,text=True).strip()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def normalize(name):
    return re.sub(r"[-_.]+","-",name).lower()


def parse_versions(raw):
    result={}
    for line in raw.splitlines():
        m=PIN.fullmatch(line.strip())
        if not m:
            raise ValueError("Non-index or unpinned dependency; review privately")
        name,version=m.groups()
        key=normalize(name)
        if key in result:
            raise ValueError("Duplicate dependency")
        result[key]=version
    if not result:
        raise ValueError("Empty dependency inventory")
    return result


def lock_wheels(directory,versions):
    found={}
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.suffix!=".whl":
            raise ValueError("Only binary wheels are permitted")
        with zipfile.ZipFile(path) as wheel:
            members=[n for n in wheel.namelist() if n.endswith(".dist-info/METADATA")]
            if len(members)!=1:
                raise ValueError("Invalid wheel metadata")
            metadata=BytesParser().parsebytes(wheel.read(members[0]))
        name=normalize(metadata["Name"])
        version=metadata["Version"]
        if name not in versions or versions[name]!=version or name in found:
            raise ValueError("Wheel does not match exact dependency inventory")
        found[name]={"filename":path.name,"version":version,"sha256":sha(path)}
    if set(found)!=set(versions):
        raise ValueError("Incomplete wheelhouse")
    lock="".join(f"{name}=={v['version']} --hash=sha256:{v['sha256']}\n" for name,v in sorted(found.items()))
    return lock,found


def inspect(image):
    return json.loads(run("docker","image","inspect",image))[0]


def python_version(image):
    return run("docker","run","--rm","--network","none","--entrypoint","python",image,
               "-c","import platform; print(platform.python_version())")


def inventory(image):
    return parse_versions(run("docker","run","--rm","--network","none","--entrypoint","python",
                              image,"-m","pip","freeze"))


def source_context(context):
    # Copy tracked source from Git, not arbitrary local files or the full repo.
    paths=run("git","ls-files","src/soil_color_orgc").splitlines()
    for path in paths:
        p=Path(path)
        if p.suffix not in {".py",".html",".css",".js"}:
            raise ValueError("Unexpected tracked service source type")
        target=context/p
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(subprocess.check_output(["git","show","HEAD:"+path],cwd=ROOT))
    shutil.copyfile(ROOT/"Dockerfile.release",context/"Dockerfile")


def reuse_wheels(previous, wheels, versions, base_id, platform):
    """Reuse only an exact, manifest-verified binary wheelhouse."""
    manifest=json.loads((previous/"release-manifest.json").read_text())
    context=previous/"context"
    if manifest["base_image_id"]!=base_id or manifest["platform"]!=platform:
        raise ValueError("Previous wheelhouse base/platform mismatch")
    old_lock=context/"requirements.lock"
    if sha(old_lock)!=manifest["requirements_lock_sha256"]:
        raise ValueError("Previous lock digest mismatch")
    lock,entries=lock_wheels(context/"wheels",versions)
    if entries!=manifest["wheels"] or lock!=old_lock.read_text():
        raise ValueError("Previous wheelhouse digest/inventory mismatch")
    for entry in entries.values():
        shutil.copyfile(context/"wheels"/entry["filename"],wheels/entry["filename"])
    # Verify the copied bytes too.
    if lock_wheels(wheels,versions)!=(lock,entries):
        raise ValueError("Copied wheelhouse mismatch")


def runtime_smoke(image):
    code=(
        "import os; from pathlib import Path; "
        "from soil_color_orgc import service_api; "
        "assert os.getuid()==10001 and os.getgid()==10001; "
        "root=Path(service_api.__file__).parent; "
        "paths=[p for p in root.rglob('*') if p.is_file()]; "
        "assert paths and all(os.access(p,os.R_OK) and not os.access(p,os.W_OK) for p in paths); "
        "assert not os.access(root,os.W_OK); "
        "assert all((root/'web'/n).read_bytes() for n in ('index.html','soilvision.css','soilvision.js')); "
        "print('runtime_smoke_passed')"
    )
    result=run("docker","run","--rm","--network","none","--user","10001:10001",
               "--cap-drop","ALL","--security-opt","no-new-privileges",
               "--read-only","--tmpfs","/tmp:size=64m,mode=1777","--entrypoint","python",
               image,"-c",code)
    if result.splitlines()[-1:]!=["runtime_smoke_passed"]:
        raise ValueError("Non-root runtime smoke failed")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tested-image",required=True,help="Exact local image ID, sha256:...")
    p.add_argument("--base-image",required=True,help="Approved local Python image pinned to registry digest")
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--reuse-release",type=Path,help="Reuse a previous manifest-verified wheelhouse without PyPI downloads")
    p.add_argument("--ack-candidate-not-approved",required=True,choices=["yes"])
    args=p.parse_args()
    if not IMAGE_ID.fullmatch(args.tested_image) or not BASE.fullmatch(args.base_image):
        p.error("Pin tested image ID and Python base repository digest")
    if run("git","status","--porcelain","--untracked-files=no"):
        p.error("Use a clean tracked checkout")
    tested=inspect(args.tested_image); base=inspect(args.base_image)
    if tested["Id"]!=args.tested_image:
        raise ValueError("Tested image identity mismatch")
    platform=tested["Os"]+"/"+tested["Architecture"]
    if platform!=base["Os"]+"/"+base["Architecture"] or not platform.startswith("linux/"):
        raise ValueError("Base and tested image platform mismatch")
    old_python=python_version(args.tested_image); new_python=python_version(args.base_image)
    if old_python.split(".")[:2]!=new_python.split(".")[:2] or not new_python.startswith("3.12."):
        raise ValueError("Python major/minor mismatch; use reviewed Python 3.12 base")
    versions=inventory(args.tested_image)
    revision=run("git","rev-parse","HEAD")
    out=args.out.resolve()
    os.umask(0o077)
    out.mkdir(parents=True,exist_ok=False)
    context=out/"context"; context.mkdir()
    wheels=context/"wheels"; wheels.mkdir()
    source_context(context)
    pins=out/"versions.txt"
    pins.write_text("".join(f"{k}=={v}\n" for k,v in sorted(versions.items())),encoding="utf-8")
    # Use the tested image to resolve platform-compatible binary wheels.
    # Host-owned writable output only; no source tree, models or credentials.
    if args.reuse_release:
        reuse_wheels(args.reuse_release.resolve(),wheels,versions,base["Id"],platform)
    else:
        subprocess.run(["docker","run","--rm","--user",f"{os.getuid()}:{os.getgid()}",
                        "--mount",f"type=bind,source={pins},target=/versions.txt,readonly",
                        "--mount",f"type=bind,source={wheels},target=/wheels",
                        "--entrypoint","python",args.tested_image,"-m","pip","--isolated","download",
                        "--no-cache-dir","--index-url","https://pypi.org/simple","--only-binary=:all:",
                        "--no-deps","-r","/versions.txt","--dest","/wheels"],check=True,timeout=900)
    lock,wheel_inventory=lock_wheels(wheels,versions)
    lock_path=context/"requirements.lock"; lock_path.write_text(lock,encoding="utf-8")
    tag="soilvision:release-"+revision[:12]+"-"+sha(lock_path)[:12]
    subprocess.run(["docker","build","--network=none","--pull=false","--platform",platform,
                    "--build-arg","BASE_IMAGE="+args.base_image,
                    "--build-arg","SOURCE_REVISION="+revision,"-t",tag,str(context)],
                   check=True,timeout=1200)
    candidate=inspect(tag)
    if inventory(candidate["Id"])!=versions or python_version(candidate["Id"])!=new_python:
        raise ValueError("Rebuilt dependency or Python inventory differs")
    run("docker","run","--rm","--network","none","--entrypoint","python",candidate["Id"],"-m","pip","check")
    runtime_smoke(candidate["Id"])
    manifest={"nonroot_runtime_smoke_passed":True,"status":"candidate_built_not_approved","source_revision":revision,
              "tested_image_id":tested["Id"],"tested_python":old_python,
              "base_image":args.base_image,"base_image_id":base["Id"],"python":new_python,
              "platform":platform,"image_tag":tag,"image_id":candidate["Id"],
              "requirements_lock_sha256":sha(lock_path),"dockerfile_sha256":sha(context/"Dockerfile"),
              "source_sha256":{str(v.relative_to(context)):sha(v) for v in sorted((context/"src").rglob("*")) if v.is_file()},
              "wheels":wheel_inventory,"dependency_inventory_matches":True,
              "staging_acceptance":False,"security_scan":False,"eosc_acceptance":False}
    (out/"release-manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print("Candidate:",tag)
    print("Image ID:",candidate["Id"])
    print("Evidence:",out/"release-manifest.json")


if __name__=="__main__":
    main()
