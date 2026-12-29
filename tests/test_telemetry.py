import json

import pytest

from factory import telemetry as t
from scripts.monitor import dashboards


@pytest.mark.parametrize("flags", ["01", "03"])
def test_context(flags: str) -> None:
    p = "00-" + "a" * 32 + "-" + "b" * 16 + "-" + flags
    assert t.valid(p)
    assert t.PROP.extract({"traceparent": p})
    for bad in ["", p + "\n", p + ";private", p.replace("a", "0"), p.replace("b", "0"), "a" * 4096]:
        assert not t.valid(bad)


def test_no_user_attributes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(t, "ROLE", "api")
    with pytest.raises(ValueError), t.span("private" * 1024):
        pass
    with pytest.raises(RuntimeError), t.span("postgres.intent", link="secret-canary"):
        raise RuntimeError("secret-canary")
    line = capsys.readouterr().out
    assert "canary" not in line and json.loads(line)["outcome"] == "error"


def test_offline_exporter(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(**kwargs: object) -> None:
        raise OSError

    monkeypatch.setattr(t, "ROLE", "offline")
    monkeypatch.setattr(t, "OTLPSpanExporter", offline)
    t.configure("api")
    with t.span("http"):
        assert t.ROLE == "api"


def test_panels() -> None:
    assert len(dashboards()) == 6
    for board in dashboards().values():
        for panel in json.loads(board)["panels"]:
            assert panel["targets"][0]["expr"] and panel["fieldConfig"]["defaults"]["unit"]
