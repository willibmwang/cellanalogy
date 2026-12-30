"""Read-only organizer replay of locked alpha-003 paired predictions."""

from hashlib import sha256
from pathlib import Path

from alpha.verify import require
from .. import paired, paired_score
from ..protocol import digest
from . import modal_grade, paired_batch as batch


def _inputs(folder):
    batch._check_directory(folder)
    series = folder / "series.json"
    require(not series.is_symlink(), "Invalid series manifest")
    require(not (folder.parent / "series.json").exists(), "Use the series root for scoring")
    if not series.exists():
        plan = batch._load(folder / "plan.json")
        if plan.get("stage") == "modal-paired-preview-v1":
            raw, plan = modal_grade._stage(folder)
            require("series_sha256" not in plan, "Expected a standalone Modal trial")
            fingerprint = digest(plan)
            locks = {m: modal_grade._locked(folder, m, fingerprint) for m in plan["models"]}
            return [(folder, raw, plan, locks)]
    inputs, _ = batch._verify_trials(folder, locked=True)
    return inputs


def load_verified(folder: Path):
    """Return reader, rebuilt pairs and one model-to-score mapping per verified trial.

    Accept a native pilot, an entire native series, or a single Modal stage.
    No existing grades are used and no predictions or scores are written.
    """
    try:
        inputs = _inputs(Path(folder))
        raw = inputs[0][1]
        keys = [sha256(line).hexdigest() for line in raw.splitlines()]
        require(len(set(keys)) == len(keys) == paired.N, "Expected unique frozen requests")
        predictions = []
        for _, submitted, plan, locks in inputs:
            require(submitted == raw, "Different requests across trials")
            require(locks.keys() == plan["models"].keys(), "Incomplete model locks")
            trial = {}
            for model, result in locks.items():
                require(isinstance(result["traces"], list), "Expected ordered traces")
                trial[model] = dict(zip(keys, result["traces"], strict=True))
            predictions.append(trial)
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise ValueError("Malformed paired stage or prediction lock") from error

    reader = batch.Reader()
    pairs = paired.build(reader)
    require(paired.serialize(pairs) == raw, "Grading roster differs from submission")
    trials = [
        {model: paired_score.score(reader, pairs, answers) for model, answers in trial.items()}
        for trial in predictions
    ]
    return reader, pairs, trials
