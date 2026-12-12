"""The crest measurement's identity and registration (F4 plan Phase 2)."""

import numpy as np

from mixcompanion.audio import Audio
from mixcompanion.measures import REGISTRY, measure_versions
from mixcompanion.measures.crest import CREST, CrestResult


def test_crest_is_named_versioned_and_registered() -> None:
    assert CREST.name == "crest"
    assert CREST.version == "0.1.0"
    assert CREST in REGISTRY
    assert "crest" in measure_versions()


def test_crest_is_peak_minus_rms_over_all_channels() -> None:
    # Left is a full-scale square, right is silent: peak 0 dBFS, mean square 0.5.
    left = np.where(np.arange(48) < 24, 1.0, -1.0)
    samples = np.stack([left, np.zeros(48)], axis=1)
    result = CREST.measure(Audio(samples=samples, sample_rate=48_000))
    assert isinstance(result, CrestResult)
    assert result.peak_dbfs == 0.0
    assert result.rms_dbfs is not None and abs(result.rms_dbfs - 10 * np.log10(0.5)) < 1e-12
    assert result.crest_db is not None and abs(result.crest_db + 10 * np.log10(0.5)) < 1e-12


def test_results_are_plain_floats() -> None:
    samples = np.full((10, 1), 0.5)
    result = CREST.measure(Audio(samples=samples, sample_rate=48_000))
    for value in (result.peak_dbfs, result.rms_dbfs, result.crest_db):
        assert type(value) is float
