"""Rubric readiness checks for the Grok Build Hackathon Vienna submission.

Scoring (1-10 each): Agent capability 30%, Usefulness & impact 25%,
Use of Grok Build 15%, Creativity 15%, Demo & pitch 15%.

These are static checks on the repo (no network, no LiveKit import), so they run
anywhere in under a second. They don't score Pine; they check that each criterion
has real, visible evidence a judge can find. A failing test = a gap to fix before 18:00.

Run:  python -m pytest tests/test_rubric_readiness.py -v
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def read(rel: str) -> str:
    path = ROOT / rel
    assert path.exists(), f"missing file: {rel}"
    return path.read_text(encoding="utf-8")


AGENT = "app/agent.py"
README = "README.md"
SUBMISSION = "docs/SUBMISSION.md"
PITCH = "plan/11-pitch-script.md"
WEB = "web/index.html"
RULES = "mcp_server/tools/rules.py"


# ---------------------------------------------------------------- Agent capability (30%)

@pytest.mark.parametrize(
    "tool",
    ["get_price", "check_token_risk", "check_domain", "gather_crash_context", "risk_verdict"],
)
def test_agent_capability_tool_is_wired_into_the_voice_agent(tool):
    """Every tool must be in the agent's TOOLS list, not only in the MCP server."""
    tools_block = re.search(r"TOOLS\s*=\s*\[(.*?)\]", read(AGENT), re.S)
    assert tools_block, "TOOLS list not found in app/agent.py"
    assert tool in tools_block.group(1), f"{tool} is not wired into the voice agent"


def test_agent_capability_speaks_first_on_incidents():
    assert "async def watch_incidents" in read(AGENT)


def test_agent_capability_switches_mode_on_screen_share():
    src = read(AGENT)
    assert "class ScamShieldAgent" in src and "class ScreenShareTrigger" in src


def test_agent_capability_tools_have_timeouts_and_size_limits():
    src = read(AGENT)
    assert "def pine_tool" in src and "timeout" in src and "_shrink" in src


def test_agent_capability_has_a_real_test_suite():
    test_files = [p for p in ROOT.rglob("test_*.py") if "docs" not in p.parts and ".venv" not in p.parts]
    n_tests = sum(len(re.findall(r"^\s*(?:async\s+)?def test_", p.read_text(encoding="utf-8"), re.M)) for p in test_files)
    assert n_tests >= 100, f"only {n_tests} test functions found"


# ---------------------------------------------------------------- Usefulness & impact (25%)

def test_usefulness_readme_states_the_problem():
    assert "## The problem" in read(README)


@pytest.mark.parametrize(
    "source,file",
    [
        ("coingecko", "mcp_server/tools/prices.py"),
        ("gopluslabs", "mcp_server/tools/token_risk.py"),
        ("dexscreener", "mcp_server/tools/token_risk.py"),
        ("etherscan", "mcp_server/tools/token_risk.py"),
        ("rdap", "mcp_server/tools/domain.py"),
        ("olostep", "mcp_server/tools/crash_context.py"),
    ],
)
def test_usefulness_uses_live_data_source(source, file):
    assert source in read(file).lower(), f"{source} not referenced in {file}"


def test_usefulness_verdicts_cover_all_three_levels():
    src = read(RULES)
    for level in ("SAFE", "CAUTION", "DANGER"):
        assert level in src


# ---------------------------------------------------------------- Use of Grok Build (15%)

def _grok_build_section(text: str) -> str:
    m = re.search(r"(?is)how we used grok build(.*?)(?:\n#{1,3} |\n\*\*links|\Z)", text)
    return m.group(1) if m else ""


def test_grok_build_usage_is_documented_in_readme_or_submission():
    combined = read(README) + "\n" + read(SUBMISSION)
    assert "grok build" in combined.lower()
    section = _grok_build_section(read(SUBMISSION)) or _grok_build_section(read(README))
    assert section.strip(), "No 'How we used Grok Build' section found"


def test_grok_build_section_has_no_todo_left():
    section = _grok_build_section(read(SUBMISSION))
    assert section, "No 'How we used Grok Build' section in docs/SUBMISSION.md"
    assert "TODO" not in section, "Grok Build answer is still a TODO: fill it in with what really happened"


@pytest.mark.parametrize("rel", [README, PITCH, "mcp_server/README.md"])
def test_grok_build_no_false_claim_that_grok_runs_pine(rel):
    """Pine's live model is Mazed Percept-1; don't claim Grok talks or reasons at runtime."""
    text = read(rel)
    bad = re.findall(
        r"(?i)(grok (?:talks|handles|reasons|proposed|calls?\b|is pine'?s brain)|/grok call)", text
    )
    assert not bad, f"{rel} claims Grok runs Pine ({bad}); fix the wording"


# ---------------------------------------------------------------- Creativity (15%)

def test_creativity_rules_decide_without_llm_or_network():
    src = read(RULES)
    for forbidden in ("httpx", "openai", "anthropic", "livekit", "requests"):
        assert f"import {forbidden}" not in src and f"from {forbidden}" not in src, (
            f"rules.py imports {forbidden}; verdicts must be pure rules"
        )


def test_creativity_readme_explains_agent_proposes_rules_decide():
    assert "rules decide" in read(README).lower()


def test_creativity_safe_scam_demo_page_exists_and_is_inert():
    page = read("web/demo-scam.html").lower()
    assert "not a real site" in page
    assert "<script" not in page and "<form" not in page


# ---------------------------------------------------------------- Demo & pitch (15%)

@pytest.mark.parametrize("button_id", ["run", "share", "hangup", "reset"])
def test_demo_page_has_button(button_id):
    assert f'id="{button_id}"' in read(WEB), f"demo page has no #{button_id} button"


def test_demo_page_links_scam_shield():
    assert "scam shield" in read(WEB).lower()


def test_demo_pitch_script_exists():
    assert len(read(PITCH).strip()) > 200


def test_demo_readme_has_run_steps_and_architecture():
    text = read(README)
    assert "## Run it" in text and "## Architecture" in text


def test_demo_backup_video_link_filled_in():
    sub = read(SUBMISSION)
    line = next((l for l in sub.splitlines() if "demo video" in l.lower()), "")
    assert line and "TODO" not in line, "Add the backup demo video link in docs/SUBMISSION.md"
