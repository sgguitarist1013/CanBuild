"""Extract named high-confidence fills from the exact official Weston GeoPDF.

Run with system Python (GDAL/NumPy). The runtime uses only the dated, indexed
main-map image, excluding the independently registered insets and PDF legend.
"""
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from osgeo import gdal

PDF_SHA = "5a5f187fa8ba968706d96911a60cd325920d480953de2f5e3146681eed825c10"
# White is not a district: Residence A and Multiple Dwelling A both appear
# white, and white is also used in cartography. Grey is likewise excluded.
RGB = [(211, 255, 190), (85, 255, 0), (56, 168, 0), (255, 255, 115),
       (255, 190, 190), (255, 127, 127), (223, 115, 255), (132, 0, 168), (245, 202, 122)]


def main(pdf, output):
    if hashlib.sha256(Path(pdf).read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError("Unexpected Weston source")
    gdal.UseExceptions()
    with tempfile.TemporaryDirectory() as temp:
        main_map = str(Path(temp) / "main.tif")
        subprocess.run(["gdal_translate", "-q", "-oo", "LAYERS=Town_Zoning.Image", pdf, main_map],
                       check=True)
        doc = gdal.Open(main_map)
        if (doc.RasterXSize, doc.RasterYSize, doc.RasterCount) != (3300, 5100, 3):
            raise ValueError("Unexpected Weston raster")
        image = doc.ReadAsArray().astype(np.int16)
        codes = np.zeros(image.shape[1:], dtype=np.uint8)
        for idx, color in enumerate(RGB, 1):
            key = np.max(np.abs(image - np.asarray(color)[:, None, None]), axis=0) <= 1
            if np.any(codes[key]):
                raise ValueError("Ambiguous palette")
            codes[key] = idx
        src = gdal.GetDriverByName("MEM").Create("", doc.RasterXSize, doc.RasterYSize, 1, gdal.GDT_Byte)
        src.SetGeoTransform(doc.GetGeoTransform())
        src.SetProjection(doc.GetProjection())
        src.GetRasterBand(1).WriteArray(codes)
        src.GetRasterBand(1).SetNoDataValue(0)
        dst = gdal.Warp("", src, format="MEM", dstSRS="EPSG:3857", xRes=3.5, yRes=3.5,
                        resampleAlg="near", targetAlignedPixels=True, srcNodata=0, dstNodata=0)
        header = {"source_sha256": PDF_SHA, "crs": "EPSG:3857", "affine": dst.GetGeoTransform(),
                  "width": dst.RasterXSize, "height": dst.RasterYSize}
        payload = json.dumps(header, separators=(",", ":")).encode() + b"\n" + dst.ReadAsArray().tobytes()
        Path(output).write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
        print(header, len(Path(output).read_bytes()))


if __name__ == "__main__":
    main(*sys.argv[1:])
