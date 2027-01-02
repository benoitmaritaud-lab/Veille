import gzip

import httpx
import pytest

from veille.dvf import Livraison, collecter, haversine_m, parse_ventes, statistiques

ENTETE = "id_mutation,date_mutation,numero_disposition,nature_mutation,valeur_fonciere,adresse_numero,adresse_nom_voie,code_postal,code_commune,id_parcelle,type_local,surface_reelle_bati,nombre_pieces_principales,longitude,latitude\n"


def csv(*lignes):
    return ENTETE + "\n".join(lignes) + "\n"


def test_vente_simple_appartement():
    v = parse_ventes(csv("M1,2025-03-10,1,Vente,300000,16,BD GALLIENI,93360,93049,P1,Appartement,60,3,2.508,48.862"))
    assert len(v) == 1
    assert v[0].prix_m2 == 5000 and v[0].type == "Appartement" and v[0].pieces == 3


def test_lignes_dupliquees_meme_logement_gardees():
    v = parse_ventes(csv(
        "M2,2025-04-01,1,Vente,400000,1,RUE A,93360,93049,P2,Appartement,100,5,2.5,48.86",
        "M2,2025-04-01,1,Vente,400000,1,RUE A,93360,93049,P2,Appartement,100,5,2.5,48.86",
        "M2,2025-04-01,1,Vente,400000,1,RUE A,93360,93049,P2,Dépendance,,,2.5,48.86",
    ))
    assert len(v) == 1 and v[0].prix_m2 == 4000


def test_maisons_exclues():
    v = parse_ventes(csv("M9,2025-04-01,1,Vente,400000,1,RUE A,93360,93049,P9,Maison,100,5,2.5,48.86"))
    assert v == []


def test_plusieurs_logements_ou_non_vente_exclus():
    v = parse_ventes(csv(
        "M3,2025-04-01,1,Vente,800000,1,RUE B,93360,93049,P3,Appartement,50,2,2.5,48.86",
        "M3,2025-04-01,1,Vente,800000,1,RUE B,93360,93049,P3,Appartement,70,3,2.5,48.86",
        "M4,2025-04-01,1,Echange,200000,2,RUE C,93360,93049,P4,Appartement,40,2,2.5,48.86",
        "M5,2025-04-01,1,Vente,1,3,RUE D,93360,93049,P5,Appartement,40,2,2.5,48.86",
    ))
    assert v == []


def test_statistiques_par_semestre():
    v = parse_ventes(csv(
        "A,2025-02-01,1,Vente,200000,1,R,1,1,P,Appartement,40,2,2.5,48.86",
        "B,2025-05-01,1,Vente,300000,1,R,1,1,P,Appartement,50,2,2.5,48.86",
        "C,2025-09-01,1,Vente,350000,1,R,1,1,P,Appartement,50,2,2.5,48.86",
    ))
    s = statistiques(v)["Appartement"]
    assert s["nombre"] == 3 and s["mediane_m2"] == 6000
    assert [p["periode"] for p in s["par_semestre"]] == ["2025-S1", "2025-S2"]
    assert s["par_semestre"][0]["mediane_m2"] == 5500


def test_haversine():
    assert 1050 < haversine_m(48.86, 2.50, 48.87, 2.50) < 1150


def test_vefa_exclue():
    v = parse_ventes(csv("M6,2025-04-01,1,Vente en l'état futur d'achèvement,300000,1,RUE E,93360,93049,P6,Appartement,60,3,2.5,48.86"))
    assert v == []


QUARTIER = {"code_insee": "93049", "centre_defaut": [48.86, 2.5], "rayon_m": 600}
STATIQUE = "https://static.data.gouv.fr/resources/dvf/x"


class Source:
    """Imite data.gouv.fr et compte les fichiers téléchargés."""

    def __init__(self):
        self.telecharges, self.panne = [], False
        self.fichiers = {"full-2025.csv.gz": ("2026-10-20", csv("A,2025-02-01,1,Vente,200000,1,R,93360,93049,P,Appartement,40,2,2.5,48.86"))}

    def repondre(self, req):
        if self.panne:
            return httpx.Response(503)
        nom = req.url.path.rsplit("/", 1)[1]
        if nom in self.fichiers:
            self.telecharges.append(nom)
            return httpx.Response(200, stream=httpx.ByteStream(gzip.compress(self.fichiers[nom][1].encode())))
        res = [{"url": f"{STATIQUE}/{n}", "last_modified": f"{d}T11:00:00.1+00:00"} for n, (d, _) in self.fichiers.items()]
        res.append({"url": f"{STATIQUE}/dvf.csv.gz", "last_modified": "2026-10-21T00:00:00"})
        return httpx.Response(200, json={"resources": res})

    def collecter(self, publie=None):
        http = httpx.Client(transport=httpx.MockTransport(self.repondre))
        return collecter(http, QUARTIER, Livraison(http, {"93049", "31555"}), publie)


def test_nouvelle_livraison_detectee_et_telechargee_une_seule_fois():
    src = Source()
    un = src.collecter()
    assert un["derniere_vente"] == "2025-02-01" and src.telecharges == ["full-2025.csv.gz"]
    assert src.collecter({**un, "statut": "ok"}) == un and len(src.telecharges) == 1
    src.fichiers["full-2026-s1.csv.gz"] = ("2026-10-20", csv(
        "B,2026-06-10,1,Vente,210000,1,R,93360,93049,P,Appartement,40,2,2.5,48.86",
        "C,2026-06-11,1,Vente,210000,1,R,31200,31555,P,Appartement,40,2,2.5,48.86"))
    deux = src.collecter(un)
    assert [v["date"] for v in deux["ventes"]] == ["2026-06-10", "2025-02-01"]
    assert deux["commune"]["Appartement"]["nombre"] == 2


def test_ancien_format_publie_est_remplace():
    assert Source().collecter({"ventes": [{"id": "vieux"}], "statut": "ok"})["ventes"][0]["id"] == "A"


def test_panne_garde_les_ventes_avec_une_alerte_puis_se_retablit():
    src = Source()
    un = src.collecter()
    src.panne = True
    en_panne = src.collecter(un)
    assert en_panne["ventes"] == un["ventes"] and en_panne["erreurs"]
    with pytest.raises(httpx.HTTPError):
        src.collecter()
    src.panne = False
    assert src.collecter({**en_panne, "statut": "partiel"}) == un


def test_fichiers_introuvables_signales():
    src = Source()
    src.fichiers = {}
    with pytest.raises(ValueError):
        src.collecter()
