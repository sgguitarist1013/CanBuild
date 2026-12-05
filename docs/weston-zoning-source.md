# Weston dated base zoning reference

The Town's published map is linked from the [Zoning By-law & Map page](https://www.westonma.gov/275/Zoning-By-law-Map). Despite the literal URL suffix, its legend states that the map includes amendments through October 15, 2026. The map is a dated reference, not a representation of the current bylaw or local overlay clearance.

The checked-in raster contains only recognized main-map zoning fills from the specified source fingerprint. The GDAL PDF layer selector leaves out separately registered insets and cartographic legend. White, ambiguous gray, roads, boundaries, and other unclassified pixels stay unclassified. Rebuild with system GDAL and NumPy: `python3 scripts/extract_weston_zoning.py official.pdf static_data/weston_oct2026_zoning.bin.gz`.

The exact MassGIS fee parcel, not a geocoded street point, is used. A single recognized fill must cover at least 94% of the parcel and 88% of the parcel plus its two-pixel exterior margin, include its representative point, and have no competing recognized fill in the buffered parcel. The results intentionally have limited coverage. A positive control is 3 Georgian Road (Residence B); 190 North Avenue, 358 Boston Post Road, and ambiguous shading without a unique palette entry must not be interpreted as whole-parcel matches.
