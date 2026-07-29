from __future__ import annotations

import pytest
from game_agent_harness.assertions import assert_state, resolve_json_pointer
from game_agent_harness.errors import ScenarioFailure
from game_agent_harness.scenario import StateAssertion


def test_resolve_json_pointer_decodes_tokens_and_indexes_lists() -> None:
    state = {"a/b": {"~key": [{"value": 7}]}}

    assert resolve_json_pointer(state, "/a~1b/~0key/0/value") == 7


def test_resolve_root_pointer() -> None:
    state = {"revision": 1}

    assert resolve_json_pointer(state, "") is state


def test_resolve_json_pointer_rejects_invalid_escape() -> None:
    with pytest.raises(ValueError, match="escape"):
        resolve_json_pointer({"a~2b": 1}, "/a~2b")


@pytest.mark.parametrize(
    ("assertion", "state"),
    [
        (StateAssertion(pointer="/revision", operator="equals", expected=2), {"revision": 2}),
        (StateAssertion(pointer="/result", operator="exists", expected=False), {}),
        (
            StateAssertion(pointer="/units", operator="contains", expected={"id": "blue_1"}),
            {"units": [{"id": "blue_1"}, {"id": "red_1"}]},
        ),
    ],
)
def test_assert_state_supported_operators(
    assertion: StateAssertion, state: dict[str, object]
) -> None:
    assert_state(state, assertion)


def test_assert_state_reports_expected_and_actual() -> None:
    with pytest.raises(ScenarioFailure) as caught:
        assert_state(
            {"revision": 3},
            StateAssertion(pointer="/revision", operator="equals", expected=4),
        )

    assert caught.value.expected == 4
    assert caught.value.actual == 3
