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


def test_reuse_verified_wheels(tmp_path):
    import json
    previous=tmp_path/"previous"
    context=previous/"context"
    wheels=context/"wheels"
    wheels.mkdir(parents=True)
    p=wheels/"foo-1.2-py3-none-any.whl"
    with zipfile.ZipFile(p,"w") as w:
        w.writestr("foo-1.2.dist-info/METADATA","Name: foo\nVersion: 1.2\n")
    versions={"foo":"1.2"}
    lock,entries=builder.lock_wheels(wheels,versions)
    lock_path=context/"requirements.lock"
    lock_path.write_text(lock)
    (previous/"release-manifest.json").write_text(json.dumps({
        "base_image_id":"base","platform":"linux/amd64",
        "requirements_lock_sha256":builder.sha(lock_path),"wheels":entries}))
    dest=tmp_path/"dest"
    dest.mkdir()
    builder.reuse_wheels(previous,dest,versions,"base","linux/amd64")
    assert builder.lock_wheels(dest,versions)==(lock,entries)
    with pytest.raises(ValueError):
        builder.reuse_wheels(previous,dest,versions,"different","linux/amd64")
    with zipfile.ZipFile(p,"a") as w:
        w.writestr("tampered.txt","changed")
    with pytest.raises(ValueError):
        builder.reuse_wheels(previous,dest,versions,"base","linux/amd64")


def test_runtime_smoke_command(monkeypatch):
    calls=[]
    def fake(*args,**kwargs):
        calls.append(args)
        return "runtime_smoke_passed"
    monkeypatch.setattr(builder,"run",fake)
    builder.runtime_smoke("candidate")
    assert "10001:10001" in calls[0]
    assert "--read-only" in calls[0]
    assert "soil_color_orgc" in calls[0][-1]
    monkeypatch.setattr(builder,"run",lambda *a,**kw:"unexpected")
    with pytest.raises(ValueError):
        builder.runtime_smoke("candidate")


def test_base_digest_forms():
    digest="a"*64
    for name in ("python","python:3.12-slim","docker.io/library/python","library/python"):
        assert builder.BASE.fullmatch(name+"@sha256:"+digest)
    assert not builder.BASE.fullmatch("other/python@sha256:"+digest)
