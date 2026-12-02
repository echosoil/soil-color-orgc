"""Aggregate-only scientific report; no model fitting, private records or network."""
from html import escape
import hashlib
import json
import math
from pathlib import Path

FILES={
    "audit":"audit-summary.json",
    "resolution":"resolution-summary.json",
    "features":"expanded-feature-summary.json",
    "models":"model-comparison-summary.json",
    "citizen":"citizen-comparison-summary.json",
    "hybrid":"hybrid-comparison-summary.json",
    "uncertainty":"uncertainty-summary.json",
    "descriptors":"descriptor-audit-summary.json",
    "ablation":"descriptor-comparison-summary.json",
    "extended":"descriptor-uncertainty-summary.json",
}
STATUS={"features":"feature_extraction_completed","citizen":"exploratory_common_cohort_completed",
        "hybrid":"exploratory_matched_nested_cv_completed","uncertainty":"exploratory_split_conformal_cv_completed",
        "descriptors":"descriptor_audit_completed","ablation":"exploratory_descriptor_nested_cv_completed",
        "extended":"exploratory_descriptor_split_conformal_cv_completed"}


def read_summary(path):
    payload=Path(path).read_bytes()
    def reject(value):
        raise ValueError("Nonfinite JSON constant: "+value)
    result=json.loads(payload,parse_constant=reject)
    if not isinstance(result,dict):
        raise ValueError("Expected aggregate summary object")
    return result,hashlib.sha256(payload).hexdigest()


def validate(data, hashes):
    """Check links among aggregate files; private payloads are intentionally absent."""
    for k,status in STATUS.items():
        if data[k]["status"]!=status:
            raise ValueError("Unsuccessful evidence: "+k)
    a,r,f,m,c,h,u,d,b,e=(data[k] for k in FILES)
    checks=[]
    def same(label,left,right):
        if left!=right:
            raise ValueError("Evidence mismatch: "+label)
        checks.append(label)
    def link(key,field,expected):
        same(key+"."+field,data[key][field],expected)
    for k in ("models","citizen","hybrid","uncertainty","descriptors","ablation","extended"):
        link(k,"features_sha256",f["features_sha256"])
    for k in ("citizen","hybrid","uncertainty","ablation","extended"):
        link(k,"model_summary_sha256",hashes["models"])
        link(k,"predictions_sha256" if k=="citizen" else "prior_predictions_sha256",m["predictions_sha256"])
    for k in ("uncertainty","descriptors","ablation","extended"):
        link(k,"feature_summary_sha256",hashes["features"])
    for k in ("citizen","hybrid","descriptors","ablation","extended"):
        link(k,"resolution_provenance_sha256",f["resolution_provenance_sha256"])
    link("features","resolution_summary_sha256",hashes["resolution"])
    link("descriptors","resolution_summary_sha256",hashes["resolution"])
    same("source audit digest",f["resolution_audit_sha256"],r["audit_sha256"])
    for k in ("citizen","hybrid"):
        link(k,"audit_summary_sha256",hashes["audit"])
        link(k,"lab_sources",{v["file"]:v["sha256"] for v in a["lab_sources"]})
    link("hybrid","citizen_summary_sha256",hashes["citizen"])
    for k in ("ablation","extended"):
        link(k,"descriptor_audit_sha256",hashes["descriptors"])
        link(k,"descriptor_matches_sha256",d["matches_sha256"])
        link(k,"samples_csv_sha256",d["samples_csv_sha256"])
    link("extended","descriptor_comparison_sha256",hashes["ablation"])
    link("extended","descriptor_comparison_predictions_sha256",b["predictions_sha256"])
    for k in ("uncertainty","ablation","extended"):
        link(k,"reference_sha256",f["reference_sha256"])
        link(k,"method_version",f["method_version"])
    for k in ("all_raw","paired"):
        same("model cohort status "+k,m[k]["status"],"exploratory_nested_cv_completed")
        same("cohort count "+k,m[k]["n"],f["cohorts"][k]["n"])
    n=m["all_raw"]["n"]
    for k in ("uncertainty","descriptors"):
        link(k,"n",n)
    link("citizen","raw_oof_n",n)
    link("hybrid","n",c["common_n"])
    link("ablation","source_raw_n",n)
    link("extended","source_raw_n",n)
    for k in ("ablation","extended"):
        link(k,"n",d["cohorts"]["both_available"]["n"])
    same("matched fold sizes",b["fold_sizes"],[v["test_n"] for v in e["folds"]])
    same("citizen quantity",h["citizen_input_quantity"],c["citizen_input_quantity"])
    same("conversion divisor",h["primary_som_to_soc_divisor"],c["primary_som_to_soc_divisor"])
    same("conversion scenarios",h["sensitivity_factors"],c["sensitivity_factors"])
    same("citizen SOM excluded",u["citizen_data_used"],False)
    for k in ("descriptors","ablation","extended"):
        link(k,"citizen_som_used",False)
    link("extended","structure_used",False)
    same("recovery control gate",f["recovery"]["control_gate_passed"],True)
    return checks


def fmt(value,digits=3):
    if value is None:
        return "—"
    if isinstance(value,bool):
        return "yes" if value else "no"
    if isinstance(value,(int,float)):
        if not math.isfinite(value):
            raise ValueError("Nonfinite report metric")
        return str(value) if isinstance(value,int) else f"{value:.{digits}f}"
    return str(value)


def text(value):
    return escape(fmt(value),quote=True)


def pct(value):
    return "—" if value is None else f"{100*value:.1f}%"


def table(headers,rows):
    return '<div class="table-wrap"><table><thead><tr>'+''.join(
        '<th scope="col">'+text(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join('<td>'+text(v)+'</td>' for v in row)+'</tr>' for row in rows
    )+'</tbody></table></div>'


def paragraph(value):
    return '<p>'+escape(value)+'</p>'


def section(key,title,body):
    return '<section id="'+escape(key,quote=True)+'"><h2>'+escape(title)+'</h2>'+body+'</section>'


def metric_table(models):
    return table(("Model","MAE (pp)","RMSE (pp)","R²","Bias (pp)","Median AE","P90 AE","Max AE"),
        [(name,*(v[k] for k in ("mae_pct_points","rmse_pct_points","r2","bias_pct_points",
                               "median_absolute_error","p90_absolute_error","max_absolute_error")))
         for name,v in sorted(models.items(),key=lambda item:item[1]["mae_pct_points"])])


def bars(models,title):
    rows=sorted(models.items(),key=lambda item:item[1]["mae_pct_points"])
    maximum=max((v["mae_pct_points"] for _,v in rows),default=1) or 1
    return '<figure><figcaption>'+escape(title)+'</figcaption>'+''.join(
        '<div class="bar-row"><span>'+text(name)+'</span><div class="track"><div class="bar" style="width:'+
        f'{100*v["mae_pct_points"]/maximum:.3f}%"></div></div><b>'+text(v["mae_pct_points"])+'</b></div>'
        for name,v in rows)+'</figure>'


def bins(models):
    return table(("Model","Laboratory SOC range (%)","n","MAE (pp)","Bias (pp)"),
        [(name,f'{v["low"]}–{v["high"]}',v["n"],v["mae_pct_points"],v["bias_pct_points"])
         for name,m in models.items() for v in m["by_lab_range"]])


def counts(mapping,heading="Category"):
    return table((heading,"Count"),sorted(mapping.items()))


def interval_table(models):
    return table(("Model","Method","Nominal","Observed","Mean width (pp)","Median width (pp)","Below","Above"),
        [(name,method,pct(float(level)),pct(v["coverage"]),v["mean_width_pp"],v["median_width_pp"],
          v["below_interval_n"],v["above_interval_n"])
         for name,m in models.items() for method,levels in m["intervals"].items() for level,v in levels.items()])


def coverage_bins(models,keys):
    rows=[]
    for name in keys:
        for method in models[name]["intervals"]:
            for level in ("0.9","0.95"):
                v=models[name]["intervals"][method][level]
                rows.extend((name,method,pct(float(level)),label,s["n"],pct(s["coverage"]),
                             s["mean_width_pp"],s["above_interval_n"])
                            for label,s in v["by_lab_range"].items())
    return table(("Model","Method","Nominal","Lab SOC range (%)","n","Coverage","Width (pp)","Above"),rows)


def paired_table(mapping):
    return table(("Comparison","Δ MAE (pp)","Wins","Ties","Losses"),
                 [(name,v["mae_difference_pp"],v["wins"],v["ties"],v["losses"]) for name,v in mapping.items()])


def domain_table(models,field):
    rows=[]
    for name,m in models.items():
        for label,v in m[field].items():
            metrics=v.get("metrics",v.get("point_metrics"))
            rows.append((name,label,v["n"],metrics["mae_pct_points"] if metrics else None,
                         metrics["bias_pct_points"] if metrics else None))
    return table(("Model","Domain","n","MAE (pp)","Bias (pp)"),rows)


def details(title,body):
    return '<details><summary>'+escape(title)+'</summary>'+body+'</details>'


def render(data,hashes,checks,*,revision,historical=()):
    a,r,f,m,c,h,u,d,b,e=(data[k] for k in FILES)
    n=m["all_raw"]["n"]; cn=c["common_n"]; dn=b["n"]
    rec=f["recovery"]
    raw=m["all_raw"]["models"]
    sections=[]
    sections.append(("overview","Executive summary",
        '<div class="cards">'+''.join('<div><strong>'+text(v)+'</strong><span>'+text(label)+'</span></div>'
        for label,v in (("Raw image–lab observations",n),("Paired grey correction",m["paired"]["n"]),
                        ("Citizen comparison",cn),("Matched texture experiment",dn)))+'</div>'+
        paragraph("SoilVision investigates quantitative soil organic carbon (SOC) prediction from photographs. All results are exploratory cross-validation on previously examined observations. Carbon prediction remains a research feature; laboratory analysis is the reference.")+
        paragraph("The proposed operational candidates are image-only log-polynomial ridge and an optional Lab + texture log-ridge. Citizen SOM is comparison-only; previously investigated citizen-fitted and hybrid models are rejected for service training. Structure is not selected. The default interval candidate is nominal 90% prediction-scaled; 95% upper-heavy is a research comparison, not a guarantee of reliability.")+
        table(("Matched experiment","Image-only MAE","Texture MAE","Image-only RMSE","Texture RMSE"),
        [("Ablation",b["models"]["lab_log_ridge"]["mae_pct_points"],b["models"]["lab_texture_log_ridge"]["mae_pct_points"],
          b["models"]["lab_log_ridge"]["rmse_pct_points"],b["models"]["lab_texture_log_ridge"]["rmse_pct_points"]),
         ("Disjoint calibration experiment",e["models"]["lab_log_ridge"]["point_metrics"]["mae_pct_points"],
          e["models"]["lab_texture_log_ridge"]["point_metrics"]["mae_pct_points"],
          e["models"]["lab_log_ridge"]["point_metrics"]["rmse_pct_points"],
          e["models"]["lab_texture_log_ridge"]["point_metrics"]["rmse_pct_points"])])))
    sections.append(("provenance","Dataset reconciliation and provenance",
        table(("Stage","Count"),[("Audited codes",a["codes_with_flags"]+ (r["audit_codes"]-a["codes_with_flags"])),
          ("Codes with flags",a["codes_with_flags"]),("Resolved unreviewed candidates",r["resolved_unreviewed_candidates"]),
          ("Excluded codes",r["excluded_codes"]),("Unresolved disputed targets",r["unresolved_disputed_targets"]),
          ("Reviewed",f["cohorts"]["reviewed"]["n"]),("Usable raw",n)])+
        paragraph("Source workbook values are reconciled by audited identity; disagreements are not silently resolved by newest-file precedence. Bare aliases require operator acknowledgement. Scientific grouping is "+f["grouping"]+". Sample-level grouping cannot establish independence by site, country or camera.")+
        details("Audit and resolution flags",counts(a["flag_counts_nonexclusive"],"Audit flag")+counts(r["remaining_flags_nonexclusive"],"Remaining flag"))+
        table(("Raw cohort","n","Median lab SOC (%)","Range (%)"),[(k,v["n"],v["median_pct"],v["range_pct"]) for k,v in f["cohorts"].items()])+
        counts(f["cohorts"]["all_raw"]["above_pct"],"SOC above (%)")))
    sections.append(("images","Image processing, correction and recovery",
        paragraph("The service extracts dominant CIE Lab from a soil ROI after bounded decoding, colour-profile and orientation handling, and spatial reduction. Munsell matching is a separate colour characterization output, not a calibrated SOC measurement. Grey-reference correction is evaluated on the matched eligible subset; raw Lab is retained for prediction.")+
        table(("Recovery check","Result"),[(k,rec[k]) for k in ("control_n","control_passed","control_max_delta_e_2000",
             "control_delta_e_limit","control_gate_passed","oversized_legacy_attempted","derivatives_created","derivative_failures","recovered_raw_eligible")])+
        paragraph("Offline lossless sRGB derivatives were checked against directly eligible legacy controls. This tests preprocessing fidelity, not physical colour accuracy or transfer to new cameras. Public request limits were not changed.")+
        counts(f["image_sources"],"Photographic source")+counts(f["gray_calibration_status"],"Grey correction status")+
        details("Extraction dispositions",counts(f["dispositions"],"Disposition"))+
        metric_table(m["paired"]["models"])+paragraph("Compare raw and corrected models only within this paired cohort. It differs from the all-raw cohort.")))
    hist=paragraph("Historical runs are optional separate inputs. Their cohort membership, target distribution and folds may differ; trends are descriptive, not paired causal improvements.")
    for label,old,digest in historical:
        hist+='<h3>'+escape(label)+'</h3>'+paragraph(f'Raw n={old["all_raw"]["n"]}; SHA-256 {digest}.')+metric_table(old["all_raw"]["models"])
    if not historical:
        hist+=paragraph("No historical aggregate run was supplied. Earlier 256-sample Phase 4B and pre-recovery runs remain documented in docs/service-phase4b-results.md and docs/service-phase4c-recovery.md; their metrics are not imported here.")
    sections.append(("regression","Image-only regression experiments",
        hist+'<h3>Recovered all-raw cohort</h3>'+paragraph("Five outer group folds; three inner group folds optimize clipped MAE. Compare models on common rows. MAE, RMSE and bias are SOC percentage points; positive bias means overestimation.")+
        bars(raw,"Out-of-fold MAE, recovered all-raw cohort")+metric_table(raw)+
        details("Laboratory concentration diagnostics",bins({k:raw[k] for k in ("raw_polynomial_ridge","raw_log_polynomial_ridge")}))))
    sections.append(("citizen","Citizen SOC/SOM comparison",
        paragraph(f'Observed citizen quantity: {c["citizen_input_quantity"]}. Primary SOM-to-SOC divisor: {c["primary_som_to_soc_divisor"]}. This conversion is approximate and convention-based; its sensitivity is evaluated without choosing a divisor by accuracy. The photo models use prior out-of-fold predictions on the common subset, not a common-subset refit.')+
        counts(c["citizen_dispositions"],"Disposition")+
        ''.join('<h3>Divisor '+text(s["som_to_soc_divisor"])+'</h3>'+metric_table(s["models"]) for s in c["sensitivity"])+
        details("Primary comparison by measured SOC",bins(c["models"]))))
    sections.append(("hybrid","Historical hybrid investigation",
        paragraph("This completed exploratory experiment refitted citizen-only, image-only and hybrid candidates on the same matched rows and folds. The operational decision is to exclude citizen SOM from all future fitting, calibration and inference. Historical citizen-fitted candidates are shown for scientific transparency only.")+
        ''.join('<h3>Divisor '+text(s["som_to_soc_divisor"])+'</h3>'+metric_table(s["models"])+
                details("Paired hybrid comparisons",paired_table(s["paired_differences"])) for s in h["sensitivity"])))
    sections.append(("descriptors","Physical descriptor audit and ablation",
        paragraph("Only QR identity and English texture/structure labels were retained from the canonical sample snapshot. No citizen carbon, pH, coordinates or free-text observations were used as predictors. Unresolved matches and missing/conflicting descriptors were excluded from the complete-case experiment.")+
        counts(d["match_status"],"QR match status")+
        table(("Descriptor","Category","n","Median lab SOC (%)","Mean lab SOC (%)","Above 8%","Above 15%"),
          [(field,cat,v["n"],v["median_lab_soc_pct"],v["mean_lab_soc_pct"],v["above_pct"]["8"],v["above_pct"]["15"])
           for field,cats in d["categories"].items() for cat,v in cats.items()])+
        table(("Availability","n","Above 8%","Above 15%"),[(k,v["n"],v["above_pct"]["8"],v["above_pct"]["15"]) for k,v in d["cohorts"].items()])+
        paragraph("The ablation refits all candidates on identical rows and outer folds. Polynomial features apply only to Lab; one-hot descriptor effects are additive and unscaled, with fold-local encoding and regularization. Rare combinations do not justify categorical interactions.")+
        bars(b["models"],"Matched feature ablation: MAE")+metric_table(b["models"])+
        details("Paired MAE changes",paired_table(b["paired_differences"]))+
        details("High-carbon prediction errors",bins({k:v for k,v in b["models"].items() if k.startswith("lab_")}))))
    sections.append(("uncertainty","Prediction uncertainty",
        paragraph("Proper training and inner tuning, calibration, and outer test groups are disjoint within each fold. Finite-sample group-max residual calibration targets marginal coverage under group exchangeability. Pooled outer results are descriptive. The smaller proper-training subsets are not directly comparable to earlier point-model experiments.")+
        '<h3>Full raw cohort: image-only</h3>'+metric_table({k:v["point_metrics"] for k,v in u["models"].items()})+
        interval_table(u["models"])+details("Image-only coverage by actual SOC",coverage_bins(u["models"],list(u["models"])))+
        '<h3>Matched texture cohort</h3>'+metric_table({k:v["point_metrics"] for k,v in e["models"].items()})+
        interval_table(e["models"])+
        paragraph("Absolute and prediction-scaled intervals are symmetric before physical clipping. Asymmetric intervals calibrate lower and upper residuals separately. Upper-heavy allocates 75% of total alpha to lower misses and 25% to upper misses. Wider upper bounds can reduce underestimation failures while increasing lower-bound misses and width. A missing finite quantile uses the physical endpoint, not extrapolation.")+
        details("Matched coverage by actual SOC: log-ridge models",coverage_bins(e["models"],["lab_log_ridge","lab_texture_log_ridge"]))+
        details("Matched coverage by predicted SOC and texture (90%)",table(("Model","Method","Stratum","Category","n","Coverage","Width (pp)"),
          [(k,method,field,label,v["n"],pct(v["coverage"]),v["mean_width_pp"])
           for k,model in e["models"].items() for method,levels in model["intervals"].items()
           for field in ("by_predicted_range","by_texture") for label,v in levels["0.9"][field].items()]))))
    sections.append(("domain","Applicability and reliability",
        paragraph("The colour domain uses mean five-nearest-neighbour distance in proper-training standardized Lab. Texture-enhanced evaluation adds same-texture neighbour distance and a minimum category-support heuristic. The local distance threshold is pooled over supported textures; neither check establishes conditional coverage or detects all high-carbon soils.")+
        table(("Check","Count"),[("Full image-only outside",u["applicability"]["outside_n"]),
          ("Matched global outside",e["applicability"]["global_outside_n"]),("Matched enhanced outside",e["applicability"]["extended_outside_n"])])+
        counts(e["applicability"]["texture_state_counts"],"Texture applicability state")+
        domain_table(u["models"],"applicability")+domain_table(e["models"],"point_metrics_by_model_domain")+
        paragraph("Inside-domain cohorts differ by model. Their errors cannot be compared as if evaluated on identical rows.")))
    sections.append(("decisions","Scientific limitations and model selection",
        paragraph("The high-carbon tail is sparsely represented. Large errors and poor conditional coverage persist even with texture and asymmetric calibration. Measured-SOC bins are retrospective diagnostics only; never route predictions using the unknown laboratory target. A nominal prediction interval is not a confidence interval for the mean and not an assurance for each soil.")+
        paragraph("Recommended next step: freeze separate image-only and texture-enhanced model artifacts with disjoint calibration subsets, pinned feature extraction, explicit category fallback, and provenance. Retain the image-only mode when texture is missing or unsupported. Derive SOM using the documented convention, separately acknowledging conversion uncertainty and physical bounds.")+
        paragraph("Model-family and interval selections were informed by repeated experiments on the same cohort. Independent validation across new sites, countries, cameras and soil types is necessary before quantitative claims. Descriptor provenance must precede laboratory results. No deployment, certification, or EOSC integration is established by this report.")))
    sections.append(("evidence","Reproducibility and evidence inventory",
        paragraph(f'{len(checks)} cross-summary checks passed. These checks verify relationships among aggregate files, not private artifact contents or authenticity. No raw photos, sample rows or private prediction files were read. Generator revision: {revision}.')+
        table(("Evidence","Filename","SHA-256","Recorded revision"),
              [(k,FILES[k],hashes[k],data[k].get("code_revision","not recorded")) for k in FILES])+
        details("Validated links",'<ul>'+''.join('<li>'+escape(x)+'</li>' for x in checks)+'</ul>')+
        details("Recorded software versions",table(("Evidence","Package","Version"),
          [(k,p,v) for k,s in data.items() for p,v in s.get("versions",{}).items()]))+
        details("Source limitations",''.join('<h3>'+escape(k)+'</h3><ul>'+''.join('<li>'+escape(v)+'</li>' for v in s.get("limitations",[]))+'</ul>' for k,s in data.items()))))
    nav=''.join('<a href="#'+key+'">'+escape(title)+'</a>' for key,title,_ in sections)
    return '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SoilVision — scientific validation</title><style>'+CSS+'</style></head><body><header><div class="eyebrow">ECHO · SoilVision · Phase 4C</div><h1>From soil colour to organic carbon</h1><p>Consolidated scientific validation report · Exploratory evidence, not independent validation</p></header><nav aria-label="Report contents">'+nav+'</nav><main>'+''.join(section(*s) for s in sections)+'</main><footer>Aggregate evidence only · Generated offline · SOC in dry-soil mass percent</footer></body></html>\n'


CSS="""
:root{color-scheme:light;--ink:#24362d;--muted:#52635a;--line:#dce4df;--accent:#357561}
*{box-sizing:border-box}body{margin:0;background:#f4f7f5;color:var(--ink);font:15px/1.6 system-ui,sans-serif}
header,main,nav,footer{max-width:1180px;margin:auto;padding:24px}header{padding-top:48px}
h1{font-size:clamp(28px,5vw,46px);line-height:1.15;margin:.3em 0}h2{font-size:25px;line-height:1.3}
h3{font-size:18px;margin-top:24px}.eyebrow{letter-spacing:.13em;text-transform:uppercase;font-size:12px;font-weight:700;color:var(--accent)}
p{max-width:95ch}nav{display:flex;flex-wrap:wrap;gap:10px;padding-top:0}nav a{color:var(--accent);border:1px solid var(--line);border-radius:5px;padding:5px 10px;text-decoration:none;background:white}
section{background:white;border:1px solid var(--line);border-radius:12px;padding:24px;margin:0 0 20px;scroll-margin-top:12px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.cards div{border-top:3px solid var(--accent);background:#f4f7f5;padding:12px}.cards strong{display:block;font-size:30px}.cards span{color:var(--muted)}
.table-wrap{overflow-x:auto;margin:15px 0}table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}th{background:#e8f0eb}tr:nth-child(even) td{background:#f8faf9}
figure{margin:18px 0}figcaption{font-weight:650;margin-bottom:10px}.bar-row{display:grid;grid-template-columns:minmax(140px,1fr) 2fr 65px;align-items:center;gap:10px;font-size:13px;margin:5px 0}.track{background:#e8f0eb;height:15px;border-radius:3px;overflow:hidden}.bar{height:100%;background:var(--accent)}details{border-top:1px solid var(--line);padding:10px 0}summary{cursor:pointer;font-weight:650}footer{color:var(--muted);font-size:13px}
@media(max-width:600px){header,main,nav,footer{padding:12px}section{padding:14px}.bar-row{grid-template-columns:1fr 1fr 55px;font-size:11px}}
@media print{body{background:white;font-size:10pt}header,main,footer{padding:0}nav{display:none}section{border:0;padding:0;break-before:page}section:first-child{break-before:auto}table{font-size:8pt}tr{break-inside:avoid}.table-wrap{overflow:visible}.bar,th{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""
