"""`miyagi serve`: loopback only, port 7531 unless told otherwise."""

import socket
from typing import Any

import pytest
from starlette.applications import Starlette

from miyagi import MiyagiError, cli
from miyagi.instance import Instance
from miyagi.web import serve


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """What uvicorn would have been asked to run."""
    seen: list[dict[str, Any]] = []

    def fake_run(app: Starlette, **kwargs: Any) -> None:
        seen.append({"app": app, **kwargs})

    monkeypatch.setattr(serve.uvicorn, "run", fake_run)
    return seen


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# @openspec web-ui#serve
def test_serve_binds_to_loopback_on_7531(instance: Instance, calls: list[dict[str, Any]]) -> None:
    """The default is 127.0.0.1:7531."""
    assert serve.DEFAULT_PORT == 7531
    serve.serve(instance, port=_free_port())

    assert calls[0]["host"] == "127.0.0.1"
    assert isinstance(calls[0]["app"], Starlette)


def test_serve_through_the_cli(
    instance: Instance, calls: list[dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    """`miyagi serve --port` picks the port."""
    port = _free_port()

    assert cli.main(["--root", str(instance.root), "serve", "--port", str(port)]) == 0
    assert calls[0]["port"] == port
    assert f"http://127.0.0.1:{port}/" in capsys.readouterr().out


# @openspec web-ui#port-taken
def test_port_taken(
    instance: Instance, calls: list[dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    """A port in use is refused with a non-zero status."""
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        port = taken.getsockname()[1]

        with pytest.raises(MiyagiError, match="in use"):
            serve.serve(instance, port=port)
        assert cli.main(["--root", str(instance.root), "serve", "--port", str(port)]) == 1
    assert calls == []
    assert "in use" in capsys.readouterr().err
