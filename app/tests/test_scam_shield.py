"""Offline tests for Scam Shield: screen-share trigger, handoff and instructions."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from livekit import rtc

from app import agent

SCREEN = rtc.TrackSource.SOURCE_SCREENSHARE
CAMERA = rtc.TrackSource.SOURCE_CAMERA
USER = SimpleNamespace(identity="lena", kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD)
BOT = SimpleNamespace(identity="percept-1", kind=rtc.ParticipantKind.PARTICIPANT_KIND_AGENT)


def pub(sid: str, source=SCREEN):
    return SimpleNamespace(sid=sid, source=source)


def make_trigger():
    fired: list[str] = []
    return agent.ScreenShareTrigger(fired.append), fired


# --- Trigger ------------------------------------------------------------------

def test_fires_once_per_screen_share_track():
    trigger, fired = make_trigger()
    assert trigger.handle(pub("TR_1"), USER) is True
    # track_published and then track_subscribed for the same track: no second trigger
    assert trigger.handle(pub("TR_1"), USER) is False
    assert fired == ["TR_1"]


def test_new_screen_share_track_fires_again():
    trigger, fired = make_trigger()
    trigger.handle(pub("TR_1"), USER)
    trigger.handle(pub("TR_2"), USER)  # user stopped and restarted sharing
    assert fired == ["TR_1", "TR_2"]


def test_camera_and_agent_tracks_ignored():
    trigger, fired = make_trigger()
    assert trigger.handle(pub("TR_cam", CAMERA), USER) is False
    assert trigger.handle(pub("TR_bot"), BOT) is False
    assert trigger.handle(SimpleNamespace(sid=None, source=SCREEN), USER) is False
    assert fired == []


class FakeRoom:
    def __init__(self, participants=None):
        self.handlers: dict[str, list] = {}
        self.remote_participants = participants or {}

    def on(self, event, fn):
        self.handlers.setdefault(event, []).append(fn)

    def emit(self, event, *args):
        for fn in self.handlers.get(event, []):
            fn(*args)


def test_attach_listens_to_published_and_subscribed_once():
    trigger, fired = make_trigger()
    room = FakeRoom()
    trigger.attach(room)
    room.emit("track_published", pub("TR_9"), USER)
    room.emit("track_subscribed", object(), pub("TR_9"), USER)
    assert fired == ["TR_9"]


def test_attach_catches_share_that_started_before_pine_joined():
    trigger, fired = make_trigger()
    lena = SimpleNamespace(identity="lena", kind=USER.kind, track_publications={"TR_0": pub("TR_0")})
    trigger.attach(FakeRoom({"lena": lena}))
    assert fired == ["TR_0"]


# --- Handoff ------------------------------------------------------------------

def tool_names(a) -> set[str]:
    from livekit.agents.llm import utils

    return {utils.build_legacy_openai_schema(t, internally_tagged=True)["name"] for t in a.tools}


def test_scam_shield_agent_has_check_tools_and_handback():
    shield = agent.ScamShieldAgent()
    assert shield.instructions == agent.SCAM_SHIELD_INSTRUCTIONS
    assert {"check_domain", "check_token_risk", "risk_verdict", "scam_check_done"} <= tool_names(shield)
    assert "scam_check_done" not in tool_names(agent.PineAgent())


def test_scam_check_done_hands_back_to_pine():
    next_agent, note = asyncio.run(agent.scam_check_done())
    assert isinstance(next_agent, agent.PineAgent) and "Back to normal Pine" in note


def test_on_enter_speaks_the_opener():
    prompts: list[str] = []

    class Session:
        async def generate_reply(self, instructions: str) -> None:
            prompts.append(instructions)

    shield = agent.ScamShieldAgent()
    shield._session_for_test = Session()
    type(shield).session = property(lambda self: self._session_for_test)  # type: ignore[assignment]
    try:
        asyncio.run(shield.on_enter())
    finally:
        del type(shield).session
    assert prompts == [agent.SCAM_SHIELD_OPENER]
    assert "I can see your screen, let me check it." in prompts[0]


# --- Instructions -----------------------------------------------------------------

def test_scam_shield_instructions_cover_the_routine():
    text = agent.SCAM_SHIELD_INSTRUCTIONS.lower()
    for phrase in (
        "every website address", "0x", "check_domain", "check_token_risk", "ethereum",
        "risk_verdict", "top two reasons", "never invent",
        "don't connect your wallet", "sign", "zoom in",
        "seed phrase", "private key", "password", "hide it", "scam_check_done",
    ):
        assert phrase in text, phrase


def test_instructions_never_tell_pine_to_read_secrets_aloud():
    text = agent.SCAM_SHIELD_INSTRUCTIONS.lower()
    assert "never ask for, read out or repeat a seed phrase" in text
    assert "buy, sell or hold" in text
