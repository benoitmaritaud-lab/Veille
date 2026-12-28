from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from veille import energie

AUJ = date(2026, 12, 21)


def ligne(d, nuc=40000, ech=-10000, n=48):
    return {"date": d.isoformat(), "nucleaire": nuc, "echanges": ech, "n": n, "m": n}


def serie(debut, fin, **k):
    return [ligne(debut + timedelta(days=i), **k) for i in range((fin - debut).days + 1)]


def http_avec(consolide, reel):
    def rep(req):
        return httpx.Response(200, json={"results": consolide if energie.CONSOLIDE in req.url.path else reel})
    return httpx.Client(transport=httpx.MockTransport(rep))


def test_cumul_sur_12_mois_et_5_ans():
    cons = serie(date(2020, 11, 1), date(2026, 9, 30))
    # Le temps réel recouvre septembre (valeurs différentes, ignorées) et s'arrête à un jour incomplet.
    reel = serie(date(2026, 9, 1), date(2026, 9, 30), nuc=1, n=96) + serie(date(2026, 10, 1), date(2026, 12, 19), n=96) \
        + [ligne(date(2026, 12, 20), n=30), ligne(AUJ, n=96)]
    r = energie.collecter(http_avec(cons, reel), today=AUJ)
    assert r["derniere_date"] == "2026-12-19"
    assert r["points"][0]["date"] == "2021-12-19" and r["points"][-1]["date"] == "2026-12-19"
    # 40 GW et 10 GW exportés pendant 8 760 h ; imports positifs dans éCO2mix, donc signe inversé.
    assert r["points"][-1]["valeurs"] == [350.4, 87.6]
    assert {f"{a}-12-19" for a in range(2021, 2027)} <= {p["date"] for p in r["points"]}


def test_changement_d_heure():
    assert [energie.heures(d) for d in (date(2026, 3, 29), date(2026, 6, 1), date(2026, 10, 25))] == [23, 24, 25]


def test_petit_trou_interpole_grand_trou_refuse():
    j = {date(2026, 1, 1): (1.0, 0.0), date(2026, 1, 3): (3.0, 1.0)}
    comble, n = energie.combler(j)
    assert n == 1 and comble[date(2026, 1, 2)] == (2.0, 0.5)
    with pytest.raises(ValueError):
        energie.combler({date(2026, 1, 1): (1.0, 0.0), date(2026, 2, 1): (1.0, 0.0)})


def test_historique_trop_court_refuse():
    with pytest.raises(ValueError):
        energie.collecter(http_avec(serie(date(2023, 1, 1), date(2026, 12, 19)), []), today=AUJ)


def http_puissances(consolide, reel):
    def rep(req):
        return httpx.Response(200, json=consolide if energie.CONSOLIDE in req.url.path else reel)
    return httpx.Client(transport=httpx.MockTransport(rep))


def releves(debut, fin, pas, ech):
    out, t = [], debut
    while t <= fin:
        out.append({"date_heure": t.isoformat(), "ech_physiques": ech, "gaz": 3000, "fioul": 100})
        t += timedelta(minutes=pas)
    return out


def test_puissance_au_quart_d_heure_sur_un_an():
    fin = datetime(2026, 12, 21, 20, 30, tzinfo=timezone.utc)
    cons = releves(fin - timedelta(days=380), datetime(2026, 11, 30, 22, 30, tzinfo=timezone.utc), 30, 2000)
    reel = releves(datetime(2026, 11, 30, 23, tzinfo=timezone.utc), fin, 15, -10000)
    del reel[-3]  # un relevé absent reste un trou
    reel.append({"date_heure": "2026-12-21T20:45:00+00:00", "ech_physiques": None, "gaz": None, "fioul": None})
    r = energie.collecter_puissance(http_puissances(cons, reel), fin)
    assert r["debut"] == "2025-12-21T20:30:00+00:00"
    v = r["valeurs"]
    assert len(v) == 365 * 96 + 1
    assert v[0] == v[1] == -5100 and v[-1] == 6900  # importateur puis exportateur
    assert [i for i, x in enumerate(v) if x is None] == [len(v) - 3]
    assert "30/11/2026" in r["avertissement"]


def graphe(fin):
    """Graphe à pas fin dont les données s'arrêtent à `fin`."""
    return {"type": "puissance", "debut": (fin - timedelta(minutes=30)).isoformat(), "pas_minutes": 15, "valeurs": [1, 2]}


def test_table_en_rechargement_on_reessaie():
    maintenant = datetime.now(timezone.utc)
    reponses = [graphe(maintenant - timedelta(days=12)), graphe(maintenant)]
    pauses = []
    r = energie.collecter_fiable(lambda http: reponses.pop(0), None, pause=pauses.append)
    assert r == graphe(maintenant) and len(pauses) == 1


def test_jamais_remplace_par_plus_ancien():
    maintenant = datetime.now(timezone.utc)
    hier, vieux = graphe(maintenant - timedelta(days=1)), graphe(maintenant - timedelta(days=12))
    publie = {**hier, "id": "x", "titre": "t", "mis_a_jour": "m", "statut": "ok"}
    r = energie.collecter_fiable(lambda http: vieux, None, publie, pause=lambda s: None)
    assert r["debut"] == hier["debut"] and r["erreurs"] and "statut" not in r

    def panne(http):
        raise httpx.ConnectError("panne")
    assert energie.collecter_fiable(panne, None, publie, pause=lambda s: None)["debut"] == hier["debut"]
    with pytest.raises(httpx.ConnectError):
        energie.collecter_fiable(panne, None, pause=lambda s: None)


def test_cumul_a_jour_jusqu_a_hier():
    matin = datetime(2026, 12, 24, 6, tzinfo=timezone.utc)
    assert energie.a_jour({"type": "courbes", "derniere_date": "2026-12-23"}, matin)
    assert not energie.a_jour({"type": "courbes", "derniere_date": "2026-12-06"}, matin)


def http_nucleaire(horaire, consolide, reel):
    def rep(req):
        if energie.NUCLEAIRE_HORAIRE in req.url.path:
            return httpx.Response(200, json=horaire)
        return httpx.Response(200, json={"results": consolide if energie.CONSOLIDE in req.url.path else reel})
    return httpx.Client(transport=httpx.MockTransport(rep))


def test_nucleaire_par_annee():
    debut = datetime(2009, 12, 31, tzinfo=timezone.utc)
    horaire = [{"horodate": (debut + timedelta(hours=h)).isoformat(), "production_nette": 50.0} for h in range(731 * 24)]
    cons = serie(date(2012, 1, 1), date(2026, 10, 31))
    reel = serie(date(2026, 11, 1), date(2026, 12, 20), nuc=45000, n=96) + [ligne(AUJ, n=30)]
    r = energie.collecter_nucleaire_annees(http_nucleaire(horaire, cons, reel), today=AUJ)
    a = r["annees"]
    assert list(a) == [str(y) for y in range(2010, 2027)]
    assert [len(a[y]) for y in ("2010", "2011", "2012", "2025", "2026")] == [365, 365, 366, 365, 354]
    assert a["2010"][0] == a["2011"][-1] == 50000 and a["2012"][0] == 40000 and a["2026"][-1] == 45000
    assert None not in a["2010"] + a["2026"] and r["derniere_date"] == "2026-12-20"

    with pytest.raises(ValueError):  # 2010 et 2011 absents
        energie.collecter_nucleaire_annees(http_nucleaire([], cons, reel), today=AUJ)
