"""Load and validate config/settings.yaml. Every number in the project comes from here."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "settings.yaml"


class MetricSettings(BaseModel):
    primary: str = "pr_auc"
    show_claimed_metric: bool = True
    claim_tolerance: float = Field(0.01, ge=0)
    claim_seeds: int = Field(2, ge=2)


class ThresholdSettings(BaseModel):
    major_points: float = 10.0
    minor_points: float = 3.0
    confidence_level: float = Field(0.95, gt=0, lt=1)

    @model_validator(mode="after")
    def _minor_below_major(self) -> ThresholdSettings:
        if self.minor_points >= self.major_points:
            raise ValueError("minor_points must be smaller than major_points")
        return self


class BootstrapSettings(BaseModel):
    n_resamples: int = Field(1000, gt=0)
    block_size: int | None = None


class BudgetSettings(BaseModel):
    mode: Literal["fraction", "seconds"] = "fraction"
    fraction: float = Field(0.40, gt=0, le=1)
    seconds: float | None = None
    reserve_for_final_refit: bool = True
    sweep_levels: list[float] = [0.25, 0.40, 0.60, 1.00]
    presets: dict[str, float] = {"quick": 0.25, "standard": 0.40, "thorough": 0.60, "full": 1.00}
    default_preset: str = "standard"
    auto_full_below_seconds: float = Field(30, ge=0)

    @model_validator(mode="after")
    def _seconds_needed(self) -> BudgetSettings:
        if self.mode == "seconds" and not self.seconds:
            raise ValueError("budget.seconds is required when budget.mode is 'seconds'")
        return self

    @model_validator(mode="after")
    def _presets_are_consistent(self) -> BudgetSettings:
        if any(not 0 < share <= 1 for share in self.presets.values()):
            raise ValueError("every preset must be a share between 0 and 1")
        if self.default_preset not in self.presets:
            raise ValueError("budget.default_preset must be one of budget.presets")
        if self.sweep_levels != sorted(self.presets.values()):
            raise ValueError("budget.sweep_levels must equal the preset values (increasing)")
        return self


class CostSettings(BaseModel):
    sample_fractions: list[float] = [0.05, 0.10, 0.20]

    @field_validator("sample_fractions")
    @classmethod
    def _valid_fractions(cls, value: list[float]) -> list[float]:
        if len(value) < 2:
            raise ValueError("sample_fractions needs at least 2 values to fit a curve")
        if any(not 0 < f < 1 for f in value):
            raise ValueError("every sample fraction must be between 0 and 1")
        if value != sorted(set(value)):
            raise ValueError("sample_fractions must be increasing, with no repeats")
        return value


class StatsSettings(BaseModel):
    min_positive_rows: int = Field(200, gt=0)


class ChecksSettings(BaseModel):
    enabled: list[str]
    one_column_test: dict = {}
    repeated_rows: dict = {}
    shuffled_answers: dict = {}
    whole_group_holdout: dict = {}
    time_split: dict = {}


class LLMSettings(BaseModel):
    provider: Literal["groq", "openai", "fake"] = "groq"
    model: str | None = None
    temperature: float = 0.0
    seed: int = 42
    max_retries: int = 3
    timeout_seconds: float = 60.0


class PathSettings(BaseModel):
    data_dir: str = "data"
    runs_dir: str = "runs"
    results_dir: str = "results"


class Settings(BaseModel):
    random_seed: int = 42
    metric: MetricSettings = MetricSettings()
    thresholds: ThresholdSettings = ThresholdSettings()
    bootstrap: BootstrapSettings = BootstrapSettings()
    budget: BudgetSettings = BudgetSettings()
    cost: CostSettings = CostSettings()
    stats: StatsSettings = StatsSettings()
    checks: ChecksSettings
    llm: LLMSettings = LLMSettings()
    paths: PathSettings = PathSettings()


def load_settings(path: str | Path | None = None) -> Settings:
    """Load settings from `path`, or $AUDITOR_SETTINGS, or config/settings.yaml."""
    chosen = Path(path or os.environ.get("AUDITOR_SETTINGS") or DEFAULT_PATH)
    with chosen.open() as handle:
        return Settings.model_validate(yaml.safe_load(handle))
