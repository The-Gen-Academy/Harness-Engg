"""Exercise the harness revision boundary without spending model calls."""

import json
import shutil
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from harness_demo import cli
from harness_demo.browser import FlowResult
from harness_demo.harness import evaluator
from harness_demo.paths import STARTER_ROOT


@pytest.mark.parametrize("repair_succeeds", [True, False])
def test_only_new_test_can_change_and_full_gate_runs_again(tmp_path, monkeypatch, repair_succeeds):
    workspace = tmp_path / "checkout"
    shutil.copytree(STARTER_ROOT, workspace)
    test = "tests/test_coupon_regression.py"
    app = workspace / "app.js"
    starter = app.read_bytes()
    checks = []

    def fake_browser(path, flows):
        checks.append(tuple(flows))
        return [FlowResult(flow, True, "$160", "$160") for flow in flows]

    def fake_tests(path, targets=None):
        if targets:
            assert targets == ["tests/test_checkout.py"]
            return {"ok": True}
        assert app.read_text() == "// verified"
        return {"ok": (path / test).read_text() == "correct", "output": "wrong price"}

    def fake_loop(self, message, session, **kwargs):
        if kwargs["required_first_tool"] == "submit_candidate":
            args = {"app_js": "// verified", "test_path": test, "test_content": "incorrect"}
            assert json.loads(self.tools.call("submit_candidate", json.dumps(args)))["ok"]
        else:
            assert kwargs["required_first_tool"] == "rewrite_file"
            assert "wrong price" in message and "incorrect" in message
            assert app.read_text() == "// verified"
            assert [schema["name"] for schema in self.tools.schemas] == ["rewrite_file"]
            for path in ("app.js", "tests/test_checkout.py", "index.html"):
                args = {"path": path, "content": "overwritten"}
                assert not json.loads(self.tools.call("rewrite_file", json.dumps(args)))["ok"]
            args = {"path": test, "content": "correct" if repair_succeeds else "still wrong"}
            assert json.loads(self.tools.call("rewrite_file", json.dumps(args)))["ok"]
        return session

    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setattr(cli, "OpenAIResponsesModel", lambda: SimpleNamespace(model="fake"))
    monkeypatch.setattr(cli, "ensure_workspace", lambda: workspace)
    monkeypatch.setattr(cli, "_show_run_dir", lambda path: None)
    monkeypatch.setattr("harness_demo.events.RUNS_ROOT", tmp_path / "runs")
    monkeypatch.setattr("harness_demo.events.WORKSPACE_ROOT", workspace)
    monkeypatch.setattr(cli, "run_browser_flows", fake_browser)
    monkeypatch.setattr(cli.AgentLoop, "run", fake_loop)
    monkeypatch.setattr(evaluator, "run_browser_flows", fake_browser)
    monkeypatch.setattr(evaluator, "run_visible_tests", fake_tests)
    monkeypatch.setattr(evaluator, "_regression_tests_detect_starter_bug", lambda tests: True)
    result = CliRunner().invoke(cli.app, ["harness"])
    assert result.exit_code == (0 if repair_succeeds else 1), result.output
    assert checks[1:] == [cli.ACCEPTANCE_FLOWS] * 2
    assert app.read_bytes() == (b"// verified" if repair_succeeds else starter)
    assert (workspace / test).exists() == repair_succeeds


@pytest.mark.parametrize("browser_ok,originals_ok", [(True, False), (False, True)])
def test_other_failures_require_full_revision(tmp_path, monkeypatch, browser_ok, originals_ok):
    workspace = tmp_path / "checkout"
    shutil.copytree(STARTER_ROOT, workspace)
    (workspace / "app.js").write_text("// candidate")
    (workspace / "tests/test_new.py").write_text("def test_new(): assert False")
    monkeypatch.setattr(
        evaluator, "run_visible_tests",
        lambda path, targets=None: {"ok": bool(targets) and originals_ok, "output": "failed"},
    )
    monkeypatch.setattr(
        evaluator, "run_browser_flows",
        lambda path, flows: [FlowResult(name, browser_ok, "", "") for name in flows],
    )
    result = evaluator.evaluate_workspace(workspace, SimpleNamespace(emit=lambda *a, **kw: None))
    assert not result.approved
    assert result.repair_test is None


@pytest.mark.parametrize("amount,needs_setup", [("$320.00", True), ("$400.00", False)])
def test_coupon_setup_preserves_assertions_and_only_fills_missing_precondition(amount, needs_setup):
    from harness_demo.harness.regression import restore_coupon_setup

    source = f'''def test_price(checkout_page):
    checkout_page.locator("#reset-demo").click()
    assert total(checkout_page) == "$100.00"
    checkout_page.locator("#quantity").fill("6")
    checkout_page.locator("#quantity").press("Tab")
    assert total(checkout_page) == "{amount}"
'''
    repaired = restore_coupon_setup(source)
    assert ('fill("BUILD20")' in repaired) == needs_setup
    assert restore_coupon_setup(repaired) == repaired
    assert all(line in repaired.splitlines() for line in source.splitlines())
    if needs_setup:
        assert repaired.index("is_hidden()") < repaired.index("BUILD20") < repaired.index("#quantity")
        compile(repaired, "<test>", "exec")
    else:
        assert repaired == source


def test_reactivate_after_removal_for_discounted_quantity_only():
    from harness_demo.harness.regression import restore_coupon_setup

    source = '''def test_change(checkout_page):
    checkout_page.locator("#remove-coupon").click()
    assert total(checkout_page) == "$400.00"
    checkout_page.locator("#quantity").fill("1")
    checkout_page.locator("#quantity").blur()
    assert total(checkout_page) == "$80.00"
'''
    repaired = restore_coupon_setup(source)
    assert repaired.index("$400") < repaired.index("BUILD20") < repaired.index("$320")
    assert repaired.index("$320") < repaired.index("#quantity") < repaired.index("$80")
    assert restore_coupon_setup(repaired) == repaired
    plain = source.replace("$80.00", "$100.00")
    assert restore_coupon_setup(plain) == plain


def test_initial_submission_adds_missing_setup_without_editing_app_or_assertions(tmp_path):
    from harness_demo.harness.policy import WritePolicy
    from harness_demo.tools.executor import ToolExecutor

    workspace = tmp_path / "checkout"
    shutil.copytree(STARTER_ROOT, workspace)
    tools = ToolExecutor(
        WritePolicy.harnessed(workspace),
        SimpleNamespace(emit=lambda *args, **kwargs: None),
        max_calls=1,
        allowed_tools={"submit_candidate"},
    )
    source = '''def test_price(checkout_page):
    checkout_page.locator("#reset-demo").click()
    assert total(checkout_page) == "$100.00"
    checkout_page.locator("#quantity").fill("6")
    checkout_page.locator("#quantity").blur()
    assert total(checkout_page) == "$320.00"
'''
    args = {"app_js": "// candidate", "test_path": "tests/test_price.py", "test_content": source}
    result = json.loads(tools.call("submit_candidate", json.dumps(args)))
    assert result["ok"] and result["setup_added"]
    assert (workspace / "app.js").read_text() == args["app_js"]
    revised = (workspace / args["test_path"]).read_text()
    assert revised.index("$100") < revised.index("BUILD20") < revised.index("$320")
    assert all(line in revised.splitlines() for line in source.splitlines())
