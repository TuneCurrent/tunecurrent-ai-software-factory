from unittest.mock import Mock, patch

import pytest

from scripts.ollama_check import main


@pytest.mark.parametrize(
    ("responses", "message", "code"),
    [
        ([b'{"models":[{"name":"qwen4:latest"}]}'], "qwen4:latest installed", 0),
        ([b'{"models":[{"name":"qwen4:other"}]}'], "qwen4:latest missing", 1),
        ([b'{"models":[null]}'], "Malformed", 1),
        ([b"private invalid JSON"], "Malformed", 1),
        ([TimeoutError("private")], "timed out", 1),
        ([ConnectionRefusedError("private")], "unavailable", 1),
    ],
)
def test_check(
    responses: list[bytes | Exception], message: str, code: int, capsys: pytest.CaptureFixture[str]
) -> None:
    with patch("scripts.ollama_check.HTTPConnection") as connection:
        client = connection.return_value
        client.getresponse.return_value = Mock(status=200)
        client.getresponse.return_value.read.side_effect = [b'{"version":"0.40.21"}', *responses]
        assert main() == code
        output = capsys.readouterr().out
        assert message in output and "private" not in output
        assert [call.args for call in client.request.call_args_list] == [
            ("GET", "/api/version"),
            ("GET", "/api/tags"),
        ]


def test_server_unavailable(capsys: pytest.CaptureFixture[str]) -> None:
    with patch("scripts.ollama_check.HTTPConnection") as connection:
        connection.return_value.getresponse.return_value.status = 503
        assert main() == 1
        assert "unavailable" in capsys.readouterr().out
