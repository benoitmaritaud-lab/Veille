"""Client HTTP partagé, avec un User-Agent générique."""
import httpx

# Certains sites publics refusent les clients sans en-têtes de navigateur.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9",
}


def client() -> httpx.Client:
    return httpx.Client(
        headers=HEADERS,
        timeout=httpx.Timeout(30.0),
        follow_redirects=True,
    )
