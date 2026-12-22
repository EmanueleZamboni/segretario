"""Subito nella caccia, senza rete: una pagina finta con i dati come quelli veri.
Esegui: python tests/test_subito.py"""

import json
import os
import sys
import tempfile
import urllib.parse
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
os.environ.update({"SEGRETARIO_DATA": tempfile.mkdtemp(prefix="segretario-subito-"), "SEGRETARIO_PUBLIC_HOST": "127.0.0.1",
                   "TELEGRAM_BOT_TOKEN": "", "ROUTINE_FIRE_URL": "", "GROQ_API_KEY": "", "LINKS_STATS_KEY": "",
                   "KEEP_MCP_URL": "", "CALENDAR_ICS_URL": "", "POSTINO_DB": "", "EBAY_CLIENT_ID": ""})

import caccia  # noqa: E402
import server  # noqa: E402
import subito  # noqa: E402


def voce(n, titolo, prezzo, lista=False, altri=()):
    v = {"values": [{"key": str(prezzo), "value": f"{prezzo} €"}]}
    return {"subject": titolo, "urls": {"default": f"https://www.subito.it/videocamere/x-bologna-{n}.htm"},
            "features": [{"uri": "/price", **v}] if lista else {"/price": v, **{k: {"values": [{"key": x}]} for k, x in altri}},
            "geo": {"town": {"value": "Imola"}, "city": {"shortName": "BO"}}, "advertiser": {"company": False}}


def pagina(voci):
    d = {"props": {"pageProps": {"initialState": {"items": {"total": len(voci), "list": [{"item": v} for v in voci]}}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(d)}</script></html>'


VOCI = [voce(1, "Sony CCD-TR918E Hi8", 40), voce(2, "Sony CCD-TR918 Hi8", 90, lista=True), voce(3, "Regalo", 0)]


def main():
    a = {x["id"]: x for x in subito.annunci(pagina(VOCI))}
    assert set(a) == {1, 2} and a[1]["prezzo"] == 40 and a[2]["prezzo"] == 90, a
    assert a[1]["nota"] == "Imola (BO), pickup only" and subito.annunci(pagina([])) == []
    s = [("/item_shippable", "1"), ("/item_shipping_buyer_protection_cost", "2,20")]
    b = subito.annunci(pagina([voce(4, "x", 40, altri=s + [("/item_shipping_cost_tuttosubito", "0,99")]), voce(5, "x", 40, altri=s)]))
    assert b[0]["prezzo"] == 43.19 and "shipping included" in b[0]["nota"], b
    assert b[1]["prezzo"] == 40 and "check the page" in b[1]["nota"], b
    try:
        subito.annunci("<html>altro</html>")
        raise SystemExit("una pagina senza dati è un blocco")
    except caccia.Bloccato:
        pass
    url = []
    subito.Subito(pausa=0, apri=lambda u: url.append(u) or pagina([])).cerca("ccd-tr918", 60.0)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url[0]).query)
    assert q == {"q": ["ccd-tr918"], "order": ["datedesc"], "pe": ["60"]}, q
    # nel server: stesse regole di Vinted, stato e messaggio suoi, accesa senza chiavi
    server.caccia_regole(json.dumps({"ricerche": [{"cerca": "ccd-tr918", "max": 60, "vale": 120, "nome": "TR918"}],
                                     "orari": ["08:00"], "per_giro": 1}))
    c = server.CACCIA_SUBITO
    c.adesso = lambda: datetime(2026, 12, 22, 8, 1)
    c.vinted_factory = lambda: subito.Subito(pausa=0, apri=lambda u: pagina(VOCI))
    assert c in server._cacce() and c.dovuto()
    r = c.giro()
    m = caccia.messaggio(r["lista"], c.nome)
    assert [x["id"] for x in r["lista"]] == [1] and "Subito: 1 good find" in m and "Imola (BO)" in m, m
    assert server.caccia_stato()["subito"]["ultimo_giro"]["esito"] == "ok"
    c.vinted_factory = lambda: subito.Subito(pausa=0, apri=lambda u: "<html></html>")
    c.giro(manuale=True)
    assert "Caccia Subito ferma" in server._brief_testo()
    print("SUBITO OK")


if __name__ == "__main__":
    main()
