"""API anahtarı olmadan demo için kural tabanlı model taklidi.

Gerçek bir dil modeli DEĞİLDİR. Claude istemcisiyle aynı biçimde cevap verir;
böylece ajan döngüsü, onay ve hata yolları internetsiz denenebilir.
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import Any

URUNLER = {"badem": "BDM", "fıstı": "FST", "fındı": "FND"}


def _metin(s: str) -> SimpleNamespace:
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=s)])


def _arac(sira: int, ad: str, **girdi: Any) -> SimpleNamespace:
    return SimpleNamespace(stop_reason="tool_use", content=[
        SimpleNamespace(type="tool_use", id=f"yerel_{sira}", name=ad, input=girdi)])


class KuralModeli:
    def __init__(self) -> None:
        self.messages = self

    def create(self, *, messages: list[dict[str, Any]], **_: Any) -> SimpleNamespace:
        soru = messages[0]["content"].lower()
        sonuclar = [s for m in messages[1:] if m["role"] == "user" for s in m["content"]]
        adim = len(sonuclar)
        if sonuclar and sonuclar[-1]["is_error"]:
            return _metin(f"İşlem tamamlanamadı. {sonuclar[-1]['content']}")
        son = json.loads(sonuclar[-1]["content"]) if sonuclar else {}

        if m := re.search(r"prt-\d+", soru):
            parti = m.group().upper()
            if adim == 0:
                return _arac(adim, "parti_izle", parti_no=parti)
            if adim == 1 and re.search(r"bloke|durdur|kapat", soru):
                return _arac(adim, "parti_bloke_et", parti_no=parti, neden="Kalite şüphesi bildirildi")
            ilk = json.loads(sonuclar[0]["content"])
            liste = ", ".join(f"{s['no']} ({s['musteri']}, {s['kg']:g} kg, {s['durum']})"
                              for s in ilk["kullanildigi_siparisler"]) or "hiçbir sipariş"
            ek = (" Durdurma isteği yöneticinin onayına gitti." if son.get("durum") == "onay bekliyor"
                  else " Parti bloke edildi.") if adim == 2 else ""
            return _metin(f"{parti} partisi {ilk['tedarikci']} firmasından geldi. Girdiği siparişler: {liste}.{ek}")

        if m := re.search(r"sip-\d+", soru):
            if adim == 0:
                return _arac(adim, "siparis_durumu", siparis_no=m.group().upper())
            return _metin(f"{son['no']}: {son['durum']}, termin {son['termin']}, {son['miktar_kg']:g} kg.")

        if "fire" in soru:
            if adim == 0:
                return _arac(adim, "fire_raporu")
            en = max(son["hatlar"], key=lambda h: h["fire_yuzde"])
            return _metin("; ".join(f"{h['hat']} %{h['fire_yuzde']}" for h in son["hatlar"])
                          + f". En yüksek fire {en['hat']} hattında.")

        for kelime, kod in URUNLER.items():
            if kelime in soru:
                if adim == 0:
                    return _arac(adim, "stok_sorgula", urun_kod=kod)
                stok = json.loads(sonuclar[0]["content"])
                if adim == 1 and stok["eksik_kg"] > 0 and re.search(r"talep|satın", soru):
                    return _arac(adim, "satinalma_talebi_ac", urun_kod=kod, miktar_kg=stok["eksik_kg"],
                                 gerekce="Bekleyen sipariş ve güvenlik stoğu karşılanmıyor")
                ek = (f" {son['talep_id']} numaralı satın alma talebi açıldı." if "talep_id" in son else
                      " Satın alma talebi yöneticinin onayına gitti." if "durum" in son else "")
                return _metin(f"{stok['urun']}: serbest stok {stok['serbest_stok_kg']:g} kg, "
                              f"eksik {stok['eksik_kg']:g} kg.{ek}")
        return _metin("Bu demo stok, sipariş, parti ve fire sorularını biliyor.")
