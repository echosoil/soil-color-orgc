"""Inspectable JSON inference for experimental SOC; standard library only.

Artifacts contain training colour reference vectors: keep server-side.
No executable deserialization, no fitting, no image or citizen carbon input.
"""
import hashlib
import json
import math
from pathlib import Path
import unicodedata

SCHEMA="soilvision-soc-v1"
METHOD_VERSION="soil-colour-v2-preview"
MODES={"basic":"absolute","enhanced":"prediction_scaled"}
TEXTURES=("clay loam","clayey","other","sandy","sandy clay","sandy loam","silty","silty clay")
MAX_BYTES=4*1024*1024
K=5
MIN_GROUPS=10
SOM_FACTOR=1.724


def number(v):
    if type(v) not in (int,float) or not math.isfinite(v):
        raise ValueError("Expected finite number")
    return float(v)


def vector(v,n,positive=False):
    if not isinstance(v,list) or len(v)!=n:
        raise ValueError("Invalid vector shape")
    result=[number(x) for x in v]
    if positive and any(x<=0 for x in result):
        raise ValueError("Expected positive scale")
    return result


def nonnegative(v):
    v=number(v)
    if v<0:
        raise ValueError("Negative calibration constant")
    return v


def validate(model):
    """Validate schema, dimensions, allowed transforms, interval and domain state."""
    if model["schema"]!=SCHEMA or model["method_version"]!=METHOD_VERSION:
        raise ValueError("Unsupported model schema or feature method")
    mode=model["mode"]
    if mode not in MODES or model["target"]!="SOC" or model["unit"]!="dry_soil_mass_percent":
        raise ValueError("Unsupported model mode or target")
    if model["status"]!="experimental" or model["som_factor"]!=SOM_FACTOR:
        raise ValueError("Unsupported release status or SOM convention")
    if model["target_transform"]!="log1p" or model["inverse_transform"]!="expm1_clipped_0_100":
        raise ValueError("Unsupported target transform")
    if model["predictors"]!=(["L","a","b"] if mode=="basic" else ["L","a","b","soil_texture_en"]):
        raise ValueError("Unsupported predictor list")
    p=model["regression"]
    degree=p["degree"]
    expected=[[1,0,0],[0,1,0],[0,0,1]]
    if degree==2:
        expected += [[2,0,0],[1,1,0],[1,0,1],[0,2,0],[0,1,1],[0,0,2]]
    if type(degree) is not int or degree not in (1,2) or p["powers"]!=expected:
        raise ValueError("Unsupported polynomial definition")
    n=len(expected)
    cats=p["categories"]
    if not isinstance(cats,list) or any(c not in TEXTURES for c in cats) or cats!=sorted(set(cats)):
        raise ValueError("Unsupported texture vocabulary")
    if (mode=="basic" and cats) or (mode=="enhanced" and not cats):
        raise ValueError("Invalid mode vocabulary")
    vector(p["mean"],n); vector(p["scale"],n,True)
    vector(p["coefficients"],n+len(cats)); number(p["intercept"])
    if number(p["alpha"]) not in (.1,1,10,100):
        raise ValueError("Unexpected ridge penalty")
    intervals=model["intervals"]
    if set(intervals)!={"standard_90","research_95_upper"}:
        raise ValueError("Unexpected interval configuration")
    for key,method,level in (("standard_90",MODES[mode],.9),("research_95_upper","asymmetric_upper",.95)):
        v=intervals[key]
        if v["method"]!=method or v["nominal_coverage"]!=level:
            raise ValueError("Unexpected interval method")
        for q in ("lower_q","upper_q"):
            if v[q] is not None:
                nonnegative(v[q])
        if key=="standard_90" and (v["lower_q"] is None or v["lower_q"]!=v["upper_q"]):
            raise ValueError("Invalid symmetric interval")
    d=model["domain"]
    vector(d["mean"],3); vector(d["scale"],3,True)
    if d["neighbors"]!=K or d["minimum_texture_groups"]!=MIN_GROUPS:
        raise ValueError("Unsupported domain policy")
    nonnegative(d["global_threshold"])
    points=d["training_vectors"]
    if not isinstance(points,list) or not K<=len(points)<=20000:
        raise ValueError("Invalid domain reference size")
    for point in points:
        vector(point,3)
    labels=d["training_textures"]
    support=d["texture_group_counts"]
    if mode=="basic":
        if labels or support or d["texture_threshold"] is not None:
            raise ValueError("Unexpected basic texture reference")
    else:
        if len(labels)!=len(points) or set(labels)!=set(cats) or set(support)!=set(cats):
            raise ValueError("Texture reference mismatch")
        for c,count in support.items():
            if type(count) is not int or not 1<=count<=labels.count(c):
                raise ValueError("Invalid group support")
        if d["texture_threshold"] is not None:
            nonnegative(d["texture_threshold"])
    return model


def load_model(path,expected_sha256):
    """Load bounded JSON with an explicitly pinned digest from trusted configuration."""
    if not isinstance(expected_sha256,str) or len(expected_sha256)!=64:
        raise ValueError("A pinned artifact SHA-256 is required")
    with Path(path).open("rb") as f:
        payload=f.read(MAX_BYTES+1)
    if len(payload)>MAX_BYTES or hashlib.sha256(payload).hexdigest()!=expected_sha256:
        raise ValueError("Artifact size or SHA-256 mismatch")
    def reject(s):
        raise ValueError("Nonfinite JSON constant: "+s)
    try:
        return validate(json.loads(payload,parse_constant=reject))
    except (KeyError,TypeError,IndexError,OverflowError) as exc:
        raise ValueError("Malformed frozen model") from exc


def normalize_texture(value):
    if not isinstance(value,str):
        return None
    return " ".join(unicodedata.normalize("NFKC",value).casefold().split()) or None


def lab_vector(lab):
    x=vector(list(lab),3)
    if not 0<=x[0]<=100 or any(abs(v)>200 for v in x[1:]):
        raise ValueError("Lab outside supported numerical range")
    return x


def point_prediction(model,lab,texture=None):
    """The caller must validate the artifact once before using it."""
    x=lab_vector(lab)
    p=model["regression"]
    cats=p["categories"]
    if model["mode"]=="enhanced" and texture not in cats:
        raise ValueError("Texture is missing or unseen")
    phi=[math.prod(v**power for v,power in zip(x,powers)) for powers in p["powers"]]
    z=[(v-m)/s for v,m,s in zip(phi,p["mean"],p["scale"])]
    z.extend(float(texture==c) for c in cats)
    log_value=p["intercept"]+math.fsum(c*v for c,v in zip(p["coefficients"],z))
    if not math.isfinite(log_value):
        raise ValueError("Nonfinite model prediction")
    # Avoid overflow while applying the prescribed physical clipping.
    return min(100.,math.expm1(min(math.log1p(100),max(0.,log_value))))


def interval(model,pred,key="standard_90"):
    spec=model["intervals"][key]
    s=math.sqrt(1+pred) if spec["method"]=="prediction_scaled" else 1.
    l,u=spec["lower_q"],spec["upper_q"]
    return {"method":spec["method"],"nominal_coverage":spec["nominal_coverage"],
            "lower_pct":0. if l is None else max(0.,pred-l*s),
            "upper_pct":100. if u is None else min(100.,pred+u*s)}


def distance(z,points):
    nearest=sorted(math.dist(z,p) for p in points)[:K]
    if len(nearest)!=K:
        raise ValueError("Insufficient neighbours")
    return math.fsum(nearest)/K


def applicability(model,lab,texture=None):
    d=model["domain"]
    z=[(v-m)/s for v,m,s in zip(lab_vector(lab),d["mean"],d["scale"])]
    points=d["training_vectors"]
    score=distance(z,points)
    result={"global_distance":score,"global_threshold":d["global_threshold"],
            "global_outside":score>d["global_threshold"],
            "texture_state":None,"texture_distance":None,
            "texture_training_groups":None}
    if model["mode"]=="enhanced":
        count=d["texture_group_counts"].get(texture,0)
        result["texture_training_groups"]=count
        if not count:
            state="unseen_texture"
        elif count<MIN_GROUPS:
            state="low_texture_support"
        elif d["texture_threshold"] is None:
            state="local_threshold_unavailable"
        else:
            local=distance(z,[p for p,c in zip(points,d["training_textures"]) if c==texture])
            result["texture_distance"]=local
            state="outside_texture_colour_domain" if local>d["texture_threshold"] else "within_texture_colour_domain"
        result["texture_state"]=state
    result["outside"]=result["global_outside"] or (model["mode"]=="enhanced" and
                               result["texture_state"]!="within_texture_colour_domain")
    return result


def predict(basic,enhanced,lab,texture=None):
    """Explicit missing/unsupported texture fallback; no conditional coverage claim."""
    if basic["mode"]!="basic" or enhanced["mode"]!="enhanced":
        raise ValueError("Incorrect model pair")
    if basic["release_id"]!=enhanced["release_id"] or basic["reference_sha256"]!=enhanced["reference_sha256"]:
        raise ValueError("Incompatible frozen model pair")
    tex=normalize_texture(texture)
    reason=None
    if tex is None:
        reason="texture_not_provided"
    elif tex not in enhanced["regression"]["categories"]:
        reason="texture_unseen"
    elif enhanced["domain"]["texture_group_counts"][tex]<MIN_GROUPS:
        reason="texture_low_support"
    elif enhanced["domain"]["texture_threshold"] is None:
        reason="texture_domain_unavailable"
    model=basic if reason else enhanced
    p=point_prediction(model,lab,tex)
    domain=applicability(model,lab,tex)
    intervals={k:interval(model,p,k) for k in model["intervals"]}
    def som(v):
        converted=v*SOM_FACTOR
        return converted if converted<=100 else None
    warnings=["experimental_not_lab_measurement","high_carbon_underestimation_possible",
              "marginal_intervals_not_individual_guarantees","som_conversion_uncertainty_excluded"]
    if reason and reason!="texture_not_provided":
        warnings.append(reason)
    if domain["outside"]:
        warnings.append("outside_applicability_domain")
    if p>4:
        warnings.append("elevated_predicted_soc_exploratory_warning")
    derived={k:{"lower_pct":som(v["lower_pct"]),"upper_pct":som(v["upper_pct"])}
             for k,v in intervals.items()}
    if som(p) is None or any(v is None for b in derived.values() for v in b.values()):
        warnings.append("som_conversion_exceeds_physical_range")
    return {"release_id":model["release_id"],"mode":model["mode"],"status":"experimental",
            "requested_texture":tex,"fallback_reason":reason,
            "soc_pct":p,"soc_intervals":intervals,"som_pct":som(p),"som_factor":SOM_FACTOR,
            "som_intervals":derived,"applicability":domain,"warnings":warnings}
