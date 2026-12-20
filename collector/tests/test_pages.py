from datetime import date

import httpx

from veille import pages

HTML_V1 = """<html><head><title>Conseils 2026</title></head><body><main>
<a href="/docs/odj-cm-2026-02.pdf">Ordre du jour CM février 2026</a>
<a href="https://ailleurs.fr/x">Lien externe</a>
<a href="/contact">Contact</a>
</main></body></html>"""
HTML_V2 = HTML_V1.replace("</main>", '<a href="/docs/pv-cm-2026-02.pdf">PV CM février 2026</a></main>')


def http_avec(html):
    return httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text=html)))


SUJET = {"pages": [{"nom": "Mairie", "url": "https://ville.fr/conseils"}], "filtre_liens": r"\.pdf"}


def test_premier_passage_rien_de_nouveau_puis_detection():
    etat = {}
    r1 = pages.collecter(http_avec(HTML_V1), SUJET, etat, today=date(2026, 3, 1))
    assert [i["titre"] for i in r1["items"]] == ["Ordre du jour CM février 2026"]
    assert not r1["items"][0]["nouveau"]

    r2 = pages.collecter(http_avec(HTML_V2), SUJET, etat, today=date(2026, 3, 10))
    nouveaux = [i for i in r2["items"] if i["nouveau"]]
    assert [i["url"] for i in nouveaux] == ["https://ville.fr/docs/pv-cm-2026-02.pdf"]
    assert r2["pages"][0]["modifiee_le"] == "2026-03-10"
    assert r2["items"][0]["nouveau"]  # les nouveautés en tête


def test_erreur_reseau_signalee_sans_planter():
    http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    r = pages.collecter(http, SUJET, {}, today=date(2026, 3, 1))
    assert r["items"] == [] and r["erreurs"]


def test_site_qui_refuse_les_robots_devient_un_lien_a_ouvrir():
    http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(403)))
    r = pages.collecter(http, SUJET, {}, today=date(2026, 3, 1))
    assert r["erreurs"] == []
    assert r["pages"] == [{"nom": "Mairie", "url": "https://ville.fr/conseils", "titre": "Mairie",
                           "modifiee_le": None, "acces_refuse": True}]
