import numpy as np
from PIL import Image
import pytest

from soil_color_orgc import offline_recovery as recovery
from soil_color_orgc.service_image import decode_image, ImageRejected, MAX_BYTES
from soil_color_orgc.image_processing import ensure_portrait_orientation, downscale_max_side


def test_lossless_service_equivalent_derivative(tmp_path):
    p=tmp_path/"landscape.png"
    pixels=np.random.default_rng(42).integers(0,256,(900,1200,3),dtype=np.uint8)
    Image.fromarray(pixels).save(p)
    before=p.read_bytes()
    png,meta=recovery.derivative(p)
    direct,_=decode_image(before,"image/png")
    result,_=decode_image(png,"image/png")
    assert np.array_equal(result,downscale_max_side(ensure_portrait_orientation(direct),800))
    assert meta["derived_height"]==800
    assert p.read_bytes()==before


def test_public_limit_unchanged():
    with pytest.raises(ImageRejected,match="invalid_image_size"):
        decode_image(b"x"*(MAX_BYTES+1),"image/jpeg")


def test_offline_size_cap(tmp_path,monkeypatch):
    p=tmp_path/"image.png"
    Image.new("RGB",(64,64)).save(p)
    monkeypatch.setattr(recovery,"OFFLINE_BYTES",10)
    with pytest.raises(ImageRejected,match="invalid_image_size"):
        recovery.derivative(p)


def test_control_gate_requires_controls(tmp_path):
    out=tmp_path/"out"
    records,summary,_=recovery.recover([],None,out)
    assert records is None and not summary["control_gate_passed"]
