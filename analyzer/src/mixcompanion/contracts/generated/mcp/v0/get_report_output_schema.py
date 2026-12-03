# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from ...mix_report.v0 import mix_report_schema


class GetReportOutput(RootModel[mix_report_schema.MixReport]):
    root: Annotated[mix_report_schema.MixReport, Field(title="GetReportOutput")]
    """
    Output of the get_report tool: the report, with per-track detail when detail=full.
    """
