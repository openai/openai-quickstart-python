import runpy
from importlib import import_module
from unittest.mock import Mock, patch

import pytest
from conftest import message, response

from quickstart.api import DEFAULT_MODEL, ChatError

BASIC = "examples/assistant-basic/assistant.py"
STRUCTURED = "examples/structured-outputs/actions.py"
FUNCTIONS = "examples/assistant-functions/functions.py"


def run_cli(path, monkeypatch, *messages):
    prompts = iter([*messages, " exit "])
    monkeypatch.setattr("builtins.input", lambda _: next(prompts))
    runpy.run_path(path, run_name="__main__")


def call(name="getNickname", arguments='{"location":"Chicago, IL"}', call_id="city"):
    return {
        "type": "function_call",
        "name": name,
        "arguments": arguments,
        "call_id": call_id,
        "id": f"fc_{call_id}",
    }


def test_structured_outputs_render_and_replay_typed_items(
    mock_api, monkeypatch, capsys
):
    progress = {**message("Working on it"), "phase": "commentary", "id": "progress"}
    checklist = message(
        '{"items":[{"task":"Draft slides","owner":"Sam"},'
        '{"task":"Book room","owner":null}]}'
    )
    mock_api.add(response(progress, checklist))
    mock_api.add(response(message('{"items":[]}')))
    run_cli(STRUCTURED, monkeypatch, "Sam will draft slides. Book room.", "Done")

    output = capsys.readouterr().out
    assert "- [ ] Draft slides (Sam)\n- [ ] Book room (Unassigned)" in output
    assert "Working on it" not in output
    assert "No action items." in output
    body = mock_api.body()
    assert body["text"]["format"]["type"] == "json_schema"
    assert body["text"]["format"]["strict"] is True
    assert body["store"] is False
    assert body["input"][1:3] == [progress, checklist]


def test_structured_output_errors_and_refusal(mock_api, monkeypatch, capsys):
    mock_api.add(response(message('{"items":[{"task":"Missing owner"}]}')))
    mock_api.add(response(message('{"items":[]}'), status="incomplete"))
    refusal = {
        **message(""),
        "content": [{"type": "refusal", "refusal": "I can't help."}],
    }
    mock_api.add(response(refusal))
    run_cli(STRUCTURED, monkeypatch, "Invalid", "Partial", "Refused")
    output = capsys.readouterr().out
    assert "Could not parse the checklist" in output
    assert "Response incomplete" in output
    assert "Missing owner" not in output
    assert "I can't help." in output
    assert mock_api.body()["input"] == [{"role": "user", "content": "Refused"}]


def test_basic_history(mock_api, monkeypatch, capsys):
    reasoning = {
        "type": "reasoning",
        "id": "rs_1",
        "summary": [],
        "encrypted_content": "encrypted",
    }
    mock_api.add(response(reasoning, message("Hello")))
    mock_api.add(response(message("Second answer")))
    run_cli(BASIC, monkeypatch, "  ", "Hi", "Again")
    assert "Response: Second answer" in capsys.readouterr().out
    assert mock_api.requests[0].url.path == "/v1/responses"
    first = mock_api.body(0)
    assert first["model"] == "gpt-6.3-astra"
    assert first["store"] is False
    assert first["include"] == ["reasoning.encrypted_content"]
    assert mock_api.body()["instructions"] == first["instructions"]
    assert mock_api.body()["input"] == [
        {"role": "user", "content": "Hi"},
        reasoning,
        message("Hello"),
        {"role": "user", "content": "Again"},
    ]


def test_errors_do_not_enter_history(mock_api, monkeypatch, capsys):
    mock_api.add({"error": {"message": "sensitive details"}}, 400)
    mock_api.add(response(message("partial"), status="incomplete"))
    mock_api.add(response())
    mock_api.add(response(message("OK")))
    run_cli(BASIC, monkeypatch, "a", "b", "c", "retry")
    output = capsys.readouterr().out
    assert "sensitive details" not in output
    assert "incomplete" in output and "no text" in output
    assert mock_api.body()["input"] == [{"role": "user", "content": "retry"}]


@pytest.mark.parametrize("path", [BASIC, FUNCTIONS])
def test_display_final_answer_and_replay_both_phases(
    mock_api, monkeypatch, capsys, path
):
    progress = {**message("Working…"), "phase": "commentary", "id": "msg_progress"}
    final = message("Final")
    mock_api.add(response(progress, final))
    mock_api.add(response(message("Next")))
    run_cli(path, monkeypatch, "Hello", "More")
    assert capsys.readouterr().out.splitlines() == ["Response: Final", "Response: Next"]
    assert mock_api.body()["input"][1:3] == [progress, final]


@pytest.mark.parametrize("path", [BASIC, FUNCTIONS])
@pytest.mark.parametrize("status", ["failed", "cancelled", "incomplete"])
def test_unsuccessful_turn_can_be_retried(mock_api, monkeypatch, capsys, path, status):
    mock_api.add(response(message("discard me"), status=status))
    mock_api.add(response(message("OK")))
    run_cli(path, monkeypatch, "first attempt", "retry")
    output = capsys.readouterr().out
    assert status in output and "discard me" not in output
    assert "Response: OK" in output
    assert len(mock_api.requests) == 2
    assert mock_api.body()["input"] == [{"role": "user", "content": "retry"}]


def test_multiple_tools_and_rounds(mock_api, monkeypatch, capsys):
    calls = [call(), call("getCurrentWeather", call_id="weather")]
    mock_api.add(response(*calls))
    mock_api.add(response(call(call_id="again")))
    mock_api.add(response(message("Done")))
    run_cli(FUNCTIONS, monkeypatch, "Tell me about Chicago")
    assert "Response: Done" in capsys.readouterr().out
    assert [mock_api.body(i)["model"] for i in range(3)] == [DEFAULT_MODEL] * 3
    assert all(tool["strict"] for tool in mock_api.body()["tools"])
    items = mock_api.body(1)["input"]
    assert items[1:3] == calls
    assert [item["call_id"] for item in items[3:]] == ["city", "weather"]
    assert items[3]["output"] == "The Windy City"
    assert "64 degrees" in items[4]["output"]
    assert mock_api.body()["input"][-1]["call_id"] == "again"


def test_function_results_replay_without_sdk_metadata(mock_api, monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", " gpt-6.2-sol ")
    lookup = call(arguments='{"location":"  London  "}')
    mock_api.add(response(lookup))
    mock_api.add(response(message("No nickname")))
    mock_api.add(response(message("OK")))
    run_cli(FUNCTIONS, monkeypatch, "Look up London", "Again")
    history = mock_api.body()["input"]
    assert history[1] == lookup
    assert history[2]["output"] == "No nickname on file for London."
    assert history[3] == message("No nickname")
    for index in range(3):
        assert mock_api.body(index)["model"] == "gpt-6.2-sol"
        assert mock_api.body(index)["store"] is False


@pytest.mark.parametrize(
    "bad_call",
    [
        call("unknown"),
        {**call(), "namespace": "unknown"},
        call(arguments="{"),
        call(arguments="[]"),
        call(arguments='{"location":42}'),
        call(arguments='{"location":"   "}'),
        call(arguments='{"location":"Chicago","extra":true}'),
    ],
)
def test_invalid_tool_request(mock_api, monkeypatch, capsys, bad_call):
    mock_api.add(response(bad_call))
    run_cli(FUNCTIONS, monkeypatch, "Test")
    assert "Error:" in capsys.readouterr().out


@pytest.mark.parametrize("invalid", [call("unknown"), call(arguments="{")])
def test_mixed_tool_batch_sends_no_partial_results(
    mock_api, monkeypatch, capsys, invalid
):
    mock_api.add(response(call("getCurrentWeather", call_id="weather"), invalid))
    mock_api.add(response(message("OK")))
    run_cli(FUNCTIONS, monkeypatch, "two tools", "retry")
    output = capsys.readouterr().out
    assert "Error:" in output and "Response: OK" in output
    assert len(mock_api.requests) == 2
    assert mock_api.body()["input"] == [{"role": "user", "content": "retry"}]


def test_tool_limit_skips_the_entire_final_batch(mock_api):
    functions = import_module("examples.assistant-functions.functions")
    for i in range(4):
        mock_api.add(response(call(call_id=str(i))))
    mock_api.add(response(call(), call("getCurrentWeather", call_id="weather")))
    dispatch = Mock(wraps=functions.get_nickname)
    with (
        mock_api.client() as client,
        patch.dict(
            functions.FUNCTIONS, getNickname=dispatch, getCurrentWeather=dispatch
        ),
        pytest.raises(ChatError, match="Too many tool requests"),
    ):
        functions.reply(client, [{"role": "user", "content": "Repeat"}])
    assert len(mock_api.requests) == 5
    assert dispatch.call_count == 4


def test_final_request_can_still_return_an_answer(mock_api, monkeypatch, capsys):
    for i in range(4):
        mock_api.add(response(call(call_id=str(i))))
    mock_api.add(response(message("Done")))
    run_cli(FUNCTIONS, monkeypatch, "Repeat")
    assert "Response: Done" in capsys.readouterr().out
    assert mock_api.body()["input"][-1]["call_id"] == "3"


def test_missing_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        run_cli(BASIC, monkeypatch)


@pytest.mark.parametrize("interrupt", [EOFError, KeyboardInterrupt])
def test_exit_without_a_request(mock_api, interrupt):
    with patch("builtins.input", side_effect=interrupt):
        runpy.run_path(BASIC, run_name="__main__")
    assert not mock_api.requests


def test_override_and_refusal(mock_api, monkeypatch, capsys):
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6-luna")
    refusal = message("")
    refusal["content"] = [{"type": "refusal", "refusal": "I can't help with that."}]
    mock_api.add(response(refusal))
    run_cli(BASIC, monkeypatch, "hello")
    assert mock_api.body()["model"] == "gpt-6-luna"
    assert "I can't help with that." in capsys.readouterr().out


def test_auth_error_never_echoes_key(mock_api, monkeypatch, capsys):
    mock_api.add({"error": {"message": "private-key-fragment"}}, 401)
    run_cli(BASIC, monkeypatch, "Test")
    output = capsys.readouterr().out
    assert "OPENAI_API_KEY" in output and "private-key-fragment" not in output
