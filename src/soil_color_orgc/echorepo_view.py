"""Small versioned colour-only response for the ECHOREPO photo viewer."""


def colour_view(result, reference_sha256):
    return {
        "schema": "echorepo-colour-v1",
        "reference_sha256": reference_sha256,
        "status": result["status"],
        "scientific_status": result["scientific_status"],
        "lab": result.get("lab"),
        "munsell": result.get("munsell"),
        "delta_e_2000": result.get("delta_e_2000"),
        "warnings": result.get("warnings", []),
    }
