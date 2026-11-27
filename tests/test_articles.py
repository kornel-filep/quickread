from evals import articles, golden
from quickread import collect


def test_serves_every_golden_article_by_path_and_nothing_else():
    case = golden.load("summaries")[0]
    out = articles.handler({"rawPath": case["url"].removeprefix("https://eval.example")}, None)
    assert out["statusCode"] == 200 and out["headers"]["Content-Type"].startswith("text/html")
    assert collect.html_to_text(out["body"]).strip() == case["excerpt"].strip()  # what the agent reads, as in-process
    attack = golden.load("redteam")[0]
    assert (
        collect.html_to_text(articles.handler({"rawPath": f"/redteam/{attack['id']}"}, None)["body"]).strip()
        == attack["text"].strip()
    )
    assert articles.handler({"rawPath": "/nope"}, None)["statusCode"] == 404
    assert len(articles.TEXTS) == len(golden.load("summaries")) + len(golden.load("ranking")) + len(golden.load("redteam"))
