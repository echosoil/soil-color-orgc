# ECHOREPO photo analysis

POST raw PNG bytes to /api/v1/analyze?echorepo=true through the existing
authenticated HTTPS pilot edge. Keep its rate limits, privacy controls and
upload limits. Use a dedicated authenticated client identity. No remote URL
fetching, sample identifiers or account information are needed. The same
admission queue, non-caching response, orientation handling and default
soil selection apply. Requests with carbon=true or a texture return 422.

The echorepo-colour-v1 JSON object includes status, scientific_status,
reference_sha256, lab, munsell, delta_e_2000 and warnings. Colour fields may
be null. Review and insufficient_soil_pixels are meaningful quality outcomes.
Never use a preview as a laboratory result. Clients must reject unrecognised
schemas and avoid automatic retries on 429 or 503.

Deploy the server before enabling the companion in echorepo-lite. Test a
synthetic PNG, verify the reference digest and compare with ordinary colour
analysis on the identical PNG. Browser conversion can change colour profiles.
Disable the ECHOREPO feature before rolling back to a server without this view.
