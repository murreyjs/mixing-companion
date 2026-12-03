# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from ...mix_report.v0 import mix_report_schema


class RemeasureOutput(RootModel[mix_report_schema.MixReport]):
    root: Annotated[mix_report_schema.MixReport, Field(title="RemeasureOutput")]
    """
    Output of the remeasure tool: a mix report with deltas.
    """
