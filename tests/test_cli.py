import runpy

import pytest
from conftest import message, response

BASIC = "examples/assistant-basic/assistant.py"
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
    assert first["model"] == "gpt-6.2-sol"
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


def test_multiple_tools_and_rounds(mock_api, monkeypatch, capsys):
    calls = [call(), call("getCurrentWeather", call_id="weather")]
    mock_api.add(response(*calls))
    mock_api.add(response(call(call_id="again")))
    mock_api.add(response(message("Done")))
    run_cli(FUNCTIONS, monkeypatch, "Tell me about Chicago")
    assert "Response: Done" in capsys.readouterr().out
    assert all(tool["strict"] for tool in mock_api.body()["tools"])
    items = mock_api.body(1)["input"]
    assert items[1:3] == calls
    assert [item["call_id"] for item in items[3:]] == ["city", "weather"]
    assert items[3]["output"] == "The Windy City"
    assert "64 degrees" in items[4]["output"]
    assert mock_api.body()["input"][-1]["call_id"] == "again"


@pytest.mark.parametrize(
    "bad_call",
    [
        call("unknown"),
        call(arguments="{"),
        call(arguments="[]"),
        call(arguments='{"location":42}'),
    ],
)
def test_invalid_tool_request(mock_api, monkeypatch, capsys, bad_call):
    mock_api.add(response(bad_call))
    run_cli(FUNCTIONS, monkeypatch, "Test")
    assert "Error:" in capsys.readouterr().out


def test_tool_loop_is_bounded(mock_api, monkeypatch, capsys):
    for i in range(5):
        mock_api.add(response(call(call_id=str(i))))
    run_cli(FUNCTIONS, monkeypatch, "Repeat")
    assert "Too many tool requests" in capsys.readouterr().out


def test_missing_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    with pytest.raises(SystemExit, match="OPENAI_API_KEY"):
        run_cli(BASIC, monkeypatch)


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
