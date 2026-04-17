from types import SimpleNamespace

import pytest
from livekit import rtc

import agent


class FakeSpeechHandle:
    def __init__(self) -> None:
        self.awaited = False

    def __await__(self):
        async def _wait():
            self.awaited = True
            return None

        return _wait().__await__()


class FakeSession:
    def __init__(self) -> None:
        self.instructions: list[str] = []
        self.speech_handles: list[FakeSpeechHandle] = []

    def generate_reply(self, *, instructions: str):
        self.instructions.append(instructions)
        handle = FakeSpeechHandle()
        self.speech_handles.append(handle)
        return handle


class FakeRoom:
    def __init__(self, remote_participants=None) -> None:
        self.remote_participants = remote_participants or {}


class FakeJobContext:
    def __init__(self, room: FakeRoom, waited_participant=None) -> None:
        self.room = room
        self.waited_participant = waited_participant
        self.wait_for_participant_calls = 0

    async def wait_for_participant(self):
        self.wait_for_participant_calls += 1
        return self.waited_participant


@pytest.mark.asyncio
async def test_greets_sip_participant_first() -> None:
    session = FakeSession()
    participant = SimpleNamespace(
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_SIP,
    )

    await agent.maybe_greet_participant_first(session, participant)

    assert session.instructions == [agent.INBOUND_CALL_GREETING_INSTRUCTIONS]
    assert session.speech_handles[0].awaited is True


@pytest.mark.asyncio
async def test_does_not_greet_non_sip_participant_first() -> None:
    session = FakeSession()
    participant = SimpleNamespace(
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD,
    )

    await agent.maybe_greet_participant_first(session, participant)

    assert session.instructions == []


@pytest.mark.asyncio
async def test_uses_existing_sip_participant_before_waiting() -> None:
    existing_sip_participant = SimpleNamespace(
        identity="sip_123",
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_SIP,
    )
    existing_standard_participant = SimpleNamespace(
        identity="web_123",
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD,
    )
    ctx = FakeJobContext(
        room=FakeRoom(
            remote_participants={
                existing_standard_participant.identity: existing_standard_participant,
                existing_sip_participant.identity: existing_sip_participant,
            }
        ),
        waited_participant=None,
    )

    participant = await agent.get_or_wait_for_primary_participant(ctx)

    assert participant is existing_sip_participant
    assert ctx.wait_for_participant_calls == 0


@pytest.mark.asyncio
async def test_uses_existing_non_sip_participant_if_needed() -> None:
    existing_participant = SimpleNamespace(
        identity="web_123",
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD,
    )
    ctx = FakeJobContext(
        room=FakeRoom(
            remote_participants={
                existing_participant.identity: existing_participant,
            }
        ),
        waited_participant=None,
    )

    participant = await agent.get_or_wait_for_primary_participant(ctx)

    assert participant is existing_participant
    assert ctx.wait_for_participant_calls == 0


@pytest.mark.asyncio
async def test_waits_for_participant_if_room_is_empty() -> None:
    waited_participant = SimpleNamespace(
        identity="sip_123",
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_SIP,
    )
    ctx = FakeJobContext(
        room=FakeRoom(),
        waited_participant=waited_participant,
    )

    participant = await agent.get_or_wait_for_primary_participant(ctx)

    assert participant is waited_participant
    assert ctx.wait_for_participant_calls == 1
