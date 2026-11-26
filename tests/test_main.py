import main


def test_routes_the_podcast_agent_and_checks_its_input(monkeypatch):
    seen = []
    monkeypatch.setattr(
        main.agents, "run_podcast_agent", lambda items, topics, session_id: seen.append(session_id) or {"podcast": "p"}
    )
    assert main.handle({"agent": "podcast", "items": [], "topics": []}, "s1") == {"podcast": "p"} and seen == ["s1"]
    assert "needs 'items'" in main.handle({"agent": "podcast", "items": "x", "topics": []}, "s1")["error"]
    assert main.handle({"agent": "nope"}, "s1") == {"error": "unknown agent"}
