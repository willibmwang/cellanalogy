"""Export potential CIViC paper pairs. Shared identifiers link related candidates."""
import argparse
import csv
import io
import sys
from collections import defaultdict
from pathlib import Path

from audit_sources import GROUP, eligible, load


def candidates(cache):
    url = "https://civicdb.org/downloads/01-Dec-2026/01-Dec-2026-ClinicalEvidenceSummaries.tsv"
    rows = csv.DictReader(io.StringIO(load(cache, "civic26.tsv", url)),
                          delimiter="\t", quoting=csv.QUOTE_NONE)
    groups = defaultdict(list)
    demo_nodes = set()
    # Link profiles via papers even if the intermediate group has just one paper.
    edges = defaultdict(set)
    for row in rows:
        if row["evidence_id"] in {"413", "4755", "4762", "1398", "1405", "1413", "5960", "99"}:
            demo_nodes.update(("MP" + row["molecular_profile_id"], "PMID" + row["citation_id"]))
        if not eligible(row):
            continue
        groups[tuple(row[k] for k in GROUP)].append(row)
        profile = "MP" + row["molecular_profile_id"]
        paper = "PMID" + row["citation_id"]
        edges[profile].add(paper)
        edges[paper].add(profile)
    component = {}
    for root in sorted(edges):
        todo = [root]
        while todo:
            node = todo.pop()
            if node not in component:
                component[node] = root
                todo.extend(edges[node])
    exposed = {component[n] for n in demo_nodes if n in component}
    for key, items in sorted(groups.items()):
        papers = {r["citation_id"] for r in items}
        if len(papers) < 2:
            continue
        labels = {(r["evidence_direction"], r["significance"]) for r in items}
        yield {
            "component": component["MP" + key[0]],
            "profile_id": key[0], "profile": items[0]["molecular_profile"],
            "doid": key[1], "disease": items[0]["disease"],
            "therapies": key[2], "interaction": key[3],
            "eids": " ".join(r["evidence_id"] for r in items),
            "pmids": " ".join(sorted(papers)), "label_variation": int(len(labels) > 1),
            "development_overlap": int(component["MP" + key[0]] in exposed),
            "review": "pending",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    cache = parser.parse_args().cache
    cache.mkdir(exist_ok=True, parents=True)
    queue = list(candidates(cache))
    writer = csv.DictWriter(sys.stdout, fieldnames=queue[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(queue)
