"""Read Overture Maps data for a small area straight from its public S3 bucket.

Overture publishes each release as GeoParquet files plus a STAC index listing every
file's bounding box. We use the index to pick the few files that touch our area and
ask pyarrow for just the rows inside it, so a city takes seconds rather than a
download of the whole planet. No account is needed.

Overture data: https://overturemaps.org (places theme: CDLA Permissive 2.0).
"""
from __future__ import annotations

import io
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.parquet as pq
import requests
import urllib3.util.connection
from pyarrow import fs

urllib3.util.connection.HAS_IPV6 = False  # see ee_common.py: IPv6 to Google/AWS can hang here

STAC = "https://stac.overturemaps.org"
THEME_OF = {"place": "places", "building": "buildings", "segment": "transportation"}


def latest_release() -> str:
    return requests.get(f"{STAC}/catalog.json", timeout=60).json()["latest"]


def _overlaps(box: list[float]) -> pc.Expression:
    xmin, ymin, xmax, ymax = box
    return ((pc.field("bbox", "xmin") < xmax) & (pc.field("bbox", "xmax") > xmin)
            & (pc.field("bbox", "ymin") < ymax) & (pc.field("bbox", "ymax") > ymin))


def files_for(kind: str, release: str, box: list[float]) -> list[str]:
    """bucket/key paths of the release's files of this kind that touch the box."""
    raw = requests.get(f"{STAC}/{release}/collections.parquet", timeout=120).content
    index = pq.read_table(io.BytesIO(raw))
    hits = index.filter((pc.field("collection") == kind) & (pc.field("type") == "Feature") & _overlaps(box))
    return [a["aws"]["alternate"]["s3"]["href"][len("s3://"):] for a in hits.column("assets").to_pylist()]


def fetch(kind: str, box: list[float], out: Path, release: str | None = None) -> tuple[pa.Table, str]:
    """Every feature of `kind` whose bounding box overlaps `box`; also saved to `out` as Parquet."""
    release = release or latest_release()
    paths = files_for(kind, release, box)
    if not paths:
        raise SystemExit(f"Overture {release} has no {kind} files covering {box}")
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", connect_timeout=30, request_timeout=120)
    table = ds.dataset(paths, filesystem=s3, format="parquet").to_table(filter=_overlaps(box))
    table = table.replace_schema_metadata({**(table.schema.metadata or {}), b"overture_release": release.encode()})
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, out, compression="zstd")
    return table, release
