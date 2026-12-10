"""Build one list of Lahore's schools from three sources.

  1. OpenStreetMap        (data/osm/schools_lahore.csv, made by osm_inputs.py)
  2. Overture Maps places (downloaded into data/overture/ the first time, or with --refresh)
  3. Punjab's government school register, with positions, as compiled by Data Darbar
     (data/darbar/schools_pk.parquet, downloaded by hand from DARBAR_URL below)

Usage:
    python scripts/schools.py [--refresh]

The register is the authority for government schools: every register school becomes one row,
and OpenStreetMap or Overture entries for the same school are folded into it. Everything else
comes from OpenStreetMap and Overture, which are mostly private schools.

Writes to data/schools/:
  schools_lahore.csv / .geojson   one row per school, with sector, level, gender and source(s)
  merged_pairs.csv                every pair treated as the same school, for checking by eye
  manifest.json                   counts, rules, sources and licences

OpenStreetMap: © OpenStreetMap contributors, ODbL. Overture places: CDLA Permissive 2.0.
Register: Hiba Sameen / Data Darbar (compilation CC BY 4.0); Punjab positions from the 2017
AEPAM public-school layer; the provincial register states no licence.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from matplotlib.path import Path as Polygon
from pyproj import Transformer
from scipy.spatial import cKDTree

import overture
from grids import CRS, LAHORE_BOX
from osm_inputs import read_poly

ROOT = Path(__file__).resolve().parent.parent
OSM_SCHOOLS = ROOT / "data" / "osm" / "schools_lahore.csv"
PAKISTAN_POLY = ROOT / "data" / "osm" / "pakistan.poly"
OVERTURE_DIR = ROOT / "data" / "overture"
REGISTER = ROOT / "data" / "darbar" / "schools_pk.parquet"
DARBAR_URL = "https://darbar.adaad.org/datasets/schools-pk/"
OUT_DIR = ROOT / "data" / "schools"

MIN_CONFIDENCE = 0.5      # Overture's own score for how likely the place is real and correctly placed
SAME_SOURCE_M = 100       # two Overture entries this close with matching names are one school
CROSS_SOURCE_M = 150      # entries from different sources this close with matching names are one school
UNNAMED_M = 50            # an unnamed (or just "Govt School") entry this close to a school is the same one
SHARED_POINT = 3          # this many Overture places at one exact point means the point is approximate

SCHOOL_PATH = ["education", "place_of_learning", "school"]
NAME_OK = {"education", "educational_service", "campus_building", "day_care_preschool", "college_university",
           "religious_organization", None}
SCHOOL_WORD = re.compile(r"school|سکول|اسکول|montessori|grammar|kindergarten|madrass?a|مدرسہ", re.I)
TUITION_WORD = re.compile(r"acad[e]?my|tuition|coaching|training|bootcamp|consultant|institute|students|test prep", re.I)
UNIVERSITY = re.compile(r"school of (science|engineering|economics|business|law|medicine|management|accountancy|"
                        r"art|design|architecture|nursing|pharmacy|humanities|social|computer|information)", re.I)
GOV_NAME = re.compile(r"\b(govt\.?|government|gov|gg?(hs|hss|ps|es|ms|mps)|cdg|fg|federal government|"
                      r"cantonment board)\b|سرکاری|گورنمنٹ", re.I)

# Words that say nothing about which school it is.
GENERIC = {"school", "schools", "system", "the", "campus", "branch", "of", "and", "for", "lahore", "pvt", "ltd",
           "private", "limited", "sr", "jr", "junior", "senior", "secondary", "high", "higher", "elementary",
           "primary", "middle", "model", "public", "english", "medium", "no", "sec", "hr", "pak", "pakistan",
           "newly", "upgraded", "ex", "mcl", "exmcl", "cdg", "city", "district"}
GOVT = {"government": "govt", "gov": "govt", "g": "govt"}
# The register writes school types as initials: GGHS = Government Girls High School.
ABBR = {"ghs": ["govt", "high"], "gghs": ["govt", "girls", "high"], "ghss": ["govt", "higher"],
        "gghss": ["govt", "girls", "higher"], "gps": ["govt", "primary"], "ggps": ["govt", "girls", "primary"],
        "ges": ["govt", "elementary"], "gges": ["govt", "girls", "elementary"], "gms": ["govt", "middle"],
        "ggms": ["govt", "girls", "middle"], "gmps": ["govt", "mosque", "primary"]}
GENDER = {"girls", "boys"}
# Words shared by many unrelated schools (and place names): matching on these alone is not enough.
COMMON = {"grammar", "learning", "islamia", "islamic", "science", "sciences", "academy", "foundation",
          "education", "educational", "international", "national", "standard", "modern", "new", "star", "stars",
          "ideal", "future", "bright", "smart", "little", "kids", "children", "montessori", "cambridge", "oxford",
          "early", "years", "research", "global", "united", "college", "institute", "centre", "center", "house",
          "home", "garden", "town", "colony", "road", "main", "block", "phase", "society", "scheme", "park", "govt",
          "muslim", "iqbal", "quaid", "jinnah", "allama", "nursery", "girl", "boy", "dar", "e", "ul", "mosque",
          "special", "comprehensive", "pilot", "central", "pura", "abad", "pind", "kot", "chak", "nagar", "mandi",
          "bazar", "bagh", "gate", "shah", "ali", "din", "muhammad", "mohammad", "sharif", "khurd", "kalan", "wala",
          "wali", "mohalla", "mohallah", "street", "gali", "sadar", "sadr", "cantt"} | GENDER
UPPER = set(ABBR) | {"mcl", "cdg", "fg", "ii", "iii", "iv", "ex"}


# ---------------------------------------------------------------- names

def words(name: str) -> list[str]:
    out: list[str] = []
    for w in re.findall(r"[^\W_]+", name.lower().replace("&", " and ")):
        w = GOVT.get(w, w)
        out += ABBR.get(w, [w])
    return [w for w in out if w not in GENERIC]


def gender_conflict(wa: list[str], wb: list[str]) -> bool:
    ga, gb = GENDER & set(wa), GENDER & set(wb)
    return bool(ga and gb and not ga & gb)


def genders_differ(a: dict, b: dict) -> bool:
    """Girls' vs boys' school, from the register's gender field or else the name."""
    ga = a["gender"] or name_gender(a["name"])
    gb = b["gender"] or name_gender(b["name"])
    return bool(ga and gb and ga != gb)


def is_generic(name: str) -> bool:
    """True for names like 'Govt Primary School' that do not say which school it is."""
    return not [w for w in words(name) if w not in COMMON]


def same_name(a: str, b: str) -> bool:
    """Match names of the same school, allowing typos ('Baeconhouse'), campus suffixes,
    register initials ('GGHS' = Govt Girls High School) and split words ('Baghban Pura').

    Most of the shorter name must match, and the match must include a distinctive word
    (or two short ones, like 'M.Q.'), so 'MUSA Grammar' never matches 'Lahore Grammar'.
    A girls' school never matches a boys' school.
    """
    wa, wb = words(a), words(b)
    if gender_conflict(wa, wb):
        return False
    ta, tb = set(wa) - GENDER, set(wb) - GENDER
    if not ta or not tb:
        return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.85
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    matched = [s for s in small if any(SequenceMatcher(None, s, t).ratio() >= 0.85 for t in big)]
    distinctive = [m for m in matched if m not in COMMON]
    if len(matched) / len(small) >= 0.6 and (any(len(m) >= 3 for m in distinctive) or len(distinctive) >= 2):
        return True
    ca = "".join(w for w in wa if w not in COMMON)
    cb = "".join(w for w in wb if w not in COMMON)
    return min(len(ca), len(cb)) >= 6 and (ca in cb or cb in ca or SequenceMatcher(None, ca, cb).ratio() >= 0.85)


def pretty(name: str) -> str:
    """'GGHS AZIZ-I-MILLAT SANDA (EX-MCL)' -> 'GGHS Aziz-I-Millat Sanda (EX-MCL)'."""
    return re.sub(r"[A-Za-z]+", lambda m: m[0].upper() if m[0].lower() in UPPER else m[0].capitalize(), name)


def name_gender(name: str) -> str:
    g = GENDER & set(words(name))
    return g.pop().removesuffix("s") if len(g) == 1 else ""


# ---------------------------------------------------------------- sources

def row(**kw) -> dict:
    base = {"id": "", "name": "", "official_name": "", "name_ur": "", "type": "school", "sector": "",
            "gender": "", "emis": "", "source": "", "osm_ref": "", "overture_id": "", "overture_category": "",
            "confidence": "", "location": "point", "lat": 0.0, "lon": 0.0}
    return {**base, **kw}


def osm_schools() -> list[dict]:
    rows = list(csv.DictReader(open(OSM_SCHOOLS, encoding="utf-8")))
    return [row(id=f"osm:{r['osm_type']}/{r['osm_id']}", name=r["name"], name_ur=r["name_ur"],
                type="preschool" if r["amenity"] == "kindergarten" else "school", source="osm",
                osm_ref=f"{r['osm_type']}/{r['osm_id']}", location="outline" if r["outline"] == "True" else "point",
                lat=float(r["lat"]), lon=float(r["lon"])) for r in rows]


def overture_school_type(r: dict) -> str | None:
    """'school', 'high_school', 'preschool', ... if this Overture place is a school, else None."""
    if r.get("operating_status") == "permanently_closed" or (r.get("confidence") or 0) < MIN_CONFIDENCE:
        return None
    name = ((r.get("names") or {}).get("primary") or "").strip()
    tax = r.get("taxonomy") or {}
    path, primary = tax.get("hierarchy") or [], tax.get("primary")
    if (TUITION_WORD.search(name) and not SCHOOL_WORD.search(name)) or UNIVERSITY.search(name):
        return None
    if path[:3] == SCHOOL_PATH:
        return path[3] if len(path) > 3 else "school"
    if primary in NAME_OK and SCHOOL_WORD.search(name):
        return "preschool" if primary == "day_care_preschool" else "school"
    return None


def overture_schools(refresh: bool) -> tuple[list[dict], str]:
    cached = sorted(OVERTURE_DIR.glob("places_lahore_*.parquet"))
    if cached and not refresh:
        path = cached[-1]
        table = pq.read_table(path)
        release = path.stem.removeprefix("places_lahore_")
    else:
        release = overture.latest_release()
        table, release = overture.fetch("place", LAHORE_BOX, OVERTURE_DIR / f"places_lahore_{release}.parquet", release)
    rows = table.to_pylist()
    at_point: dict[tuple[float, float], int] = {}
    for r in rows:
        key = (round(r["bbox"]["xmin"], 6), round(r["bbox"]["ymin"], 6))
        at_point[key] = at_point.get(key, 0) + 1
    out = []
    for r in rows:
        kind = overture_school_type(r)
        if kind is None:
            continue
        b = r["bbox"]
        names = r.get("names") or {}
        common = dict(names.get("common") or [])          # a Parquet map arrives as (key, value) pairs
        shared = at_point[(round(b["xmin"], 6), round(b["ymin"], 6))] >= SHARED_POINT
        out.append(row(id=f"overture:{r['id']}", name=(names.get("primary") or "").strip(),
                       name_ur=(common.get("ur") or "").strip(), type=kind, source="overture",
                       overture_id=r["id"], overture_category=(r.get("taxonomy") or {}).get("primary") or "",
                       confidence=round(r["confidence"], 3), location="approximate" if shared else "point",
                       lat=(b["ymin"] + b["ymax"]) / 2, lon=(b["xmin"] + b["xmax"]) / 2))
    return out, release


def register_schools() -> tuple[list[dict], str]:
    """Punjab government schools inside the Lahore box, from Data Darbar's compilation."""
    if not REGISTER.exists():
        raise SystemExit(f"Missing {REGISTER.relative_to(ROOT)}. Download schools_pk.parquet from {DARBAR_URL}")
    W, S, E, N = LAHORE_BOX
    cols = ["school_id", "province", "district", "name", "level_std", "gender", "lat", "lng", "has_coords",
            "coord_precision", "release"]
    rows = [r for r in pq.read_table(REGISTER, columns=cols).to_pylist()
            if r["province"] == "Punjab" and r["has_coords"] and W <= r["lng"] <= E and S <= r["lat"] <= N]
    release = max(r["release"] for r in rows).isoformat()
    return [row(id=f"emis:{r['school_id']}", name=pretty(r["name"]), official_name=r["name"],
                type=f"{r['level_std']}_school" if r["level_std"] else "school", sector="government",
                gender=(r["gender"] or "").lower().removesuffix("s").replace("unknown", ""), emis=r["school_id"],
                source="govt", location="point" if r["coord_precision"] == "school" else "approximate",
                lat=r["lat"], lon=r["lng"]) for r in rows], release


# ---------------------------------------------------------------- merging

def xy(rows: list[dict], to_utm: Transformer) -> np.ndarray:
    x, y = to_utm.transform([r["lon"] for r in rows], [r["lat"] for r in rows])
    return np.column_stack([x, y])


def dedupe_overture(rows: list[dict], to_utm: Transformer, pairs: list[dict]) -> list[dict]:
    """Collapse Overture entries for the same school; keep the most confident one."""
    pts = xy(rows, to_utm)
    parent = list(range(len(rows)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in cKDTree(pts).query_pairs(SAME_SOURCE_M):
        # Two approximate points are usually different campuses of one chain parked at the same spot.
        if rows[i]["location"] == rows[j]["location"] == "approximate":
            continue
        if same_name(rows[i]["name"], rows[j]["name"]):
            parent[root(i)] = root(j)
            pairs.append({"kind": "overture+overture", "a": rows[i]["name"], "b": rows[j]["name"],
                          "metres": round(float(np.hypot(*(pts[i] - pts[j]))))})
    best = {}
    for i, r in enumerate(rows):
        k = root(i)
        if k not in best or r["confidence"] > best[k]["confidence"]:
            best[k] = r
    return list(best.values())


def link(base: list[dict], new: list[dict], to_utm: Transformer, loose_if_govt: bool) -> dict[int, tuple[int, float]]:
    """For each entry in `new`, the nearest entry in `base` (within CROSS_SOURCE_M) that is the same school.

    Same school = matching names, or an unnamed entry within UNNAMED_M. With loose_if_govt, a
    generic government name ('Govt Primary School') within UNNAMED_M also counts.
    """
    tree = cKDTree(xy(base, to_utm))
    found = {}
    for i, p in enumerate(xy(new, to_utm)):
        n = new[i]["name"]
        for j in sorted(tree.query_ball_point(p, CROSS_SOURCE_M), key=lambda j: np.hypot(*(tree.data[j] - p))):
            d = float(np.hypot(*(tree.data[j] - p)))
            b = base[j]["name"]
            if genders_differ(base[j], new[i]):
                continue
            vague = not n or not b or (loose_if_govt and is_generic(n) and GOV_NAME.search(n))
            if (n and b and same_name(b, n)) or (vague and d <= UNNAMED_M):
                found[i] = (j, d)
                break
    return found


def join_sources(*sources: str) -> str:
    have = {s for src in sources for s in src.split("+") if s}
    return "+".join(s for s in ("osm", "overture", "govt") if s in have)


def merge(osm: list[dict], ov: list[dict], to_utm: Transformer, pairs: list[dict]) -> list[dict]:
    """Attach each Overture school to the OSM school it duplicates, if any; the rest are added as new."""
    found = link(osm, ov, to_utm, loose_if_govt=False)
    out = [dict(o) for o in osm]
    for i, (j, d) in found.items():
        o, r = out[j], ov[i]
        pairs.append({"kind": "osm+overture", "a": o["name"] or "(unnamed in OSM)", "b": r["name"], "metres": round(d)})
        o["source"] = join_sources(o["source"], r["source"])
        o["overture_id"] = o["overture_id"] or r["overture_id"]
        o["overture_category"] = o["overture_category"] or r["overture_category"]
        o["confidence"] = max(o["confidence"] or 0, r["confidence"])
        o["name"] = o["name"] or r["name"]
        if o["type"] == "school" and r["type"] not in ("school", "private_school", "public_school"):
            o["type"] = r["type"]          # Overture often knows the level (high, elementary, preschool)
    return out + [r for i, r in enumerate(ov) if i not in found]


def add_register(reg: list[dict], others: list[dict], to_utm: Transformer, pairs: list[dict]) -> list[dict]:
    """Fold OSM/Overture entries into the register school they describe; keep the rest as they are."""
    found = link(reg, others, to_utm, loose_if_govt=True)
    groups: dict[int, list[dict]] = {}
    for i, (j, d) in found.items():
        groups.setdefault(j, []).append(others[i])
        pairs.append({"kind": f"govt+{others[i]['source']}", "a": reg[j]["official_name"],
                      "b": others[i]["name"] or "(unnamed)", "metres": round(d)})
    out = []
    for j, g in enumerate(reg):
        s = dict(g)
        matches = groups.get(j, [])
        osm_rows = sorted((m for m in matches if "osm" in m["source"]), key=lambda m: m["location"] != "outline")
        ov_rows = [m for m in matches if "overture" in m["source"]]
        # Position: an OSM outline or point beats the 2017 register point, which beats Overture.
        if osm_rows:
            s.update(lat=osm_rows[0]["lat"], lon=osm_rows[0]["lon"], location=osm_rows[0]["location"])
        elif s["location"] == "approximate" and ov_rows and ov_rows[0]["location"] == "point":
            s.update(lat=ov_rows[0]["lat"], lon=ov_rows[0]["lon"], location="point")
        named = [m["name"] for m in osm_rows + ov_rows if m["name"] and not is_generic(m["name"])]
        s["name"] = named[0] if named else s["name"]
        s["name_ur"] = next((m["name_ur"] for m in matches if m["name_ur"]), "")
        s["source"] = join_sources(s["source"], *(m["source"] for m in matches))
        s["osm_ref"] = next((m["osm_ref"] for m in matches if m["osm_ref"]), "")
        s["overture_id"] = next((m["overture_id"] for m in matches if m["overture_id"]), "")
        s["overture_category"] = next((m["overture_category"] for m in matches if m["overture_category"]), "")
        s["confidence"] = max((m["confidence"] for m in matches if m["confidence"] != ""), default="")
        out.append(s)
    for i, o in enumerate(others):
        if i not in found:
            o = dict(o)
            o["sector"] = "government_unlisted" if GOV_NAME.search(o["name"]) else "private_or_unknown"
            o["gender"] = name_gender(o["name"])
            out.append(o)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="download Overture places again")
    args = ap.parse_args()
    if not OSM_SCHOOLS.exists():
        raise SystemExit("Run scripts/osm_inputs.py first: it makes data/osm/schools_lahore.csv")
    to_utm = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    pairs: list[dict] = []

    reg, reg_release = register_schools()
    osm = osm_schools()
    ov_raw, release = overture_schools(args.refresh)
    ov = dedupe_overture(ov_raw, to_utm, pairs)
    schools = add_register(reg, merge(osm, ov, to_utm, pairs), to_utm, pairs)

    # The Lahore box crosses the border; keep schools on the Pakistan side (Geofabrik's boundary).
    pts = np.array([[s["lon"], s["lat"]] for s in schools])
    inside = np.zeros(len(pts), bool)
    for ring, hole in read_poly(PAKISTAN_POLY):
        hit = Polygon(ring).contains_points(pts)
        inside = inside & ~hit if hole else inside | hit
    across_border = int((~inside).sum())
    schools = [s for s, ok in zip(schools, inside) if ok]
    schools.sort(key=lambda s: (s["sector"] != "government", s["name"] == "", s["name"].lower()))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cols = list(row())
    with open(OUT_DIR / "schools_lahore.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for s in schools:
            w.writerow({**s, "lat": round(s["lat"], 6), "lon": round(s["lon"], 6)})
    geojson = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(s["lon"], 6), round(s["lat"], 6)]},
         "properties": {k: s[k] for k in cols if k not in ("lat", "lon")}} for s in schools]}
    (OUT_DIR / "schools_lahore.geojson").write_text(json.dumps(geojson, ensure_ascii=False), encoding="utf-8")
    with open(OUT_DIR / "merged_pairs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["kind", "a", "b", "metres"])
        w.writeheader()
        w.writerows(pairs)

    count = lambda **kw: sum(all(s[k] == v for k, v in kw.items()) for s in schools)  # noqa: E731
    by_sector = {k: count(sector=k) for k in ("government", "government_unlisted", "private_or_unknown")}
    matched_reg = sum(s["source"] != "govt" for s in schools if s["sector"] == "government")
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "box_lonlat": LAHORE_BOX,
        "sources": {
            "openstreetmap": {"file": OSM_SCHOOLS.name, "count": len(osm), "licence": "ODbL 1.0",
                              "attribution": "© OpenStreetMap contributors"},
            "overture": {"release": release, "selected": len(ov_raw), "after_own_duplicates": len(ov),
                         "licence": "CDLA Permissive 2.0", "attribution": "Overture Maps Foundation"},
            "government_register": {
                "file": REGISTER.name, "url": DARBAR_URL, "release": reg_release, "in_box": len(reg),
                "matched_to_osm_or_overture": matched_reg,
                "attribution": "Hiba Sameen / Data Darbar, Pakistan government schools with positions and "
                               "provenance; Punjab positions from the 2017 AEPAM public-school layer (PIE)",
                "licence": "Compilation CC BY 4.0; the provincial register states no licence "
                           "(fine for this non-commercial project with attribution)"},
        },
        "rules": {"min_overture_confidence": MIN_CONFIDENCE, "same_source_m": SAME_SOURCE_M,
                  "cross_source_m": CROSS_SOURCE_M, "unnamed_or_generic_m": UNNAMED_M,
                  "overture_school_path": " > ".join(SCHOOL_PATH),
                  "also_if_named_like_a_school": sorted(c for c in NAME_OK if c),
                  "position_priority": "OSM outline > OSM point > register (2017) > Overture"},
        "result": {"schools": len(schools), **by_sector, "dropped_across_border": across_border,
                   "approximate_locations": count(location="approximate")},
        "notes": ["sector = government: in the Punjab register. government_unlisted: the name says government "
                  "but it is not in the register (e.g. federal or cantonment schools, or a missed match). "
                  "private_or_unknown: everything else, mostly private.",
                  f"location = 'approximate' when {SHARED_POINT}+ Overture places share the exact point, or the "
                  "register placed the school at a settlement or tehsil centre.",
                  "Private schools come only from OSM and Overture, so small private schools are still missed."],
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Register ({reg_release}): {len(reg)} government schools in the box, {matched_reg} also in OSM/Overture")
    print(f"Overture {release}: {len(ov_raw)} schools selected, {len(ov)} after merging its own duplicates")
    print(f"OpenStreetMap: {len(osm)} schools")
    print(f"Combined: {len(schools)} schools in Pakistan: {by_sector['government']} government (register), "
          f"{by_sector['government_unlisted']} government by name only, {by_sector['private_or_unknown']} "
          f"private or unknown; {across_border} across the border dropped")
    print(f"Saved data/schools/schools_lahore.csv, .geojson, merged_pairs.csv ({len(pairs)} pairs), manifest.json")


if __name__ == "__main__":
    main()
