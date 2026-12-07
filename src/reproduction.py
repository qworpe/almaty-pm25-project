"""Check the reconstructed protocol and record reproducible artifacts."""

import hashlib
import platform
import subprocess
import tomllib
from importlib.metadata import version
from pathlib import Path

from threadpoolctl import threadpool_info

LOCK_PATH = Path("requirements.lock")
MANIFEST_PATH = Path("reports/run_manifest.json")


def check_frozen(path: Path, reconstructed: dict) -> dict:
    """Return the approved protocol only when development recreates it."""
    with path.open("rb") as stream:
        approved = tomllib.load(stream)
    if reconstructed != approved:
        sections = ", ".join(
            key for key in sorted(reconstructed.keys() | approved.keys())
            if reconstructed.get(key) != approved.get(key)
        )
        raise ValueError(
            f"development selection differs from {path} in {sections}. "
            "Review the difference before scoring the holdout."
        )
    return approved


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checkout_state() -> dict:
    """Capture the Git revision and tracked-file status before writing outputs."""
    options = {"capture_output": True, "text": True, "check": True}
    try:
        command = ["git", "--no-optional-locks"]
        commit = subprocess.run([*command, "rev-parse", "HEAD"], **options).stdout.strip()
        status = subprocess.run(
            [*command, "status", "--porcelain", "--untracked-files=no"], **options,
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        return {"commit": None, "tracked_files_clean": None}
    return {"commit": commit, "tracked_files_clean": not status}


def run_manifest(
    project_path: Path, frozen_path: Path, source: dict, selection: dict,
    artifacts: dict[Path, str], checkout: dict, seconds: dict[str, float],
) -> dict:
    """Keep runtime and checkout details outside the comparable result section."""
    packages = [
        line.partition("==")[0] for line in LOCK_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    pools = [
        {key: pool[key] for key in ("user_api", "internal_api", "version", "num_threads")}
        for pool in threadpool_info()
    ]
    protocol = selection["final_evaluation"]
    return {
        "schema_version": 1,
        "reproduction": {
            "source": {key: source[key] for key in ("revision", "pinned_url", "sha256", "license_url")},
            "inputs": {
                str(path.resolve().relative_to(Path.cwd())) if path.resolve().is_relative_to(Path.cwd()) else path.name:
                sha256(path)
                for path in (project_path, frozen_path, LOCK_PATH)
            },
            "selection": {
                "primary_model": protocol["primary_model"],
                "reference_baseline": protocol["reference_baseline"],
                "winter_quantile_ug_m3": protocol["winter_quantile_ug_m3"],
                "ridge_alphas": selection["selected_ridge_alphas"],
                "boosting_settings": selection["boosting"]["selected_settings"],
            },
            "artifacts": {
                path.as_posix(): {"sha256": sha256(path), "distribution": distribution}
                for path, distribution in sorted(artifacts.items())
            },
        },
        "execution": {
            "git": checkout,
            "environment": {
                "python": platform.python_version(),
                "implementation": platform.python_implementation(),
                "system": platform.system(),
                "machine": platform.machine(),
                "packages": {name: version(name) for name in packages},
                "thread_pools": pools,
            },
            "seconds": {stage: round(elapsed, 3) for stage, elapsed in seconds.items()},
        },
    }
