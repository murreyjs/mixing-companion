"""Shared by the in-process server tests, the HTTP daemon tests and the stdio shim tests.

Both run the same scripted conversation (`run_conversation`) against an MCP client: list the
tools and the prompt, call all four tools, and check that every output validates against its
`schemas/mcp/v0` output schema. Audio is from the golden set. The validator is checked through
MCP against the F6 fixture report, which has findings, put into the store before the server
starts.
"""

from __future__ import annotations

import json
import signal
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from mcp import Client
from mcp.types import CallToolResult, GetPromptResult, ListToolsResult, TextContent

from mixcompanion.contracts.generated.mix_report.v0.mix_report_schema import MixReport
from mixcompanion.contracts.generated.snapshot.v0.snapshot_schema import Snapshot
from mixcompanion.service.store import Inputs, ReportStore
from tests.schemas import ID_BASE, REPO_ROOT, schema_errors

F6 = Path(__file__).resolve().parents[1] / "fixtures" / "f6"
GOLDEN = REPO_ROOT / "tests" / "golden" / "audio"
TRACKS = (GOLDEN / "drum_hits_soft.wav", GOLDEN / "drum_hits_strong.wav")
REFERENCE = GOLDEN / "drum_pattern_noise.wav"
COMMAND = str(Path(sys.executable).parent / "mixcompanion")
START_TIMEOUT = 30.0
STOP_TIMEOUT = 10.0
LOCK = "daemon.json"
F6_TOOLS = ["analyze_files", "get_report", "set_reference", "validate_suggestions"]

ACCEPTED: dict[str, Any] = {
    "finding_ids": ["f3"],
    "track": "Kick",
    "device": "EQ Eight",
    "parameter": "1 Gain A",
    "change": "Cut band 1 by 3 dB",
    "rationale": "f3: the kick is louder than the goal",
    "value": {"amount": -3.0, "unit": "dB", "relative": True},
}
UNKNOWN_FINDING: dict[str, Any] = {**ACCEPTED, "finding_ids": ["f99"]}


def store_f6_fixture(home: Path) -> UUID:
    """Puts the F6 fixture report and snapshot into the store at `home`. Returns the report id."""
    report = MixReport.model_validate_json((F6 / "report.json").read_bytes())
    snapshot = Snapshot.model_validate_json((F6 / "snapshot.json").read_bytes())
    ReportStore(home).put(report, Inputs(paths=("/fixture/Kick.wav",)), snapshot, mix_lufs=None)
    return report.meta.report_id


def text(result: CallToolResult) -> str:
    return "\n".join(c.text for c in result.content if isinstance(c, TextContent))


def output_errors(tool: str, result: CallToolResult) -> list[str]:
    """Schema errors of the tool's structured content against its contract output schema."""
    assert not result.is_error, text(result)
    assert result.structured_content is not None
    schema_id = f"{ID_BASE}mcp/v0/{tool.replace('_', '-')}-output.schema.json"
    return schema_errors(schema_id, result.structured_content)


@dataclass(frozen=True)
class Conversation:
    tools: list[str]
    prompts: list[str]
    listed: ListToolsResult
    prompt: GetPromptResult
    analyze: CallToolResult
    summary: CallToolResult
    full: CallToolResult
    reference: CallToolResult
    validate: CallToolResult
    unknown_report: CallToolResult


async def run_conversation(client: Client, fixture_report_id: UUID) -> Conversation:
    """The scripted client: every F6 tool and the prompt, on golden audio and the F6 fixture."""
    listed = await client.list_tools()
    tools = [t.name for t in listed.tools]
    prompts = [p.name for p in (await client.list_prompts()).prompts]
    prompt = await client.get_prompt("advice_rules")
    analyze = await client.call_tool("analyze_files", {"paths": [str(p) for p in TRACKS]})
    assert not analyze.is_error, text(analyze)
    assert analyze.structured_content is not None
    report_id = analyze.structured_content["meta"]["report_id"]
    summary = await client.call_tool("get_report", {"report_id": report_id})
    full = await client.call_tool("get_report", {"report_id": report_id, "detail": "full"})
    reference = await client.call_tool("set_reference", {"path": str(REFERENCE)})
    validate = await client.call_tool(
        "validate_suggestions",
        {"report_id": str(fixture_report_id), "suggestions": [ACCEPTED, UNKNOWN_FINDING]},
    )
    unknown_report = await client.call_tool("get_report", {"report_id": str(UUID(int=7))})
    return Conversation(
        tools, prompts, listed, prompt, analyze, summary, full, reference, validate, unknown_report
    )


def check_conversation(conversation: Conversation) -> None:
    """What both transports must give for the scripted conversation."""
    c = conversation
    assert sorted(c.tools) == F6_TOOLS
    assert c.prompts == ["advice_rules"]
    for tool, result in [
        ("analyze_files", c.analyze),
        ("get_report", c.summary),
        ("get_report", c.full),
        ("set_reference", c.reference),
        ("validate_suggestions", c.validate),
    ]:
        assert output_errors(tool, result) == [], tool
    assert c.summary.structured_content is not None and c.full.structured_content is not None
    assert all("detail" not in t for t in c.summary.structured_content["tracks"])
    assert all("detail" in t for t in c.full.structured_content["tracks"])
    assert c.validate.structured_content is not None
    results = c.validate.structured_content["results"]
    assert [r["status"] for r in results] == ["accepted", "rejected"]
    assert results[1]["reasons"][0]["code"] == "unknown_finding"
    assert c.unknown_report.is_error
    assert "no report with id" in text(c.unknown_report)


# --- running the daemon ---------------------------------------------------------------------


@dataclass
class Daemon:
    process: subprocess.Popen[str]
    home: Path

    @property
    def lock(self) -> dict[str, Any]:
        return json.loads((self.home / LOCK).read_text(encoding="utf-8"))

    @property
    def port(self) -> int:
        return int(self.lock["port"])

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/mcp"

    def stop(self) -> int:
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGTERM)
        return self.process.wait(timeout=STOP_TIMEOUT)


def serve(home: Path, *args: str) -> subprocess.Popen[str]:
    """`mixcompanion serve` on `home`, in a subprocess."""
    return subprocess.Popen(
        [COMMAND, "serve", "--home", str(home), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def health_json(port: int) -> dict[str, Any]:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
        return json.loads(response.read())


def _wait_ready(process: subprocess.Popen[str], home: Path) -> None:
    """Until `daemon.json` names this process and its port answers `/health`."""
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            _, err = process.communicate()
            pytest.fail(f"serve exited {process.returncode}: {err}")
        try:
            lock = json.loads((home / LOCK).read_text(encoding="utf-8"))
            if lock["pid"] == process.pid:
                health_json(int(lock["port"]))
                return
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(0.1)
    process.kill()
    pytest.fail("serve didn't start in time")


def start(home: Path, *args: str) -> Daemon:
    """A daemon on a free port, ready to answer."""
    process = serve(home, "--port", "0", *args)
    _wait_ready(process, home)
    return Daemon(process, home)
