import importlib.util
from pathlib import Path
import zipfile

import pytest

spec=importlib.util.spec_from_file_location("release_builder",Path(__file__).resolve().parents[1]/"scripts/build_soilvision_release.py")
builder=importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def test_pins():
    assert builder.parse_versions("Foo_bar==1.2\nOther==2.0") == {"foo-bar":"1.2","other":"2.0"}
    for bad in ("foo @ https://example.org/foo.whl","foo>=2","foo==1\nFOO==2",""):
        with pytest.raises(ValueError):
            builder.parse_versions(bad)


def test_wheel_lock(tmp_path):
    p=tmp_path/"foo_bar-1.2-py3-none-any.whl"
    with zipfile.ZipFile(p,"w") as w:
        w.writestr("foo_bar-1.2.dist-info/METADATA","Name: Foo_bar\nVersion: 1.2\n")
    lock,inventory=builder.lock_wheels(tmp_path,{"foo-bar":"1.2"})
    assert lock=="foo-bar==1.2 --hash=sha256:"+builder.sha(p)+"\n"
    assert inventory["foo-bar"]["filename"]==p.name
    with pytest.raises(ValueError):
        builder.lock_wheels(tmp_path,{"foo-bar":"2.0"})
    with pytest.raises(ValueError):
        builder.lock_wheels(tmp_path,{"foo-bar":"1.2","missing":"1"})
