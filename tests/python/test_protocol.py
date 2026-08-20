from __future__ import annotations

import json
from importlib.resources import files
from pathlib import Path

import pytest
from game_agent_harness.errors import ContractError
from game_agent_harness.protocol import validate_contract


@pytest.mark.parametrize("name", ["manifest", "state", "event", "action-response", "visual-probe"])
def test_published_and_bundled_schemas_match(name: str) -> None:
    repository_root = Path(__file__).parents[2]
    published = json.loads(
        (repository_root / "protocol" / f"{name}.schema.json").read_text(encoding="utf-8")
    )
    bundled = json.loads(
        files("game_agent_harness.schemas")
        .joinpath(f"{name}.schema.json")
        .read_text(encoding="utf-8")
    )

    assert published == bundled


def test_manifest_schema_accepts_protocol_version() -> None:
    validate_contract(
        "manifest",
        {
            "protocol_version": "0.1.0",
            "game_id": "tactics-demo",
            "state_schema": {"type": "object"},
            "actions": {"move_unit": {"type": "object"}},
        },
    )


def test_manifest_schema_accepts_registered_visual_target() -> None:
    validate_contract(
        "manifest",
        {
            "protocol_version": "0.1.0",
            "visual_probe": {
                "version": 1,
                "targets": {
                    "model": {
                        "views": ["front", "left"],
                        "render_passes": ["beauty", "silhouette"],
                        "max_resolution": {"width": 1280, "height": 720},
                    }
                },
            },
        },
    )


def test_manifest_rejects_legacy_visual_probe_object_in_capabilities() -> None:
    with pytest.raises(ContractError, match="invalid manifest"):
        validate_contract(
            "manifest",
            {
                "protocol_version": "0.1.0",
                "capabilities": [{"visual_probe": {"version": 1}}],
            },
        )


def test_visual_probe_rejects_unsafe_capture_request() -> None:
    with pytest.raises(ContractError, match="invalid visual-probe"):
        validate_contract(
            "visual-probe",
            {
                "target": "model",
                "views": ["front"],
                "render_passes": ["beauty"],
                "resolution": {"width": 1280, "height": 720},
                "projection": "orthographic",
                "node_path": "/root/Anything",
            },
        )


def test_visual_probe_rejects_oversized_capture() -> None:
    with pytest.raises(ContractError, match="invalid visual-probe"):
        validate_contract(
            "visual-probe",
            {
                "target": "model",
                "views": ["front"],
                "render_passes": ["beauty"],
                "resolution": {"width": 1281, "height": 8},
                "projection": "orthographic",
            },
        )


def test_manifest_schema_accepts_v2_gameplay_declaration() -> None:
    validate_contract(
        "manifest",
        {
            "protocol_version": "0.1.0",
            "visual_probe": {
                "version": 2,
                "targets": {
                    "model": {
                        "views": {
                            "gameplay": {"projection": "perspective", "source": "registered_camera"}
                        },
                        "render_passes": ["beauty"],
                        "max_resolution": {"width": 8, "height": 8},
                    }
                },
            },
        },
    )


def test_visual_probe_rejects_client_camera_path() -> None:
    with pytest.raises(ContractError, match="invalid visual-probe"):
        validate_contract(
            "visual-probe",
            {
                "target": "model",
                "views": ["gameplay"],
                "render_passes": ["beauty"],
                "resolution": {"width": 8, "height": 8},
                "projection": "perspective",
                "camera_path": "/root/Camera",
            },
        )


def test_event_schema_rejects_missing_sequence() -> None:
    with pytest.raises(ContractError, match="sequence"):
        validate_contract(
            "event",
            {"revision": 0, "type": "reset", "data": {}},
        )


def test_action_response_rejects_unknown_error_code() -> None:
    with pytest.raises(ContractError, match="not one of"):
        validate_contract(
            "action-response",
            {
                "ok": False,
                "revision": 0,
                "state": {},
                "events": [],
                "error": {"code": "surprise"},
            },
        )
