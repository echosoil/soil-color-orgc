import pytest
from soil_color_orgc.carbon_units import to_soc_pct,to_som_pct

def test_conversion():
    assert to_soc_pct(3.448,"SOM")==pytest.approx(2)
    assert to_soc_pct(4,"SOM",2)==2
    assert to_soc_pct(3,"SOC")==3
    assert to_som_pct(2)==pytest.approx(3.448)
    assert to_som_pct(70) is None

@pytest.mark.parametrize("factor",[0,float("nan"),float("inf")])
def test_bad_factor(factor):
    with pytest.raises(ValueError):
        to_soc_pct(3,"SOM",factor)
