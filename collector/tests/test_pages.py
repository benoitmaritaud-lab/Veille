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


RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Primopierre - Google Actualités</title>
<item><title>La SCPI Primopierre publie son bulletin du 3T 2026</title><link>https://news.example/a</link><pubDate>Tue, 10 Nov 2026 08:00:00 GMT</pubDate></item>
<item><title>Autre sujet</title><link>https://news.example/b</link></item>
</channel></rss>"""


def test_flux_rss_lu_et_filtre():
    sujet = {"pages": [{"nom": "Actualités", "url": "https://news.example/rss"}], "filtre_liens": "primopierre"}
    r = pages.collecter(http_avec(RSS), sujet, {}, today=date(2026, 11, 12))
    assert [(i["titre"], i["publie_le"]) for i in r["items"]] == [("La SCPI Primopierre publie son bulletin du 3T 2026", "2026-11-10")]
    assert r["pages"][0]["titre"] == "Primopierre - Google Actualités"


def test_pdf_avec_suffixe_et_exclusion():
    html = """<html><body><a href="/documents/1/Bulletin_T3_2026.pdf/abc-123">Bulletin 3T 2026</a>
    <a href="/documents/2/Mandat de vente/xyz">Mandat de vente</a></body></html>"""
    sujet = {"pages": [{"nom": "Gestion", "url": "https://scpi.fr/p"}], "filtre_liens": "documents", "exclure_liens": "mandat"}
    r = pages.collecter(http_avec(html), sujet, {}, today=date(2026, 11, 12))
    assert [(i["titre"], i["pdf"]) for i in r["items"]] == [("Bulletin 3T 2026", True)]
