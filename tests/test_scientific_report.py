import json
import pytest

from soil_color_orgc.scientific_report import FILES, STATUS, read_summary, validate, table, bars, pct


def evidence():
    data={k:{} for k in FILES}
    hashes={k:"digest-"+k for k in FILES}
    for k,v in STATUS.items():
        data[k]["status"]=v
    a,r,f,m,c,h,u,d,b,e=(data[k] for k in FILES)
    a["lab_sources"]=[{"file":"lab.xlsx","sha256":"workbook"}]
    r["audit_sha256"]="audit-private"
    f.update(features_sha256="features-private",resolution_provenance_sha256="resolution-private",
             resolution_summary_sha256=hashes["resolution"],resolution_audit_sha256="audit-private",
             reference_sha256="reference",method_version="soil-colour-v2-preview",
             cohorts={"all_raw":{"n":100},"paired":{"n":80}},recovery={"control_gate_passed":True})
    for k in ("models","citizen","hybrid","uncertainty","descriptors","ablation","extended"):
        data[k]["features_sha256"]="features-private"
    m.update(predictions_sha256="model-private",all_raw={"n":100,"status":"exploratory_nested_cv_completed"},
             paired={"n":80,"status":"exploratory_nested_cv_completed"})
    for k in ("citizen","hybrid","uncertainty","ablation","extended"):
        data[k].update(model_summary_sha256=hashes["models"])
        data[k]["predictions_sha256" if k=="citizen" else "prior_predictions_sha256"]="model-private"
    for k in ("uncertainty","descriptors","ablation","extended"):
        data[k]["feature_summary_sha256"]=hashes["features"]
    for k in ("citizen","hybrid","descriptors","ablation","extended"):
        data[k]["resolution_provenance_sha256"]="resolution-private"
    d["resolution_summary_sha256"]=hashes["resolution"]
    for k in ("citizen","hybrid"):
        data[k].update(audit_summary_sha256=hashes["audit"],lab_sources={"lab.xlsx":"workbook"},
                       citizen_input_quantity="SOM",primary_som_to_soc_divisor=1.724,sensitivity_factors=[1.724,2.0])
    c.update(raw_oof_n=100,common_n=90)
    h.update(n=90,citizen_summary_sha256=hashes["citizen"])
    u.update(n=100,citizen_data_used=False)
    d.update(n=100,matches_sha256="matches",samples_csv_sha256="csv",citizen_som_used=False,
             cohorts={"both_available":{"n":95}})
    for k in ("ablation","extended"):
        data[k].update(n=95,source_raw_n=100,citizen_som_used=False,descriptor_audit_sha256=hashes["descriptors"],
                       descriptor_matches_sha256="matches",samples_csv_sha256="csv")
    for k in ("uncertainty","ablation","extended"):
        data[k].update(reference_sha256="reference",method_version="soil-colour-v2-preview")
    b.update(predictions_sha256="ablation-private",fold_sizes=[19]*5)
    e.update(descriptor_comparison_sha256=hashes["ablation"],descriptor_comparison_predictions_sha256="ablation-private",
             structure_used=False,folds=[{"test_n":19}]*5)
    return data,hashes


def test_chain_rejects_mismatched_evidence():
    data,hashes=evidence()
    assert len(validate(data,hashes))>30
    data["extended"]["descriptor_comparison_sha256"]="wrong"
    with pytest.raises(ValueError,match="descriptor_comparison_sha256"):
        validate(data,hashes)


def test_cohort_mismatch():
    data,hashes=evidence()
    data["ablation"]["n"]=94
    with pytest.raises(ValueError,match="ablation.n"):
        validate(data,hashes)


def test_escape_and_missing_values(tmp_path):
    p=tmp_path/"summary.json"
    p.write_text(json.dumps({"text":"<script>alert(1)</script>"}))
    obj,digest=read_summary(p)
    assert len(digest)==64
    html=table(["Value"],[[obj["text"]],[None]])
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert pct(None)=="—"
    assert "width:100.000%" in bars({"x":{"mae_pct_points":1}},"Title")
    p.write_text('{"x":NaN}')
    with pytest.raises(ValueError,match="Nonfinite"):
        read_summary(p)
