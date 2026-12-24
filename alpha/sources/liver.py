"""Screen published Guilliams liver annotations before importing any profiles."""

import argparse
import csv
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
from itertools import combinations
import json
from pathlib import Path
import re
import requests

ROOT = Path(__file__).resolve().parents[3] / "datasets" / "sources" / "liver"
GEO = "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE192nnn/GSE192740/suppl/"
ATLAS = "https://livercellatlas.org/data_files/toDownload/"
SHEET = "GSE192740_sampleInfo_scRNAseq.tsv.gz"
INPUTS = {
    SHEET: "1dc6554eb6a308812066f6adde5b359e97fc8126bdbddc2fdd7db048af02341e",
    "annot_humanAll.csv": "993ec614e71e574ed68c350be59ed9d0c082626a6a65b1be7758325f120fca4f",
    "annot_mouseStStAll.csv": "666b498ed4689818fc0fdd37daffdf4942b1ffe3ef0fa1065b1f22fe7034ef6b",
    "annot_mouseNafldAll.csv": "7c423012257e4d9764f4f6e3f6b7aa947b1ada566ff9c1add8f8fd0d1ada6412",
}


def fetch(offline):
    ROOT.mkdir(exist_ok=True, parents=True)
    sources = {}
    for name, expected in INPUTS.items():
        path = ROOT / name
        url = (GEO if name == SHEET else ATLAS) + name
        if not path.exists() and not offline:
            response = requests.get(url, timeout=(15, 120))
            response.raise_for_status()
            if sha256(response.content).hexdigest() != expected:
                raise ValueError(f"Source version changed for {name}")
            path.write_bytes(response.content)
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Checksum mismatch for {name}")
        sources[name] = dict(url=url, sha256=expected)
    return sources


def key(row):
    """A sample number is never an individual. Keep diet and exposure strata separate."""
    if row["organism"] not in {"Mouse", "Human"}:
        return
    sample = row["characteristics: shortFileName"]
    if sample == "CS171":  # GEO sample name says nuclei, molecule says Total RNA
        return
    platform = row["characteristics: platform"].split()[-1]
    digest = row["characteristics: digestion method"]
    title = row["title"]
    if row["organism"] == "Human":
        patient = re.match(r"H\d+", title)[0]
        if (digest == "Ex Vivo" and platform in ("v2", "v3")) or (
            digest == "Nuclei" and platform == "v3.1"
        ):
            return f"human {platform} {digest}", patient
        return
    token = re.search(r"Mouse_(\d+)_Sample_", title)[1]
    cohort = title.split(" Liver")[0]
    if digest == "Ex Vivo" and platform in ("v2", "v3"):
        return f"mouse {platform} {digest} {cohort}", token
    if digest == "Nuclei" and sample in {"CS182", "CS184", "CS188", "CS189", "CS190"}:
        return f"mouse {platform} {digest} {cohort}", token


def support(left, right):
    """Use only exact author labels. Count an unordered triple once."""
    labels = sorted(set.intersection(*(set().union(*data.values()) for data in (left, right))))
    valid = []
    for target in labels:
        for anchors in combinations([x for x in labels if x != target], 3):
            for small in anchors:
                groups = [
                    [
                        d
                        for d, counts in data.items()
                        if counts[target] >= 24
                        and all(counts[x] >= (10 if x == small else 11) for x in anchors)
                    ]
                    for data in (left, right)
                ]
                if all(len(g) >= 3 for g in groups):
                    valid.append([target, *anchors])
                    break
    return valid


def audit():
    with gzip.open(ROOT / SHEET, "rt") as f:
        samples = list(csv.DictReader(f, delimiter="\t"))
    by_name = {s["characteristics: shortFileName"]: s for s in samples}
    if len(by_name) != len(samples):
        raise ValueError("Duplicate library IDs in GEO")
    groups = defaultdict(lambda: defaultdict(Counter))
    libraries = defaultdict(set)
    unmatched = Counter()
    seen = set()
    for name in INPUTS:
        if name == SHEET:
            continue
        with (ROOT / name).open() as f:
            for r in csv.DictReader(f):
                sample = r["sample"]
                if sample not in by_name:
                    unmatched[sample] += 1
                    continue
                group = key(by_name[sample])
                if not group:
                    continue
                cohort, unit = group
                if (sample, r["cell"]) in seen:
                    raise ValueError(f"Repeated barcode in {sample}")
                seen.add((sample, r["cell"]))
                if "patient" in r and r["patient"] != unit:
                    raise ValueError(f"Patient mismatch in {sample}")
                expected = "nuclei" if "Nuclei" in cohort else "exVivo"
                if r["digest"] != expected:
                    raise ValueError(f"Preparation mismatch in {sample}")
                libraries[cohort].add(sample)
                groups[cohort][unit][r["annot"]] += 1
    summary = {}
    for cohort, data in sorted(groups.items()):
        ntypes = {unit: sum(n >= 10 for n in counts.values()) for unit, counts in data.items()}
        summary[cohort] = dict(
            libraries=sorted(libraries[cohort]),
            post_qc_rows=sum(sum(c.values()) for c in data.values()),
            units=len(data),
            units_with_four_types_at_least_ten=sum(n >= 4 for n in ntypes.values()),
            counts=data,
        )
        if cohort.startswith("mouse"):
            platform = cohort.split()[1]
            human = "human v3.1 Nuclei" if "Nuclei" in cohort else f"human {platform} Ex Vivo"
            summary[cohort]["templates"] = support(groups[human], data)
    # A generous upper bound treats every week/token pair as independent.
    # This assumption is never used to stage observations.
    pooled = {
        (cohort, unit): counts.copy()
        for cohort, data in groups.items()
        if cohort.startswith("mouse v2 Ex Vivo Standard diet")
        for unit, counts in data.items()
    }
    human = groups["human v2 Ex Vivo"]
    sensitivity = dict(exact_labels=support(human, pooled))
    for counts in pooled.values():
        for source in ("Monocytes & Monocyte-derived cells", "Mono/mono-derived cells"):
            counts["Mono+mono derived cells"] += counts.pop(source, 0)
    sensitivity["provisional_monocyte_map"] = support(human, pooled)
    return dict(
        standard_diet_v2_mixed_weeks_hypothetical=sensitivity,
        unmatched_library_rows=dict(unmatched),
        scope="Exact sample to shortFileName joins only. CS171 is excluded for conflicting metadata. Mouse IDs are title tokens within each cohort. Repeated mouse tokens across cohorts do not establish distinct animals.",
        cohorts=summary,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    report = dict(sources=fetch(parser.parse_args().offline), **audit())
    (ROOT / "provenance.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(
        "Cohort | libraries | rows after QC | donor codes | codes with four types ≥10 | paired templates"
    )
    for name, d in report["cohorts"].items():
        print(
            name,
            len(d["libraries"]),
            d["post_qc_rows"],
            d["units"],
            d["units_with_four_types_at_least_ten"],
            len(d["templates"]) if "templates" in d else "-",
            sep=" | ",
        )
