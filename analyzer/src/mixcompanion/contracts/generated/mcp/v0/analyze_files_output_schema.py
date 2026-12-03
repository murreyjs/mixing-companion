# Generated from schemas/ by tools/codegen.sh. Do not edit.

from __future__ import annotations

from typing import Annotated

from pydantic import Field, RootModel

from ...mix_report.v0 import mix_report_schema


class AnalyzeFilesOutput(RootModel[mix_report_schema.MixReport]):
    root: Annotated[mix_report_schema.MixReport, Field(title="AnalyzeFilesOutput")]
    """
    Output of the analyze_files tool: a mix report.
    """
