"""Üretim kayıtları, prosedürler, onaylar, görevler ve rapor."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import asdict, astuple
from datetime import date, datetime, timedelta
from typing import Any

from .araclar import calistir
from .kontrol import Kayit, Prosedur, Sorun, kontrol, s
from .veritabani import SEMA
from .vt import KayitYok, Vt

ALANLAR = ("no", "urun_kod", "hat", "tarih", "giren_kg", "cikan_kg", "fire_kg", "nem", "dedektor", "operator",
           "ham_parti", "sicaklik")
ALAN_ADI = {"sicak_alt": "en düşük sıcaklık", "sicak_ust": "en yüksek sıcaklık", "sure_dk": "en az süre",
            "nem_ust": "en yüksek nem", "fire_ust": "en yüksek fire", "kg_maliyet": "kilo maliyeti"}
ISLEM_ADI = {"parti_bloke_et": "Partiyi durdur", "satinalma_talebi_ac": "Satın alma talebi aç"}


class DepoHatasi(ValueError):
    pass


def kayit_yaz(db: sqlite3.Connection, k: Kayit) -> str:
    """Kaydı ekler ya da değişmişse günceller: 'yeni', 'degisti' ya da 'ayni'. Eski kabul kararı değişince düşer."""
    degerler = [json.dumps(d) if a == "sicaklik" else d for a, d in zip(ALANLAR, astuple(k), strict=True)]
    eski = db.execute(f"SELECT {', '.join(ALANLAR)} FROM kayit WHERE no = ?", (k.no,)).fetchone()
    if eski is None:
        db.execute(f"INSERT INTO kayit ({', '.join(ALANLAR)}) VALUES ({', '.join('?' * len(ALANLAR))})", degerler)
        return "yeni"
    if list(eski) == degerler:
        return "ayni"
    db.execute(f"UPDATE kayit SET {' = ?, '.join(ALANLAR)} = ?, kabul = '' WHERE no = ?", [*degerler, k.no])
    return "degisti"


def _kayit(r: sqlite3.Row) -> Kayit:
    return Kayit(**{a: r[a] for a in ALANLAR if a != "sicaklik"},
                 sicaklik=[(d, c) for d, c in json.loads(r["sicaklik"])])


class Depo:
    def __init__(self, vt: Vt):
        self.vt = vt
        vt.db.executescript(SEMA)

    # --- Prosedürler ---

    def prosedurler(self) -> dict[str, Prosedur]:
        return {r["kod"]: Prosedur(**{a: r[a] for a in Prosedur.__dataclass_fields__})
                for r in self.vt.db.execute("SELECT * FROM urun ORDER BY ad")}

    def prosedur_yaz(self, p: Prosedur, guvenlik_stogu: float, kim: str) -> None:
        if p.sicak_alt >= p.sicak_ust:
            raise DepoHatasi("En düşük sıcaklık, en yüksek sıcaklıktan küçük olmalı")
        eski = self.prosedurler().get(p.kod)
        with self.vt.db as db:
            db.execute("INSERT INTO urun (kod) VALUES (?) ON CONFLICT DO NOTHING", (p.kod,))
            alanlar = [a for a in asdict(p) if a != "kod"]
            db.execute(f"UPDATE urun SET {', '.join(f'{a} = ?' for a in alanlar)}, guvenlik_stogu_kg = ? WHERE kod = ?",
                       [*(getattr(p, a) for a in alanlar), guvenlik_stogu, p.kod])
            fark = "yeni ürün" if eski is None else "; ".join(
                f"{ALAN_ADI.get(a, a)} {s(getattr(eski, a) or 0)} yerine {s(getattr(p, a))}"
                for a in alanlar if a != "ad" and getattr(eski, a) != getattr(p, a))
            self._gecmis(p.kod, kim, f"Prosedür değişti ({fark or 'yalnızca güvenlik stoğu'})")

    # --- Üretim kayıtları ---

    def ekle(self, kayitlar: list[Kayit], kim: str) -> dict[str, int]:
        sayac: dict[str, int] = defaultdict(int)
        with self.vt.db as db:
            for k in kayitlar:
                sonuc = kayit_yaz(db, k)
                sayac[sonuc] += 1
                if sonuc != "ayni":
                    self._gecmis(k.no, kim, "Kayıt yüklendi" if sonuc == "yeni" else "Kayıt düzeltildi")
        return sayac

    def listele(self, ay: str = "") -> list[dict[str, Any]]:
        p = self.prosedurler()
        return [self._satir(r, p) for r in self.vt.db.execute(
            "SELECT * FROM kayit WHERE tarih LIKE ? ORDER BY tarih DESC, no DESC", (ay + "%",))]

    def getir(self, no: str) -> dict[str, Any]:
        r = self.vt.db.execute("SELECT * FROM kayit WHERE no = ?", (no,)).fetchone()
        if r is None:
            raise KayitYok(no)
        return self._satir(r, self.prosedurler())

    @staticmethod
    def _satir(r: sqlite3.Row, p: dict[str, Prosedur]) -> dict[str, Any]:
        k = _kayit(r)
        sorunlar: list[Sorun] = kontrol(k, p[k.urun_kod])
        acik = [] if r["kabul"] or r["durum"] == "bloke" else sorunlar
        return {"k": k, "p": p[k.urun_kod], "durum": r["durum"], "kabul": r["kabul"], "sorunlar": sorunlar,
                "acik": acik}

    def kabul(self, no: str, neden: str, kim: str) -> None:
        x = self.getir(no)
        if any(i.kod == "metal" for i in x["acik"]):
            raise DepoHatasi("Metal dedektörden geçmeyen parti kabul edilemez. Yeniden geçir ya da durdur.")
        if len(neden.strip()) < 5:
            raise DepoHatasi("Neden kabul ettiğini yaz")
        with self.vt.db as db:
            db.execute("UPDATE kayit SET kabul = ? WHERE no = ?", (f"{kim}: {neden.strip()}", no))
            self._gecmis(no, kim, f"Sorunuyla kabul edildi: {neden.strip()}")

    def siparisler(self, parti: str) -> list[sqlite3.Row]:
        """Ham partinin girdiği siparişler: geri çağırma gerekirse aranacak müşteriler."""
        return self.vt.db.execute(
            "SELECT s.no, s.musteri, s.durum, sp.kg FROM siparis_parti sp JOIN siparis s ON s.no = sp.siparis_no "
            "WHERE sp.parti_no = ? ORDER BY s.no", (parti,)).fetchall()

    # --- Onaylar: veriyi değiştiren her işlem önce buraya düşer ---

    def onay_iste(self, arac: str, girdi: dict[str, Any], kim: str) -> None:
        veri = json.dumps(girdi, ensure_ascii=False)
        with self.vt.db as db:
            if db.execute("SELECT 1 FROM onay WHERE arac = ? AND girdi = ? AND karar = ''", (arac, veri)).fetchone():
                return
            db.execute("INSERT INTO onay (arac, girdi, isteyen, zaman) VALUES (?,?,?,?)", (arac, veri, kim, _simdi()))

    def onaylar(self) -> list[dict[str, Any]]:
        return [{**dict(r), "ad": ISLEM_ADI.get(r["arac"], r["arac"]), "girdi": json.loads(r["girdi"])}
                for r in self.vt.db.execute("SELECT * FROM onay WHERE karar = '' ORDER BY id")]

    def karar(self, kimlik: int, evet: bool, kim: str) -> str:
        r = self.vt.db.execute("SELECT * FROM onay WHERE id = ? AND karar = ''", (kimlik,)).fetchone()
        if r is None:
            raise KayitYok(kimlik)
        girdi = json.loads(r["girdi"])
        if evet:
            sonuc, hata = calistir(self.vt.db, r["arac"], girdi, lambda *_: True)
            if hata:
                raise DepoHatasi(sonuc)
        konu = girdi.get("parti_no") or girdi.get("urun_kod", "")
        with self.vt.db as db:
            db.execute("UPDATE onay SET karar = ?, veren = ? WHERE id = ?", ("evet" if evet else "hayır", kim, kimlik))
            self._gecmis(konu, kim, f"{ISLEM_ADI.get(r['arac'], r['arac'])}: {'onaylandı' if evet else 'reddedildi'}")
        return konu

    # --- Görevler ---

    def gorev_ver(self, konu: str, kod: str, baslik: str, sorumlu: str, gun: int, bugun: date, kim: str) -> None:
        if not sorumlu.strip():
            raise DepoHatasi("Görevi kime verdiğini yaz")
        with self.vt.db as db:
            if db.execute("SELECT 1 FROM gorev WHERE konu = ? AND is_kodu = ? AND bitti = ''", (konu, kod)).fetchone():
                raise DepoHatasi("Bu iş için açık bir görev zaten var")
            db.execute("INSERT INTO gorev (konu, is_kodu, baslik, sorumlu, son_gun, acan) VALUES (?,?,?,?,?,?)",
                       (konu, kod, baslik, sorumlu.strip(), (bugun + timedelta(days=max(0, gun))).isoformat(), kim))
            self._gecmis(konu, kim, f"Görev verildi: {sorumlu.strip()}")

    def gorevler(self, acik: bool = True) -> list[sqlite3.Row]:
        return self.vt.db.execute("SELECT * FROM gorev WHERE (bitti = '') = ? ORDER BY son_gun, id", (acik,)).fetchall()

    def gorev_bitir(self, kimlik: int, bugun: date, kim: str) -> None:
        with self.vt.db as db:
            r = db.execute("SELECT konu FROM gorev WHERE id = ?", (kimlik,)).fetchone()
            if r is None:
                raise KayitYok(kimlik)
            db.execute("UPDATE gorev SET bitti = ? WHERE id = ?", (bugun.isoformat(), kimlik))
            self._gecmis(r["konu"], kim, "Görev bitti")

    # --- Rapor ---

    def rapor(self, ay: str) -> dict[str, Any]:
        satirlar = self.listele(ay)
        hat: dict[str, list[float]] = defaultdict(lambda: [0, 0])
        gun: dict[str, list[float]] = defaultdict(lambda: [0, 0])
        neden: dict[str, int] = defaultdict(int)
        fire_tl = sinir_ustu_tl = 0.0
        for x in satirlar:
            k, p = x["k"], x["p"]
            for grup in (hat[k.hat], gun[k.tarih]):
                grup[0] += k.giren_kg
                grup[1] += k.fire_kg
            fire_tl += k.fire_kg * (p.kg_maliyet or 0)
            sinir_ustu_tl += max(0, k.fire_kg - k.giren_kg * p.fire_ust / 100) * (p.kg_maliyet or 0)
            for i in x["sorunlar"]:
                neden[i.kod] += 1
        giren = sum(v[0] for v in hat.values())
        return {
            "adet": len(satirlar), "giren": giren, "fire_kg": sum(v[1] for v in hat.values()),
            "fire_yuzde": 100 * sum(v[1] for v in hat.values()) / giren if giren else 0,
            "fire_tl": fire_tl, "sinir_ustu_tl": sinir_ustu_tl,
            "uygun": sum(not x["sorunlar"] for x in satirlar),
            "hatlar": sorted(((h, 100 * f / g) for h, (g, f) in hat.items()), key=lambda t: -t[1]),
            "gunler": [(g, 100 * f / t) for g, (t, f) in sorted(gun.items())],
            "nedenler": sorted(neden.items(), key=lambda t: -t[1]),
        }

    def aylar(self) -> list[str]:
        return [r[0] for r in self.vt.db.execute("SELECT DISTINCT substr(tarih, 1, 7) FROM kayit ORDER BY 1 DESC")]

    def gecmis(self, konu: str) -> list[sqlite3.Row]:
        return self.vt.db.execute("SELECT * FROM gecmis WHERE konu = ? ORDER BY id DESC", (konu,)).fetchall()

    def _gecmis(self, konu: str, kim: str, olay: str) -> None:
        self.vt.db.execute("INSERT INTO gecmis (konu, zaman, kim, olay) VALUES (?,?,?,?)", (konu, _simdi(), kim, olay))


def _simdi() -> str:
    return datetime.now().strftime("%d.%m.%Y %H:%M")

