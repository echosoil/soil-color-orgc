import pandas as pd
import pytest

from soil_color_orgc.citizen_benchmark import citizen_values,compare_common


def test_citizen_conflicts_not_resolved():
    lab=pd.DataFrame({"ID":["ABCD","ABCD-1234"],"orgC_lab":[2.,2.],"orgC_CS":[3.,4.],
                      "_lab_source_file":["a.xlsx","b.xlsx"],"_lab_source_sheet":["Sheet1","Sheet1"],"_lab_row_order":[0,0]})
    p=[{"sample_id":"ABCD-1234","all_lab_records":[{"source_file":name,"source_sheet":"Sheet1",
        "row_ordinal_after_blank_row_removal":1,"id":ident,"orgC_lab":2.}
        for name,ident in [("a.xlsx","ABCD"),("b.xlsx","ABCD-1234")]]}]
    assert citizen_values(p,lab)["ABCD-1234"]["status"]=="conflicting_citizen_estimates"
    lab.loc[1,"orgC_CS"]=3.
    assert citizen_values(p,lab)["ABCD-1234"]["value"]==3.


def test_shared_cohort_and_heuristic():
    records=[]; predictions=[]; citizens={}
    for i in range(3):
        ident=str(i)
        records.append({"sample_id":ident,"group_id":ident,"orgC_lab":float(i+1),
                        "image_source":"with_gray","raw":{"lab":[50.,10.,20.],"warnings":[],"munsell":"10YR 4/4"}})
        predictions.append({"sample_id":ident,"group_id":ident,"fold":i+1,"orgC_lab":float(i+1),
                            "raw_polynomial_ridge":float(i+1),"raw_log_polynomial_ridge":float(i+1)})
        citizens[ident]={"status":"eligible" if i<2 else "missing_citizen_estimate","value":4. if i<2 else None}
    s,rows=compare_common(records,predictions,citizens,citizen_quantity="SOC")
    assert s["common_n"]==2
    assert s["models"]["raw_polynomial_ridge"]["mae_pct_points"]==0
    assert s["models"]["raw_polynomial_ridge"]["wins_vs_citizen"]==2
    assert s["heuristic_methods"]=={"munsell":2}
    with pytest.raises(ValueError,match="cohort"):
        compare_common(records,predictions[:-1],citizens,citizen_quantity="SOC")

    som,rows=compare_common(records,predictions,citizens,citizen_quantity="SOM")
    assert rows[0]["citizen_reported_pct"]==4.
    assert rows[0]["citizen_soc_pct"]==pytest.approx(4/1.724)
    assert [s["som_to_soc_divisor"] for s in som["sensitivity"]]==[1.724,2.0]
    assert all(s["n"]==2 for s in som["sensitivity"])
    assert som["sensitivity"][1]["models"]["citizen"]["mae_pct_points"]==pytest.approx(.5)
    assert all(s["models"]["raw_polynomial_ridge"]["mae_pct_points"]==0 for s in som["sensitivity"])
    assert s["primary_som_to_soc_divisor"]==1.0
