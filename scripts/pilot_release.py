"""Verify staging evidence and switch only the existing loopback SOC pilot."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ["docker", "compose", "-p", "soilvision-pilot", "-f",
           "docker-compose.pilot.yml", "-f", "docker-compose.soc.yml"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args, **kwargs):
    return subprocess.check_output(args, cwd=ROOT, text=True, timeout=300, **kwargs).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(report, scale, manifest, fingerprint, reference, release):
    require(report["status"] == "LOCAL_CHECKS_PASSED_WITH_OPEN_GATES"
            and report["image_scale"] == scale
            and report["release_manifest_sha256"] == fingerprint
            and report["revision"] == manifest["source_revision"]
            and report["containers"]["soil-colour"]["image_id"] == manifest["image_id"]
            and report["reference_sha256"] == reference
            and report["carbon_release_id"] == release, "Evidence identity mismatch")
    checks = {c["check"]: c["status"] for c in report["checks"]}
    required = ["authenticated expected model release", "installed dependency consistency",
                "anonymous rejected and private metrics hidden"]
    if scale == 1:
        required += ["queue drains within bounds", "expected bounded queue policy",
                     "restart and exact model release recovery", "Python advisory audit"]
    require(all(checks.get(k) == "PASS" for k in required)
            and all(c["status"] not in ("FAIL", "REVIEW") for c in report["checks"]),
            "Incomplete checks or findings")
    expected = [1, 2, 4, 8] + ([16] if scale == 1 else [])
    require([r["concurrency"] for r in report["rounds"]] == expected, "Missing rounds")
    for row in report["rounds"]:
        c, counts = row["concurrency"], row["status_counts"]
        total = max(20, 2*c)
        require(row["offered"] == total and sum(counts.values()) == total
                and set(counts) <= {"200", "503"} and counts.get("200", 0) > 0
                and all(isinstance(n, int) and n >= 0 for n in counts.values())
                and (c > (8 if scale == 1 else 2) or counts["200"] == total),
                "Capacity check failed")


def verify(path, evidence):
    manifest = json.loads(path.read_bytes())
    context = path.parent / "context"
    require(manifest["source_revision"] == run("git", "rev-parse", "HEAD")
            and not run("git", "status", "--porcelain", "--untracked-files=no")
            and manifest["nonroot_runtime_smoke_passed"] and manifest["dependency_inventory_matches"],
            "Use the clean tested checkout")
    files = run("git", "ls-files", "src/soil_color_orgc").splitlines()
    require(files and {f: digest(ROOT/f) for f in files} == manifest["source_sha256"]
            and digest(ROOT/"Dockerfile.release") == manifest["dockerfile_sha256"]
            and digest(context/"requirements.lock") == manifest["requirements_lock_sha256"],
            "Source, Dockerfile or lock mismatch")
    for entry in manifest["wheels"].values():
        require(digest(context/"wheels"/entry["filename"]) == entry["sha256"], "Wheel mismatch")
    for kind, scale in (("small", 1), ("large", 4)):
        report = json.loads((evidence/kind/"operations-summary.json").read_bytes())
        validate(report, scale, manifest, digest(path), digest(Path(os.environ["SOIL_COLOUR_REFERENCE"])),
                 os.environ["SOILVISION_SOC_RELEASE_ID"])
    return manifest


def current():
    cid = run("docker", "ps", "-q", "--filter", "label=com.docker.compose.project=soilvision-pilot",
              "--filter", "label=com.docker.compose.service=soil-colour")
    require(len(cid.splitlines()) == 1, "Expected one running pilot")
    info = json.loads(run("docker", "inspect", cid))[0]
    require(info["State"]["Health"]["Status"] == "healthy", "Pilot unhealthy")
    return info


def preflight(old, tag):
    config = json.loads(run(*COMPOSE, "config", "--format", "json",
                            env=dict(os.environ, SOILVISION_IMAGE=tag)))["services"]["soil-colour"]
    ports = config["ports"]
    require(len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1"
            and old["HostConfig"]["PortBindings"] == {"8080/tcp": [
                {"HostIp": "127.0.0.1", "HostPort": str(ports[0]["published"])}]},
            "Loopback port mismatch")
    mounts = {m["Destination"]: m["Source"] for m in old["Mounts"] if m["Type"] == "bind" and not m["RW"]}
    require(mounts == {v["target"]: v["source"] for v in config["volumes"]}, "Pilot mounts differ")
    env = dict(item.split("=", 1) for item in old["Config"]["Env"])
    require(all(env.get(k) == v for k, v in config["environment"].items()), "Pilot settings differ")
    for kind in ("BASIC", "ENHANCED"):
        prefix = "SOILVISION_SOC_" + kind
        require(digest(Path(os.environ[prefix+"_FILE"])) == env[prefix+"_SHA256"], "SOC pin mismatch")


def switch(tag, image):
    require(run("docker", "image", "inspect", "--format", "{{.Id}}", tag) == image, "Image moved")
    run(*COMPOSE, "up", "-d", "--wait", "--wait-timeout", "120", "--no-build",
        "--pull", "never", "soil-colour", env=dict(os.environ, SOILVISION_IMAGE=tag))
    info = current()
    require(info["Image"] == image, "Unexpected running image")
    code = """import json, urllib.request, pathlib
key = pathlib.Path('/run/soilvision/proxy-key').read_text().strip()
req = urllib.request.Request('http://127.0.0.1:8080/api/v1/models', headers={'X-SoilVision-Proxy-Key':key})
print(urllib.request.urlopen(req,timeout=10).read().decode())"""
    meta = json.loads(run("docker", "exec", info["Id"], "python", "-c", code))
    require(meta.get("carbon_release_id") == os.environ["SOILVISION_SOC_RELEASE_ID"]
            and meta["carbon_prediction"] == "experimental"
            and meta["reference_sha256"] == digest(Path(os.environ["SOIL_COLOUR_REFERENCE"])),
            "Model or reference mismatch")


def promote(tag, image, old_image):
    rollback = "soilvision:rollback-" + uuid.uuid4().hex
    run("docker", "tag", old_image, rollback)
    print("Rollback tag:", rollback, flush=True)
    try:
        switch(tag, image)
    except (Exception, KeyboardInterrupt):
        print("Pilot switch failed. Restoring previous image.", file=sys.stderr)
        switch(rollback, old_image)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--apply-reviewed-pilot", action="store_true")
    args = parser.parse_args()
    m = verify(args.manifest, args.evidence)
    old = current()
    preflight(old, m["image_tag"])
    require(run("docker", "image", "inspect", "--format", "{{.Id}}", m["image_tag"]) == m["image_id"],
            "Candidate image mismatch")
    if args.apply_reviewed_pilot:
        promote(m["image_tag"], m["image_id"], old["Image"])
        print("Pilot verified. Persist the reviewed tag in the pilot profile:", m["image_tag"])
    else:
        print("Preflight passed. No changes made.")


if __name__ == "__main__":
    main()
