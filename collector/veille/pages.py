"""Surveillance de pages web : relève les liens utiles et repère les nouveautés."""
from __future__ import annotations

import hashlib
import re
from datetime import date
from urllib.parse import urljoin, urldefrag, urlparse

import httpx
from bs4 import BeautifulSoup

NOUVEAU_JOURS = 45
# Codes renvoyés par les sites qui refusent les lectures automatiques.
ACCES_REFUSE = {401, 403, 418, 429}


def _texte_principal(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    return re.sub(r"\s+", " ", main.get_text(" ", strip=True))


def extraire_liens(html: str, base_url: str, filtre: str | None) -> tuple[list[dict], str]:
    """Renvoie les liens filtrés de la page et une empreinte de son texte principal."""
    soup = BeautifulSoup(html, "html.parser")
    titre_page = soup.title.get_text(strip=True) if soup.title else base_url
    motif = re.compile(filtre, re.I) if filtre else None
    hote = urlparse(base_url).netloc
    vus: dict[str, dict] = {}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        url = urldefrag(urljoin(base_url, href))[0]
        texte = re.sub(r"\s+", " ", a.get_text(" ", strip=True)) or a.get("title", "") or url.rsplit("/", 1)[-1]
        est_pdf = url.lower().endswith(".pdf")
        if not est_pdf and urlparse(url).netloc != hote:
            continue
        if url.rstrip("/") == base_url.rstrip("/"):
            continue
        if motif and not (motif.search(url) or motif.search(texte)):
            continue
        if url not in vus or len(texte) > len(vus[url]["titre"]):
            vus[url] = {"titre": texte[:200], "url": url, "pdf": est_pdf}
    empreinte = hashlib.sha256(_texte_principal(soup).encode()).hexdigest()[:16]
    return list(vus.values()), titre_page


def _urls_page(page: dict, today: date) -> list[str]:
    url = page["url"]
    if "{annee}" in url:
        return [url.format(annee=today.year), url.format(annee=today.year - 1)]
    return [url]


def collecter(http: httpx.Client, sujet: dict, etat: dict, today: date | None = None) -> dict:
    """etat : dictionnaire persistant {url: date de première détection, "_pages": {url: empreinte}}."""
    today = today or date.today()
    premier_passage = not etat
    connus: dict = etat.setdefault("liens", {})
    pages_etat: dict = etat.setdefault("pages", {})
    items: list[dict] = []
    pages_out: list[dict] = []
    erreurs: list[str] = []

    for page in sujet.get("pages", []):
        for url in _urls_page(page, today):
            try:
                r = http.get(url)
                if r.status_code == 404 and "{annee}" in page["url"]:
                    continue
                r.raise_for_status()
            except httpx.HTTPStatusError as e:
                code = e.response.status_code
                if code in ACCES_REFUSE:
                    if any(p.get("acces_refuse") and p["nom"] == page["nom"] for p in pages_out):
                        continue  # page « {annee} » : un seul lien suffit
                    # Le site bloque les robots : on garde la page comme lien à ouvrir à la main.
                    pages_out.append({"nom": page["nom"], "url": url, "titre": page["nom"],
                                      "modifiee_le": pages_etat.get(url, {}).get("modifiee_le"),
                                      "acces_refuse": True})
                else:
                    erreurs.append(f"{page['nom']} : HTTP {code}")
                continue
            except httpx.HTTPError as e:
                erreurs.append(f"{page['nom']} : {e.__class__.__name__}")
                continue
            liens, titre = extraire_liens(r.text, str(r.url), sujet.get("filtre_liens"))
            if page.get("suivre"):
                for sous in [l for l in liens if not l["pdf"] and re.search(page["suivre"], l["url"], re.I)][:20]:
                    try:
                        rs = http.get(sous["url"])
                        rs.raise_for_status()
                    except httpx.HTTPError:
                        continue
                    sous_liens, _ = extraire_liens(rs.text, str(rs.url), sujet.get("filtre_liens"))
                    for l in sous_liens:
                        l["groupe"] = sous["titre"]
                    liens.extend(sous_liens)

            empreinte = hashlib.sha256(r.text.encode()).hexdigest()[:16]
            ancienne = pages_etat.get(url, {})
            modifiee_le = ancienne.get("modifiee_le")
            if ancienne.get("empreinte") != empreinte:
                modifiee_le = None if premier_passage or not ancienne else today.isoformat()
            pages_etat[url] = {"empreinte": empreinte, "modifiee_le": modifiee_le}
            pages_out.append({"nom": page["nom"], "url": url, "titre": titre, "modifiee_le": modifiee_le})

            for l in liens:
                vu = connus.get(l["url"])
                if vu is None:
                    vu = "initial" if premier_passage else today.isoformat()
                    connus[l["url"]] = vu
                nouveau = vu != "initial" and (today - date.fromisoformat(vu)).days <= NOUVEAU_JOURS
                items.append({**l, "source": page["nom"], "vu_le": None if vu == "initial" else vu, "nouveau": nouveau})

    dedup: dict[str, dict] = {}
    for it in items:
        dedup.setdefault(it["url"], it)
    tri = sorted(dedup.values(), key=lambda i: (i["vu_le"] or "", i["titre"]), reverse=True)
    return {"type": "pages", "pages": pages_out, "items": tri[:200], "erreurs": erreurs}
