# External colour–SOC evidence and research plan

A Munsell notation describes hue, value and chroma; it is not a chemical assay. Do not treat the RIT Munsell reference as a carbon lookup. Soil moisture, minerals (especially iron oxides), texture, illumination, preparation and depth affect transferability. Raw Lab polynomial regressions use no Munsell-derived predictor. Existing Munsell/lightness SOC formula is only an unvalidated comparator. No external data imported in this phase.

Candidate literature and datasets:
- Viscarra Rossel et al., Colour space models for soil science (2006), https://www.sciencedirect.com/science/article/pii/S0016706105002314
- Measuring Soil Colour to Estimate Soil Organic Carbon Using a Large-Scale Citizen Science-Based Approach (2021), https://doi.org/10.3390/su131911029
- Quantifying the Relationship between Soil Organic Carbon and Soil Color in Nebraska (2022), https://digitalcommons.unl.edu/appscitheses/2/ — NASIS paired Munsell and SOC; regional differences.
- USDA NCSS Lab Data Mart, https://www.nrcs.usda.gov/resources/data-and-reports/ncss-soil-characterization-data-lab-data-mart — verify horizon-level field colour/lab joins, dry/moist status, analytical methods and access rights.
- ESDAC LUCAS 2009, https://esdac.jrc.ec.europa.eu/content/lucas-2009-topsoil-data — SOC and spectral measurements; verify reflectance/absorbance representation, wavelengths, units and licensing before deriving CIE Lab with declared illuminant/observer. Spectral lab data are not smartphone images.

Proposed external experiment: acquire approved snapshot; document version, hashes, rights, depth, moisture, methods and units; join measured SOC to matching observations; define fixed external training and validation groups by site/region; construct per-colour median SOC and spread only where sample support exists, or fit continuous Lab; freeze external model before ECHO assessment. Assess performance on shared ECHO observations without tuning on them. If later adapting to ECHO, use nested group-aware validation and a fresh independent cohort. Treat dry/moist and spectral/photo domain shift explicitly. No production lookup or claims of independent validation until verified. External data acquisition, transfer experiments, uncertainty, final model packaging and pilot enablement are separate follow-on stages.
