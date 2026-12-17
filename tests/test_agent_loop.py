from types import SimpleNamespace

from rich.console import Console

from harness_demo.agent_loop import AgentLoop
from harness_demo.events import EventRecorder
from harness_demo.harness.policy import WritePolicy
from harness_demo.tools import ToolExecutor


class FakeModel:
    model = "fake-model"

    def __init__(self) -> None:
        self.calls = 0

    def respond(self, *, input_items, instructions, tools=None, tool_choice=None):
        self.calls += 1
        if self.calls == 1:
            return SimpleNamespace(
                output=[
                    SimpleNamespace(
                        type="function_call",
                        name="list_files",
                        arguments='{"path":"."}',
                        call_id="call-1",
                    )
                ],
                output_text="",
            )
        assert any(
            isinstance(item, dict) and item.get("type") == "function_call_output"
            for item in input_items
        )
        return SimpleNamespace(
            output=[SimpleNamespace(type="message")],
            output_text="Inspected the workspace.",
        )


class AlwaysToolModel:
    model = "fake-model"

    def __init__(self) -> None:
        self.calls = 0

    def respond(self, *, input_items, instructions, tools=None, tool_choice=None):
        self.calls += 1
        return SimpleNamespace(
            output=[
                SimpleNamespace(
                    type="function_call",
                    name="list_files",
                    arguments='{"path":"."}',
                    call_id=f"call-{self.calls}",
                )
            ],
            output_text="",
        )


def test_agent_loop_returns_tool_output_to_model(tmp_path) -> None:
    (tmp_path / "app.js").write_text("const ok = true;\n", encoding="utf-8")
    recorder = EventRecorder("agent-loop-test", Console(file=None, quiet=True))
    executor = ToolExecutor(WritePolicy.basic(tmp_path), recorder, max_calls=3)
    model = FakeModel()
    loop = AgentLoop(model, executor, recorder, instructions="Test instructions")

    session = loop.run("Inspect the files")

    assert model.calls == 2
    assert executor.call_count == 1
    assert session.final_text == "Inspected the workspace."
    assert recorder.events[-1].data == {"summary": "Inspected the workspace."}


def test_tool_budget_stops_before_an_extra_model_call(tmp_path) -> None:
    (tmp_path / "app.js").write_text("const ok = true;\n", encoding="utf-8")
    recorder = EventRecorder("agent-loop-test", Console(file=None, quiet=True))
    executor = ToolExecutor(WritePolicy.basic(tmp_path), recorder, max_calls=2)
    model = AlwaysToolModel()
    loop = AgentLoop(
        model,
        executor,
        recorder,
        instructions="Test instructions",
        max_model_turns=2,
    )

    session = loop.run("Attempt")

    assert model.calls == 2
    assert session.model_turns == 2
    assert session.final_text == "Tool budget exhausted for this attempt (2 calls)"


def test_agent_loop_stops_before_turn_when_deadline_expired(tmp_path) -> None:
    recorder = EventRecorder("agent-loop-test", Console(file=None, quiet=True))
    executor = ToolExecutor(WritePolicy.basic(tmp_path), recorder, max_calls=1)
    model = AlwaysToolModel()
    loop = AgentLoop(model, executor, recorder, instructions="Test instructions")

    session = loop.run("Do work", deadline=0)

    assert model.calls == 0
    assert session.final_text == "Harness time budget exhausted before the next model turn"


def test_agent_loop_can_force_the_first_tool(tmp_path) -> None:
    class RecordingModel(FakeModel):
        def __init__(self) -> None:
            super().__init__()
            self.tool_choices = []

        def respond(self, *, input_items, instructions, tools=None, tool_choice=None):
            self.tool_choices.append(tool_choice)
            return super().respond(
                input_items=input_items,
                instructions=instructions,
                tools=tools,
                tool_choice=tool_choice,
            )

    (tmp_path / "app.js").write_text("const ok = true;\n", encoding="utf-8")
    recorder = EventRecorder("agent-loop-test", Console(file=None, quiet=True))
    executor = ToolExecutor(WritePolicy.basic(tmp_path), recorder, max_calls=3)
    model = RecordingModel()
    loop = AgentLoop(model, executor, recorder, instructions="Test instructions")

    loop.run("Inspect the files", required_first_tool="list_files")

    assert model.tool_choices[0] == {"type": "function", "name": "list_files"}
    assert model.tool_choices[1] == "auto"


def test_agent_cli_budget_and_run_status(tmp_path, monkeypatch) -> None:
    import json

    from typer.testing import CliRunner

    from harness_demo import cli, events

    monkeypatch.chdir(tmp_path)
    workspace = tmp_path / "checkout"
    workspace.mkdir()
    monkeypatch.setattr(events, "RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr(events, "WORKSPACE_ROOT", workspace)
    monkeypatch.setattr(events, "STARTER_ROOT", workspace)
    monkeypatch.setattr(cli, "ensure_workspace", lambda: workspace)
    monkeypatch.setattr(cli, "_require_api_key", lambda: None)
    runner = CliRunner()
    assert runner.invoke(cli.app, ["agent", "--max-calls", "0"]).exit_code == 2
    for args, limit in [([], 16), (["--max-calls", "32"], 32)]:
        model = AlwaysToolModel()
        monkeypatch.setattr(cli, "OpenAIResponsesModel", lambda: model)
        result = runner.invoke(cli.app, ["agent", *args])
        assert result.exit_code == 1, result.output
        assert model.calls == limit
        report = max((tmp_path / "runs").glob("*/summary.json"))
        summary = json.loads(report.read_text())
        assert summary["status"] == "budget-exhausted"
        assert summary["tool_calls"] == summary["model_turns"] == summary["max_calls"] == limit

    monkeypatch.setattr(cli, "OpenAIResponsesModel", FakeModel)
    result = runner.invoke(cli.app, ["agent", "--max-calls", "2"])
    assert result.exit_code == 0, result.output
    report = max((tmp_path / "runs").glob("*/summary.json"))
    assert json.loads(report.read_text())["status"] == "completed"
