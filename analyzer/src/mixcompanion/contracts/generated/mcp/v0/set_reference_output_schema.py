# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from ...mix_report.v0 import mix_report_schema


class SetReferenceOutput(BaseModel):
    """
    Output of the set_reference tool.
    """

    model_config = ConfigDict(
        extra="forbid",
    )
    path: Annotated[str, Field(min_length=1)]
    """
    Reference file path.
    """
    integrated_lufs: float | None
    """
    Integrated loudness in LUFS.
    """
    loudness_match_gain_db: float
    """
    Gain that matches the reference's loudness to the mix.
    """
    crest_db: float | None
    """
    Crest factor in dB.
    """
    width: Annotated[float | None, Field(ge=0.0, le=1.0)]
    """
    Stereo width, 0 to 1.
    """
    band_energies: list[mix_report_schema.BandEnergy]
    """
    Energy per frequency band.
    """
