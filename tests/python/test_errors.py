from game_agent_harness.errors import (
    ConfigurationError,
    EventTimeoutError,
    ScenarioFailure,
    exit_code_for,
)


def test_error_classification_matches_cli_contract() -> None:
    assert exit_code_for(ScenarioFailure("assertion")) == 1
    assert exit_code_for(EventTimeoutError("missing event")) == 1
    assert exit_code_for(ConfigurationError("invalid YAML")) == 2
    assert exit_code_for(RuntimeError("unexpected transport failure")) == 2
