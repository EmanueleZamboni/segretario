"""Subito.it per la caccia agli affari: una pagina di ricerca per termine, tutta Italia, dal più recente.

`Subito.cerca()` ha la stessa forma di `caccia.Vinted.cerca()`. Si presenta per quello che è (nessun finto browser) e, se
Subito rifiuta (403, 429 o pagina senza dati), il giro si ferma. Il prezzo è il TOTALE con spedizione e protezione
acquisti; se l'annuncio non si spedisce è il prezzo del ritiro a mano, e il messaggio lo dice con il comune."""

from __future__ import annotations

import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from caccia import Bloccato

CERCA_URL = "https://www.subito.it/annunci-italia/vendita/usato/"
UA = "segretario-caccia/1.0"
PAUSA = 3.0
DATI_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
NUMERO_RE = re.compile(r"-(\d+)\.htm")  # il link cambia col titolo, il numero in fondo no


def _apri_vero(url: str) -> str:
    richiesta = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip",
                                                     "Accept-Language": "it-IT,it;q=0.9"})
    try:
        with urllib.request.urlopen(richiesta, timeout=30) as r:
            dati = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                dati = gzip.decompress(dati)
            return dati.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Bloccato(f"HTTP {e.code}") from None
        raise RuntimeError(f"Subito HTTP {e.code}") from None


class Subito:
    def __init__(self, pausa: float = PAUSA, apri: Callable[[str], str] = _apri_vero):
        self.pausa, self._apri, self._ultimo = pausa, apri, 0.0

    def cerca(self, termine: str, prezzo_max: float | None = None) -> list[dict]:
        attesa = self.pausa - (time.time() - self._ultimo)
        if attesa > 0:
            time.sleep(attesa)
        self._ultimo = time.time()
        q = {"q": termine, "order": "datedesc"}
        if prezzo_max is not None:
            q["pe"] = int(prezzo_max)
        return annunci(self._apri(CERCA_URL + "?" + urllib.parse.urlencode(q)))


def _campo(o: dict, nome: str) -> float | None:
    """Un numero dalle caratteristiche dell'annuncio ("55,20" compreso); None se non c'è."""
    f = o.get("features")
    x = f.get(nome) if isinstance(f, dict) else next(
        (y for y in f or [] if isinstance(y, dict) and y.get("uri") == nome), None)
    try:
        return float(str(x["values"][0]["key"]).replace(",", "."))
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def _totale(o: dict, prezzo: float) -> tuple[float, str]:
    if not _campo(o, "/item_shippable"):
        return prezzo, "pickup only"
    spedizione = _campo(o, "/item_shipping_cost_tuttosubito")
    if spedizione is None:
        spedizione = _campo(o, "/item_shipping_cost")
    if spedizione is None:
        return prezzo, "+ shipping, check the page"
    return round(prezzo + spedizione + (_campo(o, "/item_shipping_buyer_protection_cost") or 0), 2), "shipping included"


def _voci(o):
    """Gli annunci ovunque siano nei dati della pagina (un dizionario con titolo e link)."""
    if isinstance(o, dict):
        if o.get("subject") and isinstance(o.get("urls"), dict) and o["urls"].get("default"):
            yield o
        for v in o.values():
            yield from _voci(v)
    elif isinstance(o, list):
        for v in o:
            yield from _voci(v)


def annunci(pagina: str) -> list[dict]:
    m = DATI_RE.search(pagina)
    if not m:
        raise Bloccato(f"pagina senza annunci ({len(pagina)} caratteri)")
    out = {}
    for o in _voci(json.loads(m.group(1))):
        url, prezzo = o["urls"]["default"], _campo(o, "/price") or 0
        n = NUMERO_RE.search(url)
        if not n or prezzo <= 0 or not url.startswith("https://www.subito.it/"):
            continue
        geo = o.get("geo") or {}
        posto = (geo.get("town") or {}).get("value") or (geo.get("city") or {}).get("value") or ""
        sigla = (geo.get("city") or {}).get("shortName") or ""
        dove = f"{posto} ({sigla})" if posto and sigla else posto or sigla
        prezzo, spedizione = _totale(o, prezzo)
        out[int(n.group(1))] = {"id": int(n.group(1)), "titolo": str(o["subject"]).strip(), "prezzo": prezzo, "marca": "",
                                "condizione": "", "url": url, "negozio": bool((o.get("advertiser") or {}).get("company")),
                                "nota": ", ".join(x for x in (dove, spedizione) if x)}
    return list(out.values())
