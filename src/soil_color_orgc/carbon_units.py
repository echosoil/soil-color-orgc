"""Mass-percent SOC/SOM conversion; conventional factors, not measurements."""
import math

DEFAULT_SOM_FACTOR=1.724
ALTERNATIVE_SOM_FACTOR=2.0


def validate_factor(factor):
    factor=float(factor)
    if not math.isfinite(factor) or factor<1:
        raise ValueError("SOM/SOC factor must be finite and at least one")
    return factor


def to_soc_pct(value, quantity, som_factor=DEFAULT_SOM_FACTOR):
    value=float(value)
    if not math.isfinite(value) or not 0<=value<=100:
        raise ValueError("Expected finite mass percentage between 0 and 100")
    if quantity=="SOC":
        return value
    if quantity=="SOM":
        return value/validate_factor(som_factor)
    raise ValueError("Explicit input quantity SOC or SOM required")


def to_som_pct(soc_pct, som_factor=DEFAULT_SOM_FACTOR):
    soc=to_soc_pct(soc_pct,"SOC")
    estimate=soc*validate_factor(som_factor)
    # Do not silently clamp a physically impossible conversion.
    return estimate if estimate<=100 else None
