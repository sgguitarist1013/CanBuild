# Cambridge municipal parcel identity

For addresses that explicitly name Cambridge, PlotDocket first checks the city's
Master Address Points and joins the exact civic label to an exact FY2027
municipal map-lot polygon. It independently matches the FY2027 assessor land
area by the same map-lot when available. Otherwise area is approximate GIS only,
not a survey or evidence of eligibility. One parcel may contain more than one
official address. A requested range requires the official range or both exact
endpoints on the same parcel, with the point(s) near the parcel boundary or
inside. An address point is not a dwelling, and no building, ownership, sales
conclusion or legal unit total follows from an identity-only match. Later source
checks must still establish those facts independently.

Cambridge's official base zoning ArcGIS feed is also published in its City GIS
data dictionary. PlotDocket uses a small query envelope and checks the returned
unsimplified district polygons over the exact selected parcel. It falls back to
the City's Socrata polygon feed only for an unavailable or malformed response;
a valid mixed-district result does not trigger a search for a different label.
Neither feed closes overlay, amendment, occupancy or financial checks.
