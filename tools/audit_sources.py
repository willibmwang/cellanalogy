"""Print a reproducible source inventory. Cache public files outside the repo."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen


# Accession, investigator calibration UUID, metadata file and scores file
ASSAYS = {
    "BRCA1": ("00000097-0-2", "81193a37-6dc8-4eb4-897d-27e72ffa7426", "meta.json", "scores.csv"),
    "MSH2": ("00000050-a-1", "a37f8bdc-d7a8-49fd-912c-e63a779ec062", "00000050-a-1.json", "00000050-a-1.csv"),
    "PTEN": ("00000054-a-1", "a4a27d11-bf66-4446-82c2-91184ad4bee6", "00000054-a-1.json", "00000054-a-1.csv"),
}
BOUNDS = {
    "BRCA1": {"Functional": [-0.748, None, True, False],
              "Intermediate": [-1.328, -0.748, False, False],
              "Non-functional": [None, -1.328, False, True]},
    "MSH2": {"Loss of function": [0.0, None, False, False],
             "WT-like": [None, 0.0, False, False]},
    "PTEN": {"Truncation-like": [None, -2.13, False, True],
             "Hypomorphic": [-2.13, -1.11, True, False],
             "WT-like": [-1.11, 89.0, True, True],
             "Greater than WT": [89.0, None, False, False]},
}
PINS = {
    "00000050-a-1.csv": "83b2a4a6692b32b7f14b89589eb858ceb5aae2e5941065b387be058adca2e1b9",
    "00000054-a-1.csv": "16764c9b4afed9f7507bb8e615fdcd703329f3145108a8c28bdf0b1c60f076e7",
    "civic.tsv": "375121f5363822913a067fe75dc47355b2e8b7393ddde965b10d775f230b06fe",
    "civic26.tsv": "f0939052f19ee64154061ed6183a9cdc1e406a96db90fccce14fcddcda427d08",
    "scores.csv": "906dc152f28b4c8261e4e532a03c9c42f2e45e211aa3ada12e3c826c151580ec",
}
GROUP = ("molecular_profile_id", "doid", "therapies", "therapy_interaction_type")
EIDS = ("99", "1398", "1405", "1413", "5960", "4755", "4762", "4189", "413")
FIELDS = ("molecular_profile", "disease", "therapies", "evidence_level", "citation_id")


def load(cache, filename, url):
    path = cache / filename
    if path.exists():
        data = path.read_bytes()
    else:
        with urlopen(url, timeout=90) as response:
            data = response.read()
    if filename in PINS and hashlib.sha256(data).hexdigest() != PINS[filename]:
        raise ValueError(f"{filename} differs from the pinned release")
    if not path.exists():
        path.write_bytes(data)
    return data.decode("utf-8")


def eligible(r):
    return (r["evidence_status"] == "accepted" and r["is_flagged"] == "false"
            and r["evidence_type"] == "Predictive" and r["variant_origin"] == "Somatic"
            and r["evidence_level"] in {"A", "B"} and r["source_type"] == "PubMed"
            and all(r[k] for k in ("doid", "therapies", "citation_id")))


def civic(cache, records):
    report = {"group_fields": GROUP}
    releases, pools = [], []
    for year, name in (("2025", "civic.tsv"), ("2026", "civic26.tsv")):
        stamp = f"01-Dec-{year}"
        url = f"https://civicdb.org/downloads/{stamp}/{stamp}-ClinicalEvidenceSummaries.tsv"
        source = io.StringIO(load(cache, name, url))
        rows = list(csv.DictReader(source, delimiter="\t", quoting=csv.QUOTE_NONE))
        full = {r["evidence_id"]: r for r in rows}
        if len(full) != len(rows):
            raise ValueError(f"Duplicate CIViC ID in {year}")
        selected = {key: r for key, r in full.items() if eligible(r)}
        groups = defaultdict(set)
        for r in selected.values():
            groups[tuple(r[k] for k in GROUP)].add(r["citation_id"])
        report[year] = dict(url=url, sha256=PINS[name], rows=len(rows), eligible=len(selected),
                            groups=len(groups), multi_pmid_groups=sum(len(g) >= 2 for g in groups.values()),
                            directions=Counter(r["evidence_direction"] for r in selected.values()))
        releases.append(full)
        pools.append(selected)

    old, new = pools
    kept = old.keys() & new.keys()
    labels = ("evidence_direction", "significance")
    report["delta"] = dict(entered=len(new.keys() - old.keys()), left=len(old.keys() - new.keys()),
                           absent_from_2025=len(new.keys() - releases[0].keys()), retained=len(kept),
                           label_changed=sum(any(old[i][k] != new[i][k] for k in labels) for i in kept))
    old_row, new_row = old["1406"], new["1406"]
    report["E1406"] = {"2025": {k: old_row[k] for k in labels}, "2026": {k: new_row[k] for k in labels},
                       "label_changed": any(old_row[k] != new_row[k] for k in labels),
                       "same_statement": old_row["evidence_statement"] == new_row["evidence_statement"],
                       "same_pmid": old_row["citation_id"] == new_row["citation_id"]}
    # Demonstrations also need additional evidence levels outside the A/B candidate pool.
    for eid in EIDS:
        records["E" + eid] = {k: releases[1][eid][k] for k in FIELDS}
    return report


def inside(score, low, high, closed_low, closed_high):
    if low is not None:
        lower = Decimal(str(low))
        if score < lower or (score == lower and not closed_low):
            return False
    if high is not None:
        upper = Decimal(str(high))
        if score > upper or (score == upper and not closed_high):
            return False
    return True


def mavedb(cache, records, gene):
    suffix, uuid, meta_name, scores_name = ASSAYS[gene]
    urn = f"urn:mavedb:{suffix}"
    url = f"https://api.mavedb.org/api/v1/score-sets/{urn}"
    meta = json.loads(load(cache, meta_name, url))
    cal, = (c for c in meta["scoreCalibrations"] if c["urn"] == f"urn:mavedb:calibration-{uuid}")
    target, = meta["targetGenes"]
    if (meta["urn"] != urn or meta["license"]["shortName"] != "CC0" or target["name"] != gene
            or not cal["investigatorProvided"] or cal["title"] != "Investigator-provided functional classes"):
        raise ValueError(f"{gene} score set or calibration changed")
    classes = cal["functionalClassifications"]
    bounds = {c["label"]: [*c["range"], c["inclusiveLowerBound"], c["inclusiveUpperBound"]] for c in classes}
    if bounds != BOUNDS[gene]:
        raise ValueError(f"{gene} calibration bounds changed")

    rows = list(csv.DictReader(io.StringIO(load(cache, scores_name, url + "/scores"))))
    index = {r["accession"]: r for r in rows}
    if len(rows) != len(index) or len(rows) != meta["numVariants"]:
        raise ValueError(f"{gene} count mismatch")
    counts, missing, flags = Counter({label: 0 for label in bounds}), 0, Counter()
    for r in rows:
        if r["score"] == "NA":
            missing += 1
            continue
        score = Decimal(r["score"])
        matching = [label for label, interval in bounds.items() if inside(score, *interval)]
        if len(matching) != 1:
            raise ValueError(f"Ambiguous or unmapped score in {r['accession']}")
        counts[matching[0]] += 1
        if "High_conf" in r:
            flags[r["High_conf"]] += 1
    if counts != {c["label"]: c["variantCount"] for c in classes}:
        raise ValueError(f"{gene} scores disagree with published counts")
    if gene == "BRCA1":
        if target["targetAccession"]["accession"] != "NM_007294.3":
            raise ValueError("BRCA1 reference changed")
        for number in (4, 5, 6, 14):
            row = index[f"{urn}#{number}"]
            records[f"M{number}"] = {k: row[k] for k in ("hgvs_nt", "score", "accession")}
    return dict(urn=urn, metadata_url=url, url=url + "/scores", sha256=PINS[scores_name],
                calibration=cal["urn"], rows=len(index), counts=counts, missing=missing,
                bounds=bounds, high_conf_among_scored=flags)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    cache_dir = parser.parse_args().cache
    cache_dir.mkdir(exist_ok=True, parents=True)
    demo = {}
    audit = {"civic": civic(cache_dir, demo), "mavedb": {g: mavedb(cache_dir, demo, g) for g in ASSAYS}, "records": demo}
    print(json.dumps(audit, sort_keys=True, indent=2))
