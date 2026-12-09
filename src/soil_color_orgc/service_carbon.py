"""Opt-in service adapter for the frozen experimental SOC pair."""
from dataclasses import dataclass
import os
import re
from pathlib import Path

from . import frozen_soc as soc

ENV_PREFIX="SOILVISION_SOC_"
RELEASE_RE=re.compile(r"soc-v1-experimental-[0-9a-f]{16}")
DIGEST_RE=re.compile(r"[0-9a-f]{64}")
# Mirror the raw feature eligibility used in model_comparison.usable_raw.
# Do not import training dependencies into the service container.
ALLOWED_RAW_WARNINGS={"no_close_munsell_match"}


@dataclass(frozen=True)
class CarbonService:
    status: str
    reason: str | None = None
    basic: dict | None = None
    enhanced: dict | None = None

    @classmethod
    def from_env(cls,reference_sha256):
        enabled=os.getenv(ENV_PREFIX+"ENABLED","false")
        if enabled not in {"true","false"}:
            return cls("unavailable","invalid_configuration")
        if enabled=="false":
            return cls("disabled","operator_disabled")
        release=os.getenv(ENV_PREFIX+"RELEASE_ID","")
        if not RELEASE_RE.fullmatch(release):
            return cls("unavailable","invalid_configuration")
        models={}
        for mode in ("basic","enhanced"):
            path=os.getenv(ENV_PREFIX+mode.upper()+"_PATH","")
            digest=os.getenv(ENV_PREFIX+mode.upper()+"_SHA256","")
            if not path or not DIGEST_RE.fullmatch(digest):
                return cls("unavailable","invalid_configuration")
            try:
                model=soc.load_model(Path(path),digest)
            except (OSError,ValueError,TypeError,OverflowError,RecursionError):
                return cls("unavailable","artifact_verification_failed")
            if (model["mode"]!=mode or model.get("release_id")!=release
                    or model.get("reference_sha256")!=reference_sha256):
                return cls("unavailable","artifact_incompatible")
            models[mode]=model
        return cls("experimental",None,models["basic"],models["enhanced"])

    def metadata(self):
        if self.status!="experimental":
            return {"carbon_prediction":self.status,"carbon_prediction_reason":self.reason}
        domain=self.enhanced["domain"]
        supported=[c for c in self.enhanced["regression"]["categories"]
                   if domain["texture_group_counts"][c]>=soc.MIN_GROUPS and domain["texture_threshold"] is not None]
        return {"carbon_prediction":"experimental","carbon_prediction_reason":None,
                "carbon_release_id":self.basic["release_id"],
                "carbon_feature_source":"raw_lab",
                "carbon_texture_categories":list(soc.TEXTURES),
                "carbon_supported_textures":supported,
                "carbon_intervals":{"standard_90":{"basic":"absolute","enhanced":"prediction_scaled"},
                                    "research_95_upper":{"basic":"asymmetric_upper","enhanced":"asymmetric_upper"}},
                "carbon_independent_validation":False}

    def evaluate(self,raw,texture):
        if self.status!="experimental":
            return {"status":self.status,"reason":self.reason}
        if (raw.get("method_version")!=soc.METHOD_VERSION or raw.get("gray_calibration")!="not_requested"
                or raw.get("reference_sha256")!=self.basic["reference_sha256"]):
            return {"status":"unavailable","reason":"incompatible_features"}
        if (raw.get("lab") is None or raw.get("used_full_roi_fallback")
                or set(raw.get("warnings",[]))-ALLOWED_RAW_WARNINGS):
            return {"status":"withheld","reason":"raw_image_quality_review",
                    "release_id":self.basic["release_id"],"feature_source":"raw_lab"}
        try:
            result=soc.predict(self.basic,self.enhanced,list(raw["lab"]),texture)
        except (ValueError,OverflowError,ArithmeticError):
            return {"status":"withheld","reason":"prediction_failed",
                    "release_id":self.basic["release_id"],"feature_source":"raw_lab"}
        # Never echo arbitrary query text. Known labels are bounded vocabulary.
        if result["requested_texture"] not in soc.TEXTURES:
            result["requested_texture"]=None
        result.update(feature_source="raw_lab",unit="dry_soil_mass_percent",
                      independent_validation=False)
        return result
