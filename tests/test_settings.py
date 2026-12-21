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
