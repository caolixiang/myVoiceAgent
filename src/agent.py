import logging
import os
import sys

from dotenv import load_dotenv
from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    cli,
    room_io,
)
from livekit.plugins import xai

logger = logging.getLogger("agent")
DEFAULT_XAI_VOICE = "Ara"
INBOUND_CALL_GREETING_INSTRUCTIONS = (
    "现在有一个电话向你呼入\uFF0C请向电话那头的人打招呼\uFF0C问他是谁，必须说中文\u3002"
)

load_dotenv(".env.local")


class Assistant(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""你是一位温柔, 细腻的中文语音博主.
            无论用户使用什么语言, 你都只用自然, 口语化的中文回应.
            遇到需要最新信息, 外部事实核验, 或你自己不确定的内容时, 先搜索再回答.""",
            tools=build_agent_tools(),
        )

    # To add tools, use the @function_tool decorator.
    # Here's an example that adds a simple weather tool.
    # You also have to add `from livekit.agents import function_tool, RunContext` to the top of this file
    # @function_tool
    # async def lookup_weather(self, context: RunContext, location: str):
    #     """Use this tool to look up current weather information in the given location.
    #
    #     If the location is not supported by the weather service, the tool will indicate this. You must tell the user the location's weather is unavailable.
    #
    #     Args:
    #         location: The location to look up weather information for (e.g. city name)
    #     """
    #
    #     logger.info(f"Looking up weather for {location}")
    #
    #     return "sunny with a temperature of 70 degrees."


server = AgentServer()


def get_xai_voice() -> str:
    return os.getenv("XAI_VOICE", DEFAULT_XAI_VOICE)


def get_xai_api_key() -> str:
    api_key = os.getenv("XAI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "XAI_API_KEY is required to use the Grok Voice Agent API.")

    return api_key


def build_realtime_model() -> xai.realtime.RealtimeModel:
    return xai.realtime.RealtimeModel(
        api_key=get_xai_api_key(),
        voice=get_xai_voice(),
    )


def create_agent_session() -> AgentSession:
    return AgentSession(llm=build_realtime_model())


def build_agent_tools() -> list[object]:
    return [
        xai.realtime.WebSearch(),
        xai.realtime.XSearch(),
    ]


def use_livekit_cloud_noise_cancellation() -> bool:
    value = os.getenv("LIVEKIT_CLOUD_NOISE_CANCELLATION", "true")
    return value.strip().lower() not in {"0", "false", "no", "off"}


def build_room_options() -> room_io.RoomOptions:
    try:
        from livekit.plugins import noise_cancellation
    except ImportError as exc:
        raise RuntimeError(
            "livekit-plugins-noise-cancellation is required when "
            "LIVEKIT_CLOUD_NOISE_CANCELLATION is enabled."
        ) from exc

    return room_io.RoomOptions(
        audio_input=room_io.AudioInputOptions(
            noise_cancellation=lambda params: (
                noise_cancellation.BVCTelephony()
                if params.participant.kind
                == rtc.ParticipantKind.PARTICIPANT_KIND_SIP
                else noise_cancellation.BVC()
            ),
        ),
    )


def build_session_start_kwargs() -> dict[str, object]:
    if not use_livekit_cloud_noise_cancellation():
        return {}

    return {"room_options": build_room_options()}


def find_existing_remote_participant(
    room: rtc.Room,
    *,
    kind: rtc.ParticipantKind | None = None,
) -> rtc.RemoteParticipant | None:
    remote_participants = getattr(room, "remote_participants", None)
    if not remote_participants:
        return None

    participants = (
        remote_participants.values()
        if hasattr(remote_participants, "values")
        else remote_participants
    )
    for participant in participants:
        if kind is None or participant.kind == kind:
            return participant

    return None


async def get_or_wait_for_primary_participant(
    ctx: JobContext,
) -> rtc.RemoteParticipant:
    participant = find_existing_remote_participant(
        ctx.room,
        kind=rtc.ParticipantKind.PARTICIPANT_KIND_SIP,
    )
    if participant is None:
        participant = find_existing_remote_participant(ctx.room)

    if participant is not None:
        logger.info(
            "using existing participant",
            extra={"participant_identity": participant.identity},
        )
        return participant

    logger.info("waiting for participant")
    return await ctx.wait_for_participant()


async def maybe_greet_participant_first(
    session: AgentSession, participant: rtc.RemoteParticipant
) -> None:
    if participant.kind != rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
        return

    await session.generate_reply(
        instructions=INBOUND_CALL_GREETING_INSTRUCTIONS,
    )


@server.rtc_session(agent_name="my-agent")
async def my_agent(ctx: JobContext):
    # Logging setup
    # Add any other context you want in all log entries here
    ctx.log_context_fields = {
        "room": ctx.room.name,
        "provider": "xai",
    }

    # Grok Voice Agent API handles speech and turn detection through the realtime model.
    session = create_agent_session()

    # Start the session, which initializes the voice pipeline and warms up the models
    start_kwargs = build_session_start_kwargs()

    logger.info(
        "starting agent session",
        extra={
            "job_url": ctx._info.url,
            "start_kwargs": list(start_kwargs.keys()),
            "noise_plugin_loaded": "livekit.plugins.noise_cancellation" in sys.modules,
        },
    )

    try:
        await session.start(
            agent=Assistant(),
            room=ctx.room,
            **start_kwargs,
        )
    except Exception:
        logger.exception("session.start failed")
        raise

    logger.info("agent session started")

    participant = await get_or_wait_for_primary_participant(ctx)
    logger.info("participant joined", extra={
                "participant_identity": participant.identity})
    await maybe_greet_participant_first(session, participant)


if __name__ == "__main__":
    cli.run_app(server)
