#!/usr/bin/env python3
"""Generate disposable staging credentials and a private local CA. Never prints secrets."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess


def initialize(state):
    state = Path(state).expanduser().resolve()
    os.umask(0o077)
    state.mkdir(mode=0o700, parents=True, exist_ok=False)

    def run(*args, input=None):
        # No password/key on the command line; do not emit openssl output.
        return subprocess.run(["openssl", *args], cwd=state, input=input,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              check=True, timeout=30).stdout

    password = secrets.token_urlsafe(24)
    key = secrets.token_hex(32)
    (state/"password").write_text(password+"\n")
    (state/"proxy-key").write_text(key+"\n")
    hashed = run("passwd","-apr1","-stdin",input=(password+"\n").encode()).decode().strip()
    (state/"htpasswd").write_text("staging:"+hashed+"\n")
    # Use existing reviewed production include with only the placeholder replaced.
    template = Path(__file__).resolve().parents[1]/"deploy/nginx/soilvision-proxy.inc.example"
    (state/"proxy.inc").write_text(template.read_text().replace("REPLACE_WITH_64_HEX_KEY",key))
    run("req","-x509","-newkey","rsa:2048","-nodes","-days","30","-sha256",
        "-subj","/CN=SoilVision disposable local staging CA",
        "-addext","basicConstraints=critical,CA:TRUE",
        "-addext","keyUsage=critical,keyCertSign,cRLSign",
        "-keyout","ca.key","-out","ca.crt")
    run("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN=localhost",
        "-keyout","server.key","-out","server.csr")
    (state/"server.ext").write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n")
    run("x509","-req","-in","server.csr","-CA","ca.crt","-CAkey","ca.key",
        "-CAcreateserial","-days","14","-sha256","-extfile","server.ext","-out","server.crt")
    run("verify","-CAfile","ca.crt","-verify_hostname","localhost","server.crt")
    run("verify","-CAfile","ca.crt","-verify_ip","127.0.0.1","server.crt")
    (state/"synthetic-reference.csv").write_text("h,V,C,X_D65,Y_D65,Z_D65\n10YR,3,4,0.15,0.14,0.07\n")
    # Individual bind mounts must be readable by the relevant container UID.
    # The containing host directory stays private; CA/private TLS key/password stay 0600.
    for name in ("proxy-key","htpasswd","proxy.inc","server.crt","ca.crt","synthetic-reference.csv"):
        (state/name).chmod(0o444)
    return state


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state-dir",type=Path,default=Path.home()/".soilvision-staging")
    args=p.parse_args()
    try:
        state=initialize(args.state_dir)
    except FileExistsError:
        p.error("State directory exists. Reuse existing files or select a new directory; never overwrite secrets.")
    except subprocess.CalledProcessError as exc:
        p.error("OpenSSL initialization failed; inspect local prerequisites and use a new state directory")
    print("Staging state initialized:",state)
    print("Username: staging; password stored in private password file.")
    print("Certificate valid for localhost and 127.0.0.1; expires in 14 days.")


if __name__=="__main__":
    main()
