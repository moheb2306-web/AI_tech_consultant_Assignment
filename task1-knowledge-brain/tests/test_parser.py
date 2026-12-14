from ingestion.parser import hash_article, parse_article

HTML = """<html><head><title>x</title></head><body><nav>menu</nav>
<div class="breadcrumb"><a>Payments</a><a>Stripe</a></div>
<div class="article-body"><h1>Add a payment gateway</h1><p>Go to Settings.</p>
<img src="/img/step1.png" alt="Settings page"><img src="/img/logo.png"><img src="x.svg"></div>
</body></html>"""


def test_parse_article():
    article = parse_article(HTML, "https://help.example.com/a/1")
    assert article.title == "Add a payment gateway"
    assert article.path == "Payments > Stripe"
    assert "Go to Settings." in article.text
    assert "menu" not in article.text
    assert article.images == [("https://help.example.com/img/step1.png", "Settings page")]


def test_hash_changes_when_text_changes():
    first = parse_article(HTML, "https://help.example.com/a/1")
    second = parse_article(HTML.replace("Go to Settings.", "Go to Billing."), "https://help.example.com/a/1")
    assert hash_article(first) != hash_article(second)
