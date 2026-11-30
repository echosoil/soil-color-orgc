import importlib.util
from io import BytesIO
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]


def module(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/"scripts"/(name+".py"))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_synthetic_fixture():
    png=module("benchmark_soilvision_backend").synthetic_png()
    with Image.open(BytesIO(png)) as image:
        assert image.size==(550,800)
        assert image.getpixel((100,660))==(40,40,40)
        assert image.getpixel((470,660))==(220,220,220)


@pytest.mark.skipif(not shutil.which("openssl"),reason="OpenSSL unavailable")
def test_staging_init(tmp_path):
    init=module("init_soilvision_staging")
    path=init.initialize(tmp_path/"state")
    assert re.fullmatch("[0-9a-f]{64}",(path/"proxy-key").read_text().strip())
    assert (path/"htpasswd").read_text().startswith("staging:$apr1$")
    assert (path/"proxy-key").read_text().strip() in (path/"proxy.inc").read_text()
    assert (path/"password").stat().st_mode&0o777==0o600
    assert (path.stat().st_mode&0o777)==0o700
    subprocess.run(["openssl","verify","-CAfile",str(path/"ca.crt"),
                    "-verify_ip","127.0.0.1",str(path/"server.crt")],check=True)
    with pytest.raises(FileExistsError):
        init.initialize(path)
