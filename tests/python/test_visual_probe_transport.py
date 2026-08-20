from __future__ import annotations

from pathlib import Path


def test_visual_probe_transport_is_fail_closed_and_bounded() -> None:
    root = Path(__file__).parents[2]
    fixture = root / "examples/visual_probe_fixture/addons/godot_e2e"
    server = (fixture / "automation_server.gd").read_text()
    handler = (fixture / "command_handler.gd").read_text()

    assert 'listen(port, "127.0.0.1")' in server
    assert "MAX_FRAME_BYTES := 64 * 1024 * 1024" in server
    assert "MAX_RECV_BUFFER_BYTES := 68 * 1024 * 1024" in server
    assert "HANDSHAKE_TIMEOUT_MS := 10_000" in server
    assert "expected_token.is_empty()" in server
    assert "token != expected_token" in server
    assert '_log("invalid JSON")' in server
    assert "_cleanup_visual_probe_state()" in server

    for action in ('"set_property"', '"change_scene"', '"screenshot"', '"batch"'):
        assert action not in handler.split("func _visual_action_allowed", 1)[1].split(
            "# ---------------------------------------------------------------------------", 1
        )[0]
    assert '"agent_capture_visual"' not in handler
    assert '"agent_prepare_visual_capture"' in handler
    assert '"agent_read_visual_capture"' in handler
