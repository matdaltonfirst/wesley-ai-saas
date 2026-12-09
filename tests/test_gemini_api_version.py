"""The Gemini client must be pinned to v1beta.

System instructions are rejected on v1 ("Developer instruction is not enabled for
api version v1"), which silently broke every public chatbot answer when the SDK
default moved. Every caller goes through gemini_client.new_client().
"""

import pathlib

import gemini_client


def test_new_client_is_pinned_to_v1beta(monkeypatch):
    seen = {}
    monkeypatch.setattr(gemini_client.genai, "Client", lambda **kw: seen.update(kw))
    gemini_client.new_client("test-key")
    assert seen["http_options"].api_version == "v1beta"


def test_no_module_builds_its_own_client():
    root = pathlib.Path(__file__).resolve().parent.parent
    offenders = [
        p.name for p in root.glob("*.py")
        if p.name != "gemini_client.py" and "genai.Client(" in p.read_text()
    ]
    assert offenders == []
