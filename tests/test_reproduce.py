"""Verify protocol drift handling and repeatable result hashes without network access."""

import json
import os
import tomllib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src.pipeline import reproduce
from src.reproduction import check_frozen, run_manifest, sha256

ROOT = Path(__file__).resolve().parents[1]


class ReproductionTests(unittest.TestCase):
    def test_selection_mismatch_preserves_frozen_protocol_and_skips_writes(self):
        config_path = ROOT / "configs/project.toml"
        config = tomllib.loads(config_path.read_text())
        frozen_path = config_path.with_name("frozen.toml")
        approved_bytes = frozen_path.read_bytes()
        proposed = tomllib.loads(approved_bytes.decode("utf-8"))
        proposed["final_evaluation"]["winter_quantile_ug_m3"] += 1
        with (
            patch("src.pipeline.checked_archive"),
            patch("src.pipeline.read_archive", return_value=({}, {})),
            patch("src.selection.select_models", return_value=([], {}, proposed)),
            patch("src.pipeline.write_audit") as audit,
            patch("src.pipeline.write_holdout") as holdout,
            patch("src.pipeline.write_report") as report,
        ):
            with self.assertRaisesRegex(ValueError, "differs from .*frozen.toml in final_evaluation"):
                reproduce(config, config_path)
            audit.assert_not_called()
            holdout.assert_not_called()
            report.assert_not_called()
        self.assertEqual(frozen_path.read_bytes(), approved_bytes)
        self.assertEqual(check_frozen(frozen_path, tomllib.loads(approved_bytes.decode("utf-8")))["seed"], config["seed"])

    def test_manifest_result_hashes_ignore_timing_and_describe_local_files(self):
        old_cwd = Path.cwd()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path("requirements.lock").write_bytes((ROOT / "requirements.lock").read_bytes())
                project, frozen = Path("project.toml"), Path("frozen.toml")
                project.write_text("seed = 42\n")
                frozen.write_text("seed = 42\n")
                result = Path("predictions.csv")
                result.write_text("value\n7\n")
                config = tomllib.loads((ROOT / "configs/frozen.toml").read_text())
                selection = {
                    "final_evaluation": config["final_evaluation"],
                    "selected_ridge_alphas": config["ridge_alphas"],
                    "boosting": {"selected_settings": {"max_iter": config["boosting"]["max_iter"]}},
                }
                args = (project, frozen, config["source"], selection, {result: "local"}, {"commit": "test"})
                first = run_manifest(*args, {"score_holdout": 1.15})
                second = run_manifest(*args, {"score_holdout": 2.23})
                self.assertEqual(first["reproduction"], second["reproduction"])
                self.assertNotEqual(first["execution"]["seconds"], second["execution"]["seconds"])
                self.assertEqual(
                    first["reproduction"]["artifacts"][result.name],
                    {"sha256": sha256(result), "distribution": "local"},
                )
                self.assertEqual(first["reproduction"]["inputs"][project.name], sha256(project))
                self.assertEqual(json.loads(json.dumps(first)), first)
                result.write_text("value\n8\n")
                third = run_manifest(*args, {"score_holdout": 2.23})
                self.assertNotEqual(first["reproduction"]["artifacts"], third["reproduction"]["artifacts"])
            finally:
                os.chdir(old_cwd)
