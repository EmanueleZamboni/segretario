"""eBay per la caccia agli affari: la Browse API ufficiale, con le chiavi gratuite di uno sviluppatore eBay
(EBAY_CLIENT_ID e EBAY_CLIENT_SECRET, dalle Impostazioni). Niente pagine lette di nascosto.

`Ebay.cerca()` ha la stessa forma di `caccia.Vinted.cerca()`: una lista di annunci. Il prezzo è il TOTALE con la
spedizione in Italia; se eBay non dice quanto costa la spedizione, l'annuncio lo segnala. Solo "Compralo subito"
(le aste non hanno un prezzo finale) e solo da paesi UE, così non c'è dogana."""

from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from caccia import Bloccato

TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
CERCA_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
SCOPE = "https://api.ebay.com/oauth/api_scope"
PAUSA = 1.0
PER_PAGINA = 100
PER_RICAMBI = "7000"  # conditionId "per parti o non funzionante"


def configurato() -> bool:
    return bool(os.environ.get("EBAY_CLIENT_ID", "").strip() and os.environ.get("EBAY_CLIENT_SECRET", "").strip())


def _apri_vero(url: str, intestazioni: dict, corpo: bytes | None = None) -> dict:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=corpo, headers=intestazioni), timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (400, 401) and url == TOKEN_URL:
            raise Bloccato("eBay non accetta le chiavi: vanno ricontrollate nelle Impostazioni") from None
        if e.code in (401, 403):
            raise Bloccato(f"HTTP {e.code}: eBay non ha abilitato queste chiavi alla ricerca") from None
        if e.code == 429:
            raise Bloccato("HTTP 429: finite le ricerche di oggi") from None
        raise RuntimeError(f"eBay HTTP {e.code}") from None  # mai il corpo o le intestazioni: c'è il token


class Ebay:
    def __init__(self, pausa: float = PAUSA, apri: Callable = _apri_vero):
        self.pausa, self._apri = pausa, apri
        self._token = ""

    def _entra(self) -> str:
        if not self._token:
            chiavi = f"{os.environ.get('EBAY_CLIENT_ID', '').strip()}:{os.environ.get('EBAY_CLIENT_SECRET', '').strip()}"
            r = self._apri(TOKEN_URL, {"Content-Type": "application/x-www-form-urlencoded",
                                       "Authorization": "Basic " + base64.b64encode(chiavi.encode()).decode()},
                           urllib.parse.urlencode({"grant_type": "client_credentials", "scope": SCOPE}).encode())
            self._token = r["access_token"]  # vale 2 ore, un giro dura un minuto
        return self._token

    def cerca(self, termine: str, prezzo_max: float | None = None) -> list[dict]:
        token = self._entra()
        time.sleep(self.pausa)
        filtri = ["deliveryCountry:IT", "itemLocationRegion:EUROPEAN_UNION"]
        if prezzo_max is not None:
            filtri += [f"price:[..{prezzo_max:g}]", "priceCurrency:EUR"]
        q = {"q": termine[:100], "sort": "newlyListed", "limit": PER_PAGINA, "filter": ",".join(filtri)}
        return annunci(self._apri(CERCA_URL + "?" + urllib.parse.urlencode(q), {
            "Authorization": f"Bearer {token}", "X-EBAY-C-MARKETPLACE-ID": "EBAY_IT", "Accept": "application/json",
            "X-EBAY-C-ENDUSERCTX": "contextualLocation=" + urllib.parse.quote("country=IT", safe="")}))


def _euro(x) -> float | None:
    if not isinstance(x, dict) or x.get("currency") != "EUR":
        return None
    try:
        return float(x["value"])
    except (KeyError, TypeError, ValueError):
        return None


def annunci(risposta: dict) -> list[dict]:
    out = []
    for w in risposta.get("itemSummaries") or []:
        prezzo, numero = _euro(w.get("price")), str(w.get("legacyItemId") or "")
        if prezzo is None or not numero.isdigit() or str(w.get("conditionId")) == PER_RICAMBI:
            continue
        spedizioni = [c for c in (_euro(o.get("shippingCost")) for o in w.get("shippingOptions") or []) if c is not None]
        out.append({"id": int(numero), "titolo": (w.get("title") or "").strip(),
                    "prezzo": round(prezzo + (min(spedizioni) if spedizioni else 0), 2),
                    "marca": "", "condizione": w.get("condition") or "", "url": f"https://www.ebay.it/itm/{numero}",
                    "negozio": (w.get("seller") or {}).get("sellerAccountType") == "BUSINESS",
                    "nota": "shipping included" if spedizioni else "+ shipping, check the page"})
    return out
