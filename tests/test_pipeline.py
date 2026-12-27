"""The model is faked here, so these tests need neither Ollama nor a GPU."""
import json

import pytest

from finagent import llm, pipeline
from finagent.search import BM25

REGIONS = [
    {"id": "p7-0", "page": 7, "kind": "table", "section": "Accounts", "title": "Expenses (in crore)",
     "text": "Particulars | 2025 | 2024\nInsurance | 301 | 210"},
    {"id": "p9-0", "page": 9, "kind": "text", "section": "Board", "title": "", "text": "The board met in insurance week."},
]


@pytest.fixture
def model(monkeypatch):
    class Model:
        form = {"pages": [7], "value": "301", "formula": "", "unit": "crore", "found": True}
        error = None
        calls = []

        def ask(self, messages, schema=None, tools=None):
            self.calls.append(messages)
            if self.error:
                raise self.error
            return llm.Reply("", 1.5, 100, 20, data=self.form)

    fake = Model()
    fake.calls = []
    monkeypatch.setattr(llm, "ask", fake.ask)
    return fake


def run():
    return pipeline.answer("How much was insurance in FY25?", BM25(REGIONS))


def test_value_is_copied_with_its_page(model):
    record = run()
    assert (record["found"], record["value"], record["unit"], record["pages"]) == (True, "301", "crore", [7])
    assert record["seconds"] == 1.5 and record["prompt_tokens"] == 100


def test_formula_replaces_the_models_own_arithmetic(model):
    model.form = {"pages": [7], "value": "50", "formula": "(301 - 210) / 210 * 100", "unit": "%", "found": True}
    assert run()["value"] == pytest.approx(43.333, rel=1e-3)


@pytest.mark.parametrize("raw, expected", [
    ('{"FY25": 222}', "222"), ("1,62,990", "1,62,990"), (" India ", "India"), ("301", "301"),
    ('{"FY25": 222, "FY24": 199}', '{"FY25": 222, "FY24": 199}'),  # two values: do not guess
])
def test_plain_value(raw, expected):
    assert pipeline.plain_value(raw) == expected


def test_not_found_gives_no_value(model):
    model.form = {"pages": [], "value": "999", "formula": "", "unit": "", "found": False}
    record = run()
    assert record["found"] is False and record["value"] is None and record["error"] is None


@pytest.mark.parametrize("formula", ["revenue / 2", "1 / 0"])
def test_bad_formula_is_an_error_and_is_not_retried(model, formula):
    model.form = {"pages": [7], "value": "5", "formula": formula, "unit": "", "found": True}
    record = run()
    assert record["error"] and record["value"] is None
    assert len(model.calls) == 1


def test_empty_answer_is_an_error(model):
    model.form = {"pages": [7], "value": " ", "formula": "", "unit": "", "found": True}
    assert run()["error"]


def test_model_error_is_recorded_but_server_error_stops_the_run(model):
    model.error = llm.ModelError("cut off")
    assert run()["error"] == "cut off"
    model.error = llm.ServerError("not running")
    with pytest.raises(llm.ServerError):
        run()


def test_file_run_never_shows_the_model_the_expected_answer(model, tmp_path):
    question = {"id": "q1", "type": "lookup", "question": "How much was insurance in FY25?", "answer": 987654,
                "unit": "crore", "evidence": [{"pdf_page": 7, "value": "987,654"}], "formula": None, "note": "secretnote"}
    (tmp_path / "q.jsonl").write_text(json.dumps(question), encoding="utf-8")
    (tmp_path / "r.jsonl").write_text("\n".join(map(json.dumps, REGIONS)), encoding="utf-8")
    out = tmp_path / "out.jsonl"
    pipeline.run_file(tmp_path / "q.jsonl", tmp_path / "r.jsonl", out)
    seen = json.dumps(model.calls)
    assert "Insurance | 301" in seen
    assert not any(secret in seen for secret in ("987654", "987,654", "secretnote", "lookup"))
    assert json.loads(out.read_text(encoding="utf-8"))["id"] == "q1"
    with pytest.raises(SystemExit):  # earlier results are never overwritten
        pipeline.run_file(tmp_path / "q.jsonl", tmp_path / "r.jsonl", out)
