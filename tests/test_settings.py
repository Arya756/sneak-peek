import pytest
from pydantic import ValidationError

from sneak_peek.settings import Settings, load_settings


def test_default_settings_load():
    settings = load_settings()
    assert settings.thresholds.minor_points < settings.thresholds.major_points
    assert settings.budget.sweep_levels == [0.25, 0.40, 0.60, 1.00]
    assert len(settings.checks.enabled) == 8


def test_minor_must_be_below_major():
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {"checks": {"enabled": []}, "thresholds": {"major_points": 3, "minor_points": 10}}
        )


def test_seconds_mode_needs_seconds():
    with pytest.raises(ValidationError):
        Settings.model_validate({"checks": {"enabled": []}, "budget": {"mode": "seconds"}})


def test_settings_match_the_prd_starting_values():
    settings = load_settings()
    assert settings.cost.sample_fractions == [0.05, 0.10, 0.20]
    assert settings.stats.min_positive_rows == 200
    assert settings.metric.claim_tolerance == 0.01
    assert settings.metric.claim_seeds == 2


@pytest.mark.parametrize("fractions", [[0.1], [0.2, 0.1], [0.05, 1.5], [0.1, 0.1]])
def test_bad_sample_fractions_are_rejected(fractions):
    with pytest.raises(ValidationError):
        Settings.model_validate(
            {"checks": {"enabled": []}, "cost": {"sample_fractions": fractions}}
        )


def test_gate_needs_at_least_two_seeds():
    with pytest.raises(ValidationError):
        Settings.model_validate({"checks": {"enabled": []}, "metric": {"claim_seeds": 1}})


def test_presets_match_the_prd():
    budget = load_settings().budget
    assert budget.presets == {"quick": 0.25, "standard": 0.40, "thorough": 0.60, "full": 1.00}
    assert budget.default_preset == "standard"
    assert budget.sweep_levels == sorted(budget.presets.values())
    assert budget.auto_full_below_seconds == 30


def test_sweep_levels_must_match_the_presets():
    with pytest.raises(ValidationError):
        Settings.model_validate({"checks": {"enabled": []}, "budget": {"sweep_levels": [0.5]}})


def test_default_preset_must_exist():
    with pytest.raises(ValidationError):
        Settings.model_validate({"checks": {"enabled": []}, "budget": {"default_preset": "nope"}})


def test_check_4_starting_values():
    shuffles = load_settings().checks.shuffled_answers
    assert shuffles["n_shuffles"] == 10
    assert shuffles["early_stop_after"] == 5
