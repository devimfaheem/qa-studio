"""Reads the app's start page so generated tests use what is really there.

Loads only the public start URL: no login, no credentials.
"""
import logging
from dataclasses import dataclass

log = logging.getLogger("qa.page")
MAX_TEXT = 4000  # page text sent to the model; keeps the prompt inside ~8k context

SNAPSHOT_JS = """() => {
  const clean = s => (s || '').replace(/\\s+/g, ' ').trim();
  const list = (sel, fn) => [...new Set([...document.querySelectorAll(sel)].map(fn).map(clean).filter(Boolean))].slice(0, 30);
  return {
    title: document.title,
    headings: list('h1,h2,h3', e => e.innerText),
    links: list('a[href]', e => !/^skip to/i.test(clean(e.innerText)) && clean(e.innerText) && `${clean(e.innerText)} -> ${e.getAttribute('href')}`),
    buttons: list('button,[role=button],input[type=submit],input[type=button]', e => e.innerText || e.value),
    inputs: list('input:not([type=hidden]):not([type=submit]):not([type=button]),textarea,select',
                 e => e.labels?.[0]?.innerText || e.placeholder || e.name || e.type),
    text: document.body ? document.body.innerText : ''
  };
}"""


@dataclass
class PageInfo:
    summary: str  # compact description for the prompt
    text: str  # full visible text, to check what the model claims is there
    interactive: bool  # False: no forms, buttons or other pages, so nothing new can appear
    url: str = ""
    title: str = ""


def _describe(d: dict, url: str) -> PageInfo:
    parts = [f"Page title: {d['title']}"]
    for label, key in (("Headings", "headings"), ("Links", "links"), ("Buttons", "buttons"),
                       ("Input fields", "inputs")):
        parts.append(f"{label}: " + ("; ".join(d[key]) if d[key] else "NONE"))
    parts.append("Visible text:\n" + d["text"][:MAX_TEXT])
    hrefs = [link.split(" -> ")[-1] for link in d["links"]]
    other_pages = any(not h.startswith(("#", "mailto:", "tel:", "http"))
                      and not h.lower().endswith((".pdf", ".zip", ".doc", ".docx", ".png", ".jpg"))
                      for h in hrefs)
    return PageInfo("\n".join(parts), f"{d['title']}\n{d['text']}",
                    bool(d["inputs"] or d["buttons"] or other_pages), url, d["title"])


async def snapshot(url: str) -> PageInfo | None:
    """None if the page cannot be read; generation then works from the criteria alone."""
    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(chromium_sandbox=False)
            try:
                page = await browser.new_page(viewport={"width": 1280, "height": 900})
                response = await page.goto(url, wait_until="load", timeout=30000)
                if response is not None and response.status >= 400:
                    log.warning("start page %s returned %s", url, response.status)
                    return None
                await page.wait_for_timeout(1500)  # let client-side rendering settle
                return _describe(await page.evaluate(SNAPSHOT_JS), page.url)
            finally:
                await browser.close()
    except Exception as e:
        log.warning("could not read %s: %s", url, e)
        return None
