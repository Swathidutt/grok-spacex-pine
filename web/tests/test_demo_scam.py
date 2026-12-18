"""The Scam Shield demo page: served, clearly fake, and unable to do anything."""

from __future__ import annotations

import re

import pytest
from starlette.testclient import TestClient

from web import server


@pytest.fixture
def page():
    r = TestClient(server.app).get("/demo-scam")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    return r


def test_shows_lookalike_url_offer_button_contract_and_banner(page):
    html = page.text
    assert "uniswap-airdrop-claim.xyz" in html
    assert "UNISWAP AIRDROP: claim 5,000 UNI" in html
    assert "Connect wallet" in html
    assert re.search(r"0x[0-9a-fA-F]{40}", html)
    assert "Demo page for Pine's Scam Shield. Not a real site." in html


def test_no_scripts_forms_or_external_resources(page):
    html = page.text.lower()
    assert "<script" not in html and "<form" not in html and "<iframe" not in html
    assert not re.search(r"\son[a-z]+\s*=", html)          # no inline event handlers
    assert not re.search(r"(src|href|action)\s*=\s*[\"']?(https?:)?//", html)  # nothing external
    assert "ethereum.request" not in html and "window.ethereum" not in html


def test_connect_button_is_inert(page):
    assert re.search(r"<button[^>]*type=\"button\"[^>]*disabled", page.text)


def test_csp_blocks_scripts_and_form_posts(page):
    csp = page.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "form-action 'none'" in csp and "script-src" not in csp
    assert page.headers["x-robots-tag"] == "noindex, nofollow"


def test_index_links_to_demo_in_new_tab():
    html = TestClient(server.app).get("/").text
    assert re.search(r'<a href="/demo-scam" target="_blank" rel="noopener noreferrer">🛡️ Scam Shield demo</a>', html)
