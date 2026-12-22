"""eBay nella caccia, senza rete: risposte finte come quelle della Browse API.
Esegui: python tests/test_ebay.py"""

import json
import os
import sys
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
DATA = Path(tempfile.mkdtemp(prefix="segretario-ebay-"))
os.environ.update({"SEGRETARIO_DATA": str(DATA), "SEGRETARIO_PUBLIC_HOST": "127.0.0.1", "TELEGRAM_BOT_TOKEN": "",
                   "ROUTINE_FIRE_URL": "", "GROQ_API_KEY": "", "LINKS_STATS_KEY": "", "KEEP_MCP_URL": "",
                   "CALENDAR_ICS_URL": "", "POSTINO_DB": "", "EBAY_CLIENT_ID": "", "EBAY_CLIENT_SECRET": ""})

import caccia  # noqa: E402
import ebay  # noqa: E402
import server  # noqa: E402


def voce(n, titolo, prezzo, sped="5.00", cond="3000", valuta="EUR"):
    v = {"itemId": f"v1|{n}|0", "legacyItemId": str(n), "title": titolo, "conditionId": cond, "condition": "Usato",
         "price": {"value": prezzo, "currency": valuta}, "seller": {"sellerAccountType": "INDIVIDUAL"}}
    if sped is not None:
        v["shippingOptions"] = [{"shippingCost": {"value": sped, "currency": "EUR"}}]
    return v


VOCI = [voce(1, "Sony CCD-TR918E Hi8", "40.00"), voce(2, "Sony CCD-TR918E Hi8", "58.00", "15.00"),
        voce(3, "Sony CCD-TR918 Hi8", "20.00", cond="7000"), voce(4, "Sony CCD-TR918 Hi8", "30.00", valuta="USD"),
        voce(5, "Sony CCD-TR918 nera", "55.00", None)]
CHIAMATE, MODO = [], {"errore": None}


def finto(url, intestazioni, corpo=None):
    CHIAMATE.append((url, intestazioni, corpo))
    if MODO["errore"]:
        raise MODO["errore"]
    return {"access_token": "T"} if url == ebay.TOKEN_URL else {"itemSummaries": VOCI}


def main():
    # lettura: totale con la spedizione, niente ricambi, niente altre valute
    a = {x["id"]: x for x in ebay.annunci({"itemSummaries": VOCI})}
    assert set(a) == {1, 2, 5} and a[1]["prezzo"] == 45 and a[2]["prezzo"] == 73, a
    assert a[5]["prezzo"] == 55 and "check" in a[5]["nota"] and a[1]["url"] == "https://www.ebay.it/itm/1"
    assert ebay.annunci({"total": 0}) == []
    # richiesta: un solo token per giro, filtri giusti
    e = ebay.Ebay(pausa=0, apri=finto)
    e.cerca("ccd-tr918", 60.0)
    e.cerca("nokia n91")
    assert [c[0] == ebay.TOKEN_URL for c in CHIAMATE] == [True, False, False]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(CHIAMATE[1][0]).query)
    assert q["filter"] == ["deliveryCountry:IT,itemLocationRegion:EUROPEAN_UNION,price:[..60],priceCurrency:EUR"], q
    assert CHIAMATE[1][1]["X-EBAY-C-MARKETPLACE-ID"] == "EBAY_IT" and "price:" not in CHIAMATE[2][0]
    # senza chiavi: spenta, e lo stato lo dice
    assert len(server._cacce()) == 1 and "mancano le chiavi" in server.caccia_stato()["ebay"]["motivo"]
    # con le chiavi: usa le regole di Vinted, trova solo quella sotto il tetto col totale (73 > 60 no)
    os.environ.update({"EBAY_CLIENT_ID": "id", "EBAY_CLIENT_SECRET": "segretissimo"})
    server.caccia_regole(json.dumps({"ricerche": [{"cerca": "ccd-tr918", "max": 60, "vale": 120, "nome": "TR918"}],
                                     "orari": ["08:00"], "per_giro": 1}))
    c = server.CACCIA_EBAY
    ora = {"t": datetime(2026, 12, 22, 8, 1)}
    c.adesso, c.vinted_factory = (lambda: ora["t"]), (lambda: ebay.Ebay(pausa=0, apri=finto))
    assert len(server._cacce()) == 2 and c.dovuto()
    r = c.giro()
    assert r["esito"] == "ok" and [x["id"] for x in r["lista"]] == [1], r
    m = caccia.messaggio(r["lista"], c.nome)
    assert "eBay: 1 good find" in m and "Open on eBay" in m and "shipping included" in m and "Vinted" not in m, m
    assert not c.dovuto() and "ultimo_giro" not in server.CACCIA.stato(), "stati separati"
    # chiavi rifiutate: si ferma alla prima e lo dice nel riepilogo, senza mostrare la chiave
    MODO["errore"] = caccia.Bloccato("eBay non accetta le chiavi")
    n = len(CHIAMATE)
    r = c.giro(manuale=True)
    assert len(CHIAMATE) == n + 1 and r["esito"].startswith("bloccato da eBay"), r
    t = server._brief_testo()
    assert "Caccia eBay ferma" in t and "non accetta le chiavi" in t and "segretissimo" not in t, t
    assert "segretissimo" not in json.dumps(server.caccia_stato())
    print("EBAY OK")


if __name__ == "__main__":
    main()
