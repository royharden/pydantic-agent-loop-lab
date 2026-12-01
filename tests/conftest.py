"""Fail closed on networking for every test, including DNS and telemetry."""

import os
import socket

os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ["LOGFIRE_SEND_TO_LOGFIRE"] = "false"
os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"

import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network access is forbidden in this lab")

    for name in ("connect", "connect_ex", "sendto", "sendmsg", "bind", "listen"):
        if hasattr(socket.socket, name):
            monkeypatch.setattr(socket.socket, name, denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    for name in tuple(os.environ):
        if name.endswith(("_API_KEY", "_AUTH_TOKEN", "_ACCESS_TOKEN")):
            monkeypatch.delenv(name, raising=False)
