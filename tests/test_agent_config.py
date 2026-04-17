import agent


def test_get_xai_voice_uses_default(monkeypatch) -> None:
    monkeypatch.delenv("XAI_VOICE", raising=False)

    assert agent.get_xai_voice() == "Ara"


def test_get_xai_voice_uses_env_override(monkeypatch) -> None:
    monkeypatch.setenv("XAI_VOICE", "Sal")

    assert agent.get_xai_voice() == "Sal"


def test_build_realtime_model_requires_api_key(monkeypatch) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)

    try:
        agent.build_realtime_model()
    except RuntimeError as exc:
        assert "XAI_API_KEY" in str(exc)
    else:
        raise AssertionError("build_realtime_model should require XAI_API_KEY")


def test_build_realtime_model_uses_voice_and_api_key(monkeypatch) -> None:
    captured: dict[str, str] = {}

    class FakeRealtimeModel:
        def __init__(self, *, voice: str, api_key: str) -> None:
            captured["voice"] = voice
            captured["api_key"] = api_key

    monkeypatch.setenv("XAI_API_KEY", "test-key")
    monkeypatch.setenv("XAI_VOICE", "Rex")
    monkeypatch.setattr(agent.xai.realtime, "RealtimeModel", FakeRealtimeModel)

    model = agent.build_realtime_model()

    assert isinstance(model, FakeRealtimeModel)
    assert captured == {"voice": "Rex", "api_key": "test-key"}


def test_create_agent_session_uses_realtime_model(monkeypatch) -> None:
    sentinel_model = object()
    captured: dict[str, object] = {}

    class FakeAgentSession:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(agent, "build_realtime_model", lambda: sentinel_model)
    monkeypatch.setattr(agent, "AgentSession", FakeAgentSession)

    session = agent.create_agent_session()

    assert isinstance(session, FakeAgentSession)
    assert captured["llm"] is sentinel_model


def test_build_agent_tools_enables_xai_provider_tools(monkeypatch) -> None:
    sentinel_web_search = object()
    sentinel_x_search = object()

    monkeypatch.setattr(
        agent.xai.realtime,
        "WebSearch",
        lambda: sentinel_web_search,
    )
    monkeypatch.setattr(
        agent.xai.realtime,
        "XSearch",
        lambda: sentinel_x_search,
    )

    assert agent.build_agent_tools() == [
        sentinel_web_search,
        sentinel_x_search,
    ]


def test_assistant_uses_agent_tools(monkeypatch) -> None:
    sentinel_tool = object()

    monkeypatch.setattr(agent, "build_agent_tools", lambda: [sentinel_tool])

    assistant = agent.Assistant()

    assert assistant.tools == [sentinel_tool]


def test_use_livekit_cloud_noise_cancellation_defaults_true(monkeypatch) -> None:
    monkeypatch.delenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", raising=False)

    assert agent.use_livekit_cloud_noise_cancellation() is True


def test_use_livekit_cloud_noise_cancellation_can_be_disabled(monkeypatch) -> None:
    monkeypatch.setenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", "false")

    assert agent.use_livekit_cloud_noise_cancellation() is False


def test_build_session_start_kwargs_omits_room_options_when_disabled(
    monkeypatch,
) -> None:
    monkeypatch.setenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", "false")

    start_kwargs = agent.build_session_start_kwargs()

    assert start_kwargs == {}


def test_build_session_start_kwargs_includes_room_options_when_enabled(
    monkeypatch,
) -> None:
    sentinel_room_options = object()

    monkeypatch.setenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", "true")
    monkeypatch.setattr(agent, "build_room_options", lambda: sentinel_room_options)

    start_kwargs = agent.build_session_start_kwargs()

    assert start_kwargs == {"room_options": sentinel_room_options}
