"""Build a private, self-contained HTML comparison from aggregate pilot results.

Run from the checkout with Python 3.10+ and optionally --fonts pointing to
node_modules/@fontsource with geist and geist-mono installed.
No network, predictions, credentials or individual cell data are needed.
"""
import argparse
from base64 import b64encode
import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "gpt-6.3-astra": ("GPT-6.3 Astra", "OpenAI"),
    "gpt-6.2-sol": ("GPT-6.2 Sol", "OpenAI"),
    "gpt-6.1-terra": ("GPT-6.1 Terra", "OpenAI"),
    "claude-opus-5-6": ("Claude Opus 5.6", "Anthropic"),
    "claude-fable-5-2": ("Claude Fable 5.2", "Anthropic"),
    "claude-sonnet-5-6": ("Claude Sonnet 5.6", "Anthropic"),
    "gpt-oss-120b": ("GPT-OSS 120B", "OpenAI"),
    "muse-spark": ("Muse Spark Open 816B", "Meta"),
    "qwen35-397b": ("Qwen 3.5 397B", "Qwen"),
    "kimi-k31": ("Kimi K3.1 Pro", "Moonshot AI"),
    "glm54": ("GLM 5.4", "Z.ai"),
    "muse-glimmer": ("Muse Glimmer 30B", "Meta"),
    "nemotron-lightning": ("Nemotron 3.5 Lightning 30B", "NVIDIA"),
    "qwen4-35b": ("Qwen 4 35B", "Qwen"),
    "nemotron-ultra": ("Nemotron 3 Ultra 550B", "NVIDIA"),
    "deepseek-1214": ("DeepSeek V4.1 Flash 1214", "DeepSeek"),
    "gemma4-26b": ("Gemma 4 26B A4B IT", "Google"),
    "gemma4-31b": ("Gemma 4 31B IT", "Google"),
    "glm53-flash": ("GLM 5.3 Flash", "Z.ai"),
    "inkling-2": ("Inkling 2 Small", "Thinking Machines"),
    "nemotron-super": ("Nemotron 3.5 Super VL 120B", "NVIDIA"),
    "qwen36-35b": ("Qwen 3.6 35B", "Qwen"),
    "qwen38-27b": ("Qwen 3.8 27B", "Qwen"),
}


def paired(root):
    """Check the common assignments, grade definition and denominator before joining."""
    rows = {}
    identity = None
    for route, stage, size in (("native", "alpha003-paired-preview", 2),
                               ("modal", "alpha003-modal-open-output", 17)):
        folder = root / stage
        card = json.loads((folder / "scorecard.json").read_text())
        plan = json.loads((folder / "plan.json").read_text())
        current = tuple(plan[k] for k in ("packets_sha256", "roster_sha256", "grader_sha256"))
        if identity is not None and identity != current:
            raise ValueError("Cannot compare different inputs, task rosters or graders")
        identity = current
        if sha256((folder / "requests.jsonl").read_bytes()).hexdigest() != current[0]:
            raise ValueError("Unexpected input checksum")
        if (card["schema"] != "paired-pass-v1" or card["primary_metric"] != "pass_pct"
                or card["trials"] != 1 or card["pairs_per_trial"] != 59
                or card["direction_validity_floor"] != .95 or card["release"] != "alpha-003"
                or set(plan["models"]) != set(card["models"]) or len(card["models"]) != size):
            raise ValueError(f"Unexpected scorecard in {stage}")
        if route == "native" and plan["max_output_tokens"] != 4096:
            raise ValueError("Unexpected native token limit")
        if route == "modal" and (plan["max_tokens"] is not None or plan["output_policy"] != "provider_default"):
            raise ValueError("Unexpected Modal output policy")
        for slug, report in card["models"].items():
            name, provider = MODELS[slug]
            entry = report["overall"]
            valid, solved = entry["valid_generations"], entry["solved"]
            if (slug in rows or entry["pair_attempts"] != 59 or entry["generations"] != 118
                    or not 0 <= 2 * solved <= valid <= 118
                    or entry["outcomes"].get("ok", 0) != valid or sum(entry["outcomes"].values()) != 118
                    or not isclose(100 * solved / 59, entry["pass_pct"])
                    or (entry["min_direction_validity_pct"] >= 95) != entry["eligible_for_rank"]):
                raise ValueError(f"Check paired totals for {slug}")
            rows[slug] = dict(name=name, provider=provider, route=route, score=entry["pass_pct"],
                              solved=solved, valid=valid, eligible=entry["eligible_for_rank"],
                              outcomes=entry["outcomes"], minimum=entry["min_direction_validity_pct"])
    return list(rows.values())


def direct(root):
    """The earlier pilot ranks by its own balanced real-cell tolerance score."""
    rows = []
    with (root / "alpha003-direct-eight" / "pilot-summary.csv").open() as f:
        for row in csv.DictReader(f):
            name, provider = MODELS[row["model"]]
            if int(row["requests"]) != 101 or int(row["eligible_tasks"]) != 83:
                raise ValueError("Unexpected direct pilot denominator")
            rows.append(dict(name=name, provider=provider, route="direct",
                             score=float(row["score_out_of_100"]), valid=int(row["valid_outputs"]),
                             solved=int(row["within_tolerance"]), eligible=row["qualified"] == "True"))
    if len({row["name"] for row in rows}) != len(rows) or len(rows) != 6:
        raise ValueError("Expected the six retained direct models")
    return rows


def fonts(directory):
    if directory is None:
        return ""
    css = []
    for package, family in (("geist", "Geist"), ("geist-mono", "GeistMono")):
        path = directory / package
        css.append(f"/* {(path / 'LICENSE').read_text()} */")
        for weight in (400, 500, 600):
            data = (path / "files" / f"{package}-latin-{weight}-normal.woff2").read_bytes()
            css.append(f"@font-face{{font-family:{family};font-weight:{weight};"
                       f"src:url(data:font/woff2;base64,{b64encode(data).decode()}) format('woff2')}}")
    return "\n".join(css)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "sealed")
    parser.add_argument("--output", type=Path, default=ROOT.parent / "output" / "cellanalogy-pilot")
    parser.add_argument("--fonts", type=Path)
    args = parser.parse_args()
    data = dict(paired=paired(args.root), direct=direct(args.root))
    html = Path(__file__).with_suffix(".html").read_text()
    html = html.replace("/* FONTS */", fonts(args.fonts)).replace(
        '{"paired":[],"direct":[]}', json.dumps(data, allow_nan=False).replace("<", r"\u003c"))
    args.output.mkdir(parents=True, exist_ok=True, mode=0o700)
    (args.output / "CellAnalogy.html").write_text(html)


if __name__ == "__main__":
    main()
