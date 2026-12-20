"""Surveillance de pages web : relève les liens utiles et repère les nouveautés."""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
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


def extraire_flux(xml: str, filtre: str | None) -> tuple[list[dict], str]:
    """Lit un flux RSS 2.0 ou Atom (par ex. Google Actualités) et renvoie ses articles filtrés."""
    racine = ET.fromstring(xml)
    motif = re.compile(filtre, re.I) if filtre else None
    atom = "{http://www.w3.org/2005/Atom}"
    titre_flux = racine.findtext("channel/title") or racine.findtext(f"{atom}title") or "Flux"
    liens = []
    for it in racine.iter("item"):
        titre = re.sub(r"\s+", " ", it.findtext("title") or "").strip()
        url = (it.findtext("link") or "").strip()
        date_pub = it.findtext("pubDate")
        if url:
            liens.append((titre, url, date_pub))
    for it in racine.iter(f"{atom}entry"):
        lien = it.find(f"{atom}link")
        url = lien.get("href", "") if lien is not None else ""
        if url:
            liens.append(((it.findtext(f"{atom}title") or "").strip(), url, it.findtext(f"{atom}updated")))
    out = []
    for titre, url, date_pub in liens:
        if motif and not (motif.search(url) or motif.search(titre)):
            continue
        item = {"titre": titre[:200] or url, "url": url, "pdf": url.lower().endswith(".pdf")}
        if date_pub:
            try:
                item["publie_le"] = parsedate_to_datetime(date_pub).date().isoformat()
            except (TypeError, ValueError):
                item["publie_le"] = date_pub[:10]
        out.append(item)
    return out, titre_flux


def est_flux(texte: str) -> bool:
    debut = texte.lstrip()[:400].lower()
    return debut.startswith("<?xml") and ("<rss" in debut or "<feed" in debut) or debut.startswith(("<rss", "<feed"))


def extraire_liens(html: str, base_url: str, filtre: str | None) -> tuple[list[dict], str]:
    """Renvoie les liens filtrés de la page (ou du flux RSS) et le titre de la page."""
    if est_flux(html):
        return extraire_flux(html, filtre)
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
        chemin = urlparse(url).path.lower()
        est_pdf = chemin.endswith(".pdf") or ".pdf/" in chemin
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


MOIS = {"janvier": 1, "fevrier": 2, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
        "aout": 8, "août": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12, "décembre": 12}
_RE_JMA = re.compile(r"(?<!\d)(\d{1,2})[-_/. ](\d{1,2})[-_/. ](20\d{2})(?!\d)")
_RE_AMJ = re.compile(r"(?<!\d)(20\d{2})[-_/.]?(\d{2})[-_/.]?(\d{2})(?!\d)")
_RE_JMOIS = re.compile(r"(?<!\d)(\d{1,2})(?:er)?\s+(" + "|".join(MOIS) + r")\s+(20\d{2})", re.I)
_RE_AM = re.compile(r"/(20\d{2})-(\d{2})/")  # dossiers mensuels (…/files/2026-10/…)


def date_document(titre: str, url: str) -> str | None:
    """Devine la date d'un document d'après son titre ou son adresse (ex. « CM du 05-02-2025 »)."""
    from urllib.parse import unquote
    for texte in (titre, unquote(url)):
        for motif, ordre in ((_RE_JMOIS, "jma_mois"), (_RE_JMA, "jma"), (_RE_AMJ, "amj")):
            for m in motif.finditer(texte):
                try:
                    if ordre == "jma_mois":
                        d = date(int(m[3]), MOIS[m[2].lower()], int(m[1]))
                    elif ordre == "jma":
                        d = date(int(m[3]), int(m[2]), int(m[1]))
                    else:
                        d = date(int(m[1]), int(m[2]), int(m[3]))
                    return d.isoformat()
                except ValueError:
                    continue
    m = _RE_AM.search(url)
    if m and 1 <= int(m[2]) <= 12:
        return f"{m[1]}-{m[2]}-01"[:7]
    return None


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
            if sujet.get("exclure_liens"):
                exclu = re.compile(sujet["exclure_liens"], re.I)
                liens = [l for l in liens if not (exclu.search(l["url"]) or exclu.search(l["titre"]))]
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

            # Empreinte du texte visible (et non du HTML brut, dont les jetons changent à chaque visite).
            texte = r.text if est_flux(r.text) else _texte_principal(BeautifulSoup(r.text, "html.parser"))
            empreinte = hashlib.sha256(texte.encode()).hexdigest()[:16]
            ancienne = pages_etat.get(url, {})
            modifiee_le = ancienne.get("modifiee_le")
            if ancienne.get("empreinte") != empreinte and ancienne.get("v") == 2 and not est_flux(r.text):
                modifiee_le = None if premier_passage else today.isoformat()
            pages_etat[url] = {"empreinte": empreinte, "modifiee_le": modifiee_le, "v": 2}
            pages_out.append({"nom": page["nom"], "url": url, "titre": titre, "modifiee_le": modifiee_le})

            for l in liens:
                vu = connus.get(l["url"])
                if vu is None:
                    vu = "initial" if premier_passage else today.isoformat()
                    connus[l["url"]] = vu
                nouveau = vu != "initial" and (today - date.fromisoformat(vu)).days <= NOUVEAU_JOURS
                if not l.get("publie_le"):
                    d = date_document(l["titre"], l["url"])
                    if d:
                        l["date_doc"] = d
                items.append({**l, "source": page["nom"], "vu_le": None if vu == "initial" else vu, "nouveau": nouveau})

    dedup: dict[str, dict] = {}
    for it in items:
        dedup.setdefault(it["url"], it)
    tri = sorted(dedup.values(), key=lambda i: (i.get("publie_le") or i.get("date_doc") or i["vu_le"] or "", i["titre"]), reverse=True)
    return {"type": "pages", "pages": pages_out, "items": tri[:200], "erreurs": erreurs}
