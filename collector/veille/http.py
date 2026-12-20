"""Client HTTP partagé, avec un User-Agent générique."""
import httpx

USER_AGENT = "veille-quartier/0.1 (collecteur de veille personnelle)"


def client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(30.0),
        follow_redirects=True,
    )
