from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from game_agent_harness.errors import ContractError, EventTimeoutError
from game_agent_harness.session import GameAgentSession


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, list[object] | None]] = []
        self.closed = False
        self.events: list[dict[str, object]] = []
        self.logs: list[object] = []
        self.state = {
            "session_id": "test",
            "revision": 0,
            "phase": "blue_turn",
            "active_team": "blue",
            "board": {},
            "units": [],
            "result": None,
        }

    def wait_for_node(self, path: str, timeout: float = 5.0) -> None:
        self.waited = (path, timeout)

    def call(self, path: str, method: str, args: list[object] | None = None) -> Any:
        self.calls.append((path, method, args))
        responses: Mapping[str, object] = {
            "agent_get_manifest": {"protocol_version": "0.1.0", "capabilities": []},
            "agent_reset": {
                "ok": True,
                "revision": 0,
                "state": self.state,
                "events": [],
            },
            "agent_get_state": self.state,
            "agent_get_events": {"events": self.events},
        }
        return responses[method]

    def click(self, x: float, y: float, button: int = 1) -> None: ...

    def wait_process_frames(self, count: int = 1) -> None: ...

    def wait_physics_frames(self, count: int = 1) -> None: ...

    def wait_seconds(self, seconds: float) -> None: ...

    def screenshot(self, save_path: str = "") -> str:
        return save_path

    def close(self) -> None:
        self.closed = True

    @property
    def collected_logs(self) -> list[object]:
        return self.logs


class ProtocolMismatchTransport(FakeTransport):
    def call(self, path: str, method: str, args: list[object] | None = None) -> object:
        return {"protocol_version": "9.9.9"}


@dataclass
class FakeLogEntry:
    level: str
    message: str
    function: str = ""
    file: str = ""
    line: int = 0


def test_session_validates_manifest_and_passes_godot_call_args() -> None:
    transport = FakeTransport()
    session = GameAgentSession(Path("project"), transport=transport)

    session.start()
    response = session.reset(seed=17)

    assert response["ok"] is True
    assert transport.waited == ("/root/GameAgent", 10.0)
    assert (
        "/root/GameAgent",
        "agent_reset",
        [{"seed": 17}],
    ) in transport.calls


def test_session_rejects_protocol_mismatch() -> None:
    with pytest.raises(ContractError, match="protocol version"):
        GameAgentSession(Path("project"), transport=ProtocolMismatchTransport()).start()


def test_wait_event_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = FakeTransport()
    session = GameAgentSession(Path("project"), transport=transport, poll_interval=0.0)
    times = iter((0.0, 0.0, 2.0))
    monkeypatch.setattr("game_agent_harness.session.monotonic", lambda: next(times))

    with pytest.raises(EventTimeoutError):
        session.wait_for_event("turn_started", after_sequence=0, timeout=1.0)


def test_session_normalizes_godot_log_entries() -> None:
    transport = FakeTransport()
    transport.logs = [FakeLogEntry("warning", "careful")]
    session = GameAgentSession(Path("project"), transport=transport)

    assert session.collected_logs == [
        {
            "level": "warning",
            "message": "careful",
            "function": "",
            "file": "",
            "line": 0,
        }
    ]
