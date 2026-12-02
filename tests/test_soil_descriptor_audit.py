import pytest

from soil_color_orgc.soil_descriptor_audit import audit_descriptors,read_descriptors


def feature(ident):
    return {"sample_id":ident,"group_id":ident,"orgC_lab":2.0,"image_source":"with_gray",
            "raw":{"lab":[40,10,20],"method_version":"soil-colour-v2-preview","warnings":[]}}


def provenance(ident,aliases=()):
    return {"sample_id":ident,"code":ident[:4],"selected_lab_record":{"orgC_lab":2.0},
            "selected_photo":{"source":"with_gray"},
            "all_lab_records":[{"id":i} for i in (ident,*aliases)],
            "resolved_flags":["approved_bare_to_single_full_id"] if aliases else []}


def row(structure="intact",texture="clay loam"):
    return {"soil_structure_en":structure,"soil_texture_en":texture,"record_ordinal":1}


def test_csv_quoted_and_only_allowed_columns(tmp_path):
    p=tmp_path/"samples.csv"
    p.write_text('sample_id,soil_structure_en,soil_texture_en,organic_carbon_pct,observations_en\n'
                 'ABCD-1234,INTACT,clay loam,secret,"comma, and\nnewline"\n',encoding="utf-8")
    source,c=read_descriptors(p)
    assert c["source_rows"]==1
    assert source["ABCD-1234"]==[row("INTACT","clay loam")]
    p.write_text("sample_id,soil_structure_en,soil_texture_en\nABCD,intact,loam,extra\n")
    with pytest.raises(ValueError,match="field count"):
        read_descriptors(p)


def test_duplicate_conflict_is_field_specific():
    ident="ABCD-1234"
    source={ident:[row(" INTACT ","clay loam"),row("intact","sand")]}
    s,rs=audit_descriptors([feature(ident)],[provenance(ident)],source)
    assert rs[0]["soil_structure_en"]=="intact"
    assert rs[0]["soil_texture_en"] is None
    assert rs[0]["field_status"]["soil_texture_en"]=="conflict"
    assert s["cohorts"]["both_available"]["n"]==0


def test_new_suffix_not_silently_matched():
    r=[feature("ABCD")]; p=[provenance("ABCD")]
    source={"ABCD-1234":[row()]}
    s,rs=audit_descriptors(r,p,source)
    assert rs[0]["match_status"]=="unique_full_candidate_requires_review"
    s,rs=audit_descriptors(r,p,source,approve_unique_full_for_bare=True)
    assert s["cohorts"]["both_available"]["n"]==1
    source["ABCD-5678"]=[row()]
    s,rs=audit_descriptors(r,p,source,approve_unique_full_for_bare=True)
    assert rs[0]["match_status"]=="ambiguous_full_candidates"


def test_full_identity_never_substituted():
    ident="ABCD-1234"
    r=[feature(ident)]; p=[provenance(ident,["ABCD"])]
    s,rs=audit_descriptors(r,p,{"ABCD-5678":[row()],"ABCD":[row()]})
    assert rs[0]["match_status"]=="different_full_id"
    s,rs=audit_descriptors(r,p,{"ABCD":[row()]})
    assert rs[0]["match_status"]=="approved_bare_alias"
    s,rs=audit_descriptors(r,p,{"ABCD-1234":[row()],"ABCD-5678":[row("other")],"ABCD":[row("other")]})
    assert rs[0]["match_status"]=="exact_full"
    assert rs[0]["soil_structure_en"]=="intact"
