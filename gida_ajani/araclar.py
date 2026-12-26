"""Ajanın kullanabildiği araçlar.

Her araç ya OKUR ya YAZAR. Yazan araçlar insan onayı olmadan çalışmaz; bu kural
prompt'ta değil burada, kodda uygulanır. Model ikna edilse bile onayı atlayamaz.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class AracHatasi(Exception):
    """Modele geri bildirilecek, beklenen türden hata."""


class Girdi(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UrunGirdi(Girdi):
    urun_kod: str = Field(description="Ürün kodu: BDM (badem), FST (Antep fıstığı) veya FND (fındık)")


class SiparisGirdi(Girdi):
    siparis_no: str = Field(description="Örnek: SIP-2001")


class PartiGirdi(Girdi):
    parti_no: str = Field(description="Örnek: PRT-104")


class BosGirdi(Girdi):
    pass


class TalepGirdi(Girdi):
    urun_kod: str
    miktar_kg: float = Field(gt=0, le=20000)
    gerekce: str = Field(min_length=5)


class BlokeGirdi(Girdi):
    parti_no: str
    neden: str = Field(min_length=5)


def _tek(db: sqlite3.Connection, sorgu: str, deger: str, ad: str) -> sqlite3.Row:
    satir = db.execute(sorgu, (deger,)).fetchone()
    if satir is None:
        raise AracHatasi(f"{ad} bulunamadı: {deger}")
    return satir


def stok_sorgula(db: sqlite3.Connection, g: UrunGirdi) -> dict[str, Any]:
    urun = _tek(db, "SELECT * FROM urun WHERE kod = ?", g.urun_kod, "Ürün")
    stok = db.execute(
        "SELECT COALESCE(SUM(kalan_kg), 0) FROM parti WHERE urun_kod = ? AND durum = 'serbest'", (g.urun_kod,)
    ).fetchone()[0]
    acik = db.execute(
        "SELECT COALESCE(SUM(miktar_kg), 0) FROM siparis WHERE urun_kod = ? AND durum = 'bekliyor'", (g.urun_kod,)
    ).fetchone()[0]
    eksik = max(0, acik + urun["guvenlik_stogu_kg"] - stok)
    return {"urun": urun["ad"], "serbest_stok_kg": stok, "bekleyen_siparis_kg": acik,
            "guvenlik_stogu_kg": urun["guvenlik_stogu_kg"], "eksik_kg": eksik}


def siparis_durumu(db: sqlite3.Connection, g: SiparisGirdi) -> dict[str, Any]:
    return dict(_tek(db, "SELECT * FROM siparis WHERE no = ?", g.siparis_no, "Sipariş"))


def parti_izle(db: sqlite3.Connection, g: PartiGirdi) -> dict[str, Any]:
    parti = dict(_tek(db, "SELECT * FROM parti WHERE no = ?", g.parti_no, "Parti"))
    parti["kullanildigi_siparisler"] = [
        dict(s) for s in db.execute(
            "SELECT s.no, s.musteri, s.durum, sp.kg FROM siparis_parti sp JOIN siparis s ON s.no = sp.siparis_no "
            "WHERE sp.parti_no = ? ORDER BY s.no", (g.parti_no,))
    ]
    return parti


def fire_raporu(db: sqlite3.Connection, _: BosGirdi) -> dict[str, Any]:
    satirlar = db.execute("SELECT hat, SUM(giren_kg) giren, SUM(fire_kg) fire FROM kayit GROUP BY hat ORDER BY hat")
    return {"hatlar": [{"hat": s["hat"], "fire_yuzde": round(100 * s["fire"] / s["giren"], 1)} for s in satirlar]}


def satinalma_talebi_ac(db: sqlite3.Connection, g: TalepGirdi) -> dict[str, Any]:
    _tek(db, "SELECT * FROM urun WHERE kod = ?", g.urun_kod, "Ürün")
    imlec = db.execute("INSERT INTO satinalma_talebi (urun_kod, miktar_kg, gerekce) VALUES (?,?,?)",
                       (g.urun_kod, g.miktar_kg, g.gerekce))
    return {"talep_id": imlec.lastrowid, "urun_kod": g.urun_kod, "miktar_kg": g.miktar_kg}


def parti_bloke_et(db: sqlite3.Connection, g: BlokeGirdi) -> dict[str, Any]:
    """Ham partiyi (PRT) ya da üretim partisini (URT) kullanıma kapatır."""
    tablo = "kayit" if g.parti_no.startswith("URT") else "parti"
    _tek(db, f"SELECT * FROM {tablo} WHERE no = ?", g.parti_no, "Parti")
    db.execute(f"UPDATE {tablo} SET durum = 'bloke' WHERE no = ?", (g.parti_no,))
    return {"parti_no": g.parti_no, "durum": "bloke", "neden": g.neden}


@dataclass(frozen=True)
class Arac:
    ad: str
    aciklama: str
    girdi: type[Girdi]
    islev: Callable[[sqlite3.Connection, Any], dict[str, Any]]
    yazar: bool = False

    def tanim(self) -> dict[str, Any]:
        """Claude API'sinin beklediği araç tanımı."""
        return {"name": self.ad, "description": self.aciklama, "input_schema": self.girdi.model_json_schema()}


ARACLAR = {a.ad: a for a in [
    Arac("stok_sorgula", "Bir ürünün serbest stoğunu, bekleyen siparişini ve eksiğini verir.", UrunGirdi, stok_sorgula),
    Arac("siparis_durumu", "Bir siparişin durumunu ve terminini verir.", SiparisGirdi, siparis_durumu),
    Arac("parti_izle", "Bir partinin tedarikçisini ve hangi siparişlere girdiğini verir.", PartiGirdi, parti_izle),
    Arac("fire_raporu", "Üretim hatlarının fire yüzdesini verir.", BosGirdi, fire_raporu),
    Arac("satinalma_talebi_ac", "Satın alma talebi açar. Onay gerektirir.", TalepGirdi, satinalma_talebi_ac, True),
    Arac("parti_bloke_et", "Bir partiyi kullanıma kapatır. Onay gerektirir.", BlokeGirdi, parti_bloke_et, True),
]}

Onay = Callable[[str, dict[str, Any]], bool | None]  # None: karar sonra verilecek, şimdilik bekliyor


def calistir(db: sqlite3.Connection, ad: str, ham: dict[str, Any], onay: Onay) -> tuple[str, bool]:
    """Aracı çalıştırır. (sonuç metni, hata mı) döndürür ve her çağrıyı denetim tablosuna yazar."""
    try:
        if ad not in ARACLAR:
            raise AracHatasi(f"Böyle bir araç yok: {ad}")
        arac = ARACLAR[ad]
        girdi = arac.girdi.model_validate(ham)
        izin = onay(ad, girdi.model_dump()) if arac.yazar else True
        if izin is None:
            sonuc, hata = json.dumps({"durum": "onay bekliyor", "aciklama": "Henüz yapılmadı, yönetici onaylayınca "
                                      "yapılacak."}, ensure_ascii=False), False
        elif not izin:
            raise AracHatasi("Kullanıcı bu işlemi onaylamadı.")
        else:
            sonuc, hata = json.dumps(arac.islev(db, girdi), ensure_ascii=False), False
    except ValidationError as e:
        sorunlar = "; ".join(f"{'.'.join(map(str, h['loc']))}: {h['msg']}" for h in e.errors())
        sonuc, hata = f"Geçersiz girdi: {sorunlar}", True
    except AracHatasi as e:
        sonuc, hata = str(e), True
    db.execute("INSERT INTO denetim (arac, girdi, sonuc) VALUES (?,?,?)",
               (ad, json.dumps(ham, ensure_ascii=False), sonuc))
    db.commit()
    return sonuc, hata
