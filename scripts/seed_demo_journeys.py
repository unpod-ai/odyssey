"""Write a realistic demo corpus for the web UI: two products, a week of
journeys, tool calls, regenerations, edits, thumbs, voice events, a few
incomplete journeys and a few turns with no usage.

    uv run python scripts/seed_demo_journeys.py demo-data/journeys

Then point the API at it:

    ODYSSEY_API_JOURNEYS_DIR=demo-data/journeys \\
    ODYSSEY_DB_URI=sqlite:///demo-data/odyssey.sqlite3 \\
    uv run odyssey api serve

Deterministic (seeded), so two runs write the same files.
"""

from __future__ import annotations

import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from odyssey.jsonl import write_events
from odyssey.primitives import (
    JourneyEvent,
    JourneyHeader,
    Message,
    Reward,
    RewardComponent,
    Signal,
    Terminal,
    ToolCall,
    ToolResponse,
    VoiceEvent,
)

SCENARIOS = {
    "acme-support": {
        "system": "You are Acme's order support agent. Be brief and accurate.",
        "turns": [
            (
                "Where is my order {n}?",
                ("lookup_order", {"order_id": "{n}"}, {"status": "shipped", "eta": "Thursday"}),
                "Order {n} shipped yesterday and should arrive Thursday.",
                "Order {n} was cancelled.",
            ),
            (
                "Can I change the delivery address?",
                None,
                "Yes — I can update it until the parcel leaves the depot. What's the new address?",
                "No, addresses can never be changed.",
            ),
            (
                "12 Baker Street, flat 3.",
                ("update_address", {"order_id": "{n}", "line1": "12 Baker Street, flat 3"}, {"ok": True}),
                "Done — order {n} will go to 12 Baker Street, flat 3.",
                "I updated it to Baker Street.",
            ),
            (
                "Thanks, that's all.",
                None,
                "Happy to help. Have a good day!",
                "Ok.",
            ),
        ],
        "framework": "langchain",
        "models": ["gpt-4o", "gpt-4o-mini"],
        "provider": "openai",
        "voice": False,
    },
    "globex-voice": {
        "system": "You are Globex's clinic receptionist on the phone. Confirm before you book.",
        "turns": [
            (
                "Hi, I need to reschedule my appointment.",
                ("find_appointment", {"phone": "+44 20 7946 0{n}"}, {"slot": "Mon 10:00", "doctor": "Dr Rao"}),
                "I see your appointment with Dr Rao on Monday at 10. When would suit you instead?",
                "Your appointment is cancelled.",
            ),
            (
                "Wednesday afternoon if possible.",
                ("list_slots", {"day": "Wednesday"}, {"slots": ["14:00", "15:30"]}),
                "Wednesday has 2 pm or 3:30 pm. Which would you like?",
                "Wednesday is full.",
            ),
            (
                "Three thirty please.",
                ("book_slot", {"slot": "Wed 15:30"}, {"ok": True}),
                "You're booked for Wednesday at 3:30 pm with Dr Rao. Anything else?",
                "Booked.",
            ),
        ],
        "framework": "livekit",
        "models": ["claude-sonnet-5-5"],
        "provider": "anthropic",
        "voice": True,
    },
}


class Writer:
    def __init__(self, jid: str, start: datetime) -> None:
        self.jid = jid
        self.seq = 0
        self.t = start
        self.events: List[JourneyEvent] = []

    def add(self, kind: str, model_id: Optional[str] = None, **payload) -> int:
        self.t += timedelta(seconds=random.uniform(0.4, 4.0))
        seq = self.seq
        self.events.append(
            JourneyEvent(
                journey_id=self.jid,
                seq=seq,
                kind=kind,  # type: ignore[arg-type]
                ts=self.t.isoformat(),
                event_id=f"{self.jid}-{seq}",
                model_id=model_id,
                **payload,
            )
        )
        self.seq += 1
        return seq


def _usage(rng: random.Random, prompt: int, out: int, provider: str) -> dict:
    if provider == "anthropic":
        return {
            "input_tokens": prompt,
            "output_tokens": out,
            "cache_read_input_tokens": rng.choice([0, 0, prompt // 2]),
        }
    return {"prompt_tokens": prompt, "completion_tokens": out}


def write_journey(
    root: Path, product: str, day: date, idx: int, rng: random.Random
) -> None:
    sc = SCENARIOS[product]
    jid = f"{product.split('-')[0]}_{day:%m%d}_{idx:03d}"
    start = datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc) + timedelta(
        hours=rng.randint(8, 19), minutes=rng.randint(0, 59)
    )
    w = Writer(jid, start)
    n = str(rng.randint(1000, 9999))
    model = rng.choice(sc["models"])
    provider = sc["provider"]
    prompt = rng.randint(180, 400)

    w.add("message", message=Message(role="system", content=sc["system"]))
    n_turns = rng.randint(2, len(sc["turns"]))
    unmetered = rng.random() < 0.12
    for t, (user, tool, good, bad) in enumerate(sc["turns"][:n_turns]):
        w.add("message", message=Message(role="user", content=user.format(n=n)))
        if sc["voice"]:
            w.add(
                "voice",
                voice=VoiceEvent(
                    voice_kind="stt_transcript",
                    text=user.format(n=n),
                    confidence=round(rng.uniform(0.82, 0.99), 2),
                    latency_ms=round(rng.uniform(120, 380), 1),
                ),
            )
        prompt += rng.randint(40, 120)
        if tool:
            name, args, result = tool
            args = {k: str(v).format(n=n) for k, v in args.items()}
            call_id = f"call_{t}"
            w.add(
                "message",
                model_id=model,
                message=Message(
                    role="assistant",
                    tool_calls=[ToolCall(name=name, arguments=args, id=call_id)],
                    usage=None if unmetered else _usage(rng, prompt, rng.randint(12, 30), provider),
                    provider=provider,
                    latency_ms=round(rng.uniform(250, 900), 1),
                    finish_reason="tool_calls",
                ),
            )
            failed = rng.random() < 0.06
            w.add(
                "message",
                message=Message(
                    role="tool",
                    tool_response=ToolResponse(
                        id=call_id,
                        name=name,
                        arguments=args,
                        response=None if failed else result,
                        error="upstream timeout" if failed else None,
                    ),
                ),
            )
        roll = rng.random()
        reasoning = (
            "The caller asked about the order; the tool says shipped, so answer with the ETA."
            if provider == "openai" and t == 0 and rng.random() < 0.3
            else None
        )

        def answer(text: str) -> int:
            return w.add(
                "message",
                model_id=model,
                message=Message(
                    role="assistant",
                    content=text.format(n=n),
                    reasoning=reasoning,
                    usage=None
                    if unmetered
                    else _usage(rng, prompt, rng.randint(15, 60), provider),
                    provider=provider,
                    latency_ms=round(rng.uniform(300, 1600), 1),
                    ttft_ms=round(rng.uniform(150, 450), 1) if sc["voice"] else None,
                    finish_reason="stop",
                ),
            )

        if roll < 0.14:
            bad_seq = answer(bad)
            w.add("signal", signal=Signal(signal="regenerated", target_seq=bad_seq, regen_order=0))
            good_seq = answer(good)
            if rng.random() < 0.5:
                w.add("signal", signal=Signal(signal="thumbs_up", target_seq=good_seq))
        elif roll < 0.20:
            bad_seq = answer(bad)
            w.add(
                "signal",
                signal=Signal(signal="user_edit", target_seq=bad_seq, edited_output=good.format(n=n)),
            )
            answer(good)
        elif roll < 0.26:
            bad_seq = answer(bad)
            w.add("signal", signal=Signal(signal="thumbs_down", target_seq=bad_seq))
        else:
            seq = answer(good)
            if rng.random() < 0.12:
                w.add("signal", signal=Signal(signal="thumbs_up", target_seq=seq))
        if sc["voice"]:
            if rng.random() < 0.15:
                w.add("voice", voice=VoiceEvent(voice_kind="barge_in"))
            w.add(
                "voice",
                voice=VoiceEvent(
                    voice_kind="tts_output",
                    text=good.format(n=n),
                    latency_ms=round(rng.uniform(90, 260), 1),
                ),
            )

    if rng.random() < 0.3:
        w.add(
            "reward",
            reward=Reward(
                aggregated_value=round(rng.uniform(0.4, 1.0), 2),
                aggregation_method="weighted_mean",
                components=[
                    RewardComponent(name="resolved", value=float(rng.random() < 0.8)),
                    RewardComponent(name="politeness", value=round(rng.uniform(0.6, 1.0), 2)),
                ],
            ),
        )
    fate = rng.random()
    if fate < 0.07:
        pass  # still running / crashed: no terminal event
    elif fate < 0.10:
        # A dropped event: the drain lost seq 2, so the journey has a hole.
        w.add("terminal", terminal=Terminal(termination_reason="ENV_DONE"))
        w.events = [e for e in w.events if e.seq != 2]
    else:
        w.add("terminal", terminal=Terminal(termination_reason="ENV_DONE"))

    folder = root / product / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    write_events(
        folder / f"{jid}.jsonl",
        w.events,
        header=JourneyHeader(
            journey_id=jid,
            data_source="production" if rng.random() < 0.85 else "simulation",
            started_at=start.isoformat(),
            framework=sc["framework"],
            journey_metadata={"agent_id": f"{product}-agent-v{rng.choice([3, 4])}", "region": rng.choice(["eu", "us"])},
        ),
    )


def main(argv: List[str]) -> int:
    root = Path(argv[1] if len(argv) > 1 else "demo-data/journeys")
    rng = random.Random(7)
    random.seed(7)
    today = date(2026, 12, 15)
    count = 0
    for back in range(7, -1, -1):
        day = today - timedelta(days=back)
        for product in SCENARIOS:
            for i in range(rng.randint(4, 9)):
                write_journey(root, product, day, i, rng)
                count += 1
    print(f"wrote {count} journeys under {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
