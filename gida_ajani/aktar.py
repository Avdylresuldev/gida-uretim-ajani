"""Excel üretim kayıtlarını okur, şablon ve rapor yazar."""

from __future__ import annotations

import io
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from .kontrol import DEDEKTOR, Kayit

SUTUNLAR = {
    "Parti no": "no", "Ürün kodu": "urun_kod", "Ham parti": "ham_parti", "Hat": "hat", "Tarih": "tarih",
    "Giren kg": "giren_kg", "Çıkan kg": "cikan_kg", "Fire kg": "fire_kg", "Nem %": "nem",
    "Metal dedektör": "dedektor", "Operatör": "operator",
}
ZORUNLU = ("no", "urun_kod", "hat", "tarih", "giren_kg", "cikan_kg", "fire_kg")
ORNEK_SATIR = ["URT-1", "BDM", "PRT-101", "Kavurma-1", "28.12.2026", 1000, 960, 38, 2.8, "geçti", "A. Yılmaz"]


class SatirHatasi(ValueError):
    pass


@dataclass
class Okuma:
    kayitlar: list[Kayit] = field(default_factory=list)
    hatalar: list[str] = field(default_factory=list)


def kucult(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower().strip()


def _sayi(ham: Any, ad: str) -> float:
    if isinstance(ham, (int, float)) and not isinstance(ham, bool):
        n = float(ham)
    else:
        s = re.sub(r"[^\d.,-]", "", str(ham))
        s = s.replace(".", "").replace(",", ".") if "," in s else re.sub(r"\.(?=\d{3}\b)", "", s)
        try:
            n = float(s)
        except ValueError:
            raise SatirHatasi(f"{ad} sayı olmalı, “{ham}” yazıyor") from None
    if n < 0:
        raise SatirHatasi(f"{ad} eksi olamaz")
    return n


def _tarih(ham: Any) -> str:
    if isinstance(ham, datetime):
        return ham.date().isoformat()
    for bicim in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(ham).strip(), bicim).date().isoformat()
        except ValueError:
            continue
    raise SatirHatasi(f"Tarih 28.12.2026 gibi yazılmalı, “{ham}” yazıyor")


def _bos(x: Any) -> bool:
    return x is None or str(x).strip() == ""


def kayit_cevir(ham: dict[str, Any], urunler: Iterable[str],
                sicaklik: list[tuple[float, float]] | None = None) -> Kayit:
    ad = {alan: baslik for baslik, alan in SUTUNLAR.items()}
    for alan in ZORUNLU:
        if _bos(ham.get(alan)):
            raise SatirHatasi(f"{ad[alan]} boş olamaz")
    kod = str(ham["urun_kod"]).strip().upper()
    if kod not in set(urunler):
        raise SatirHatasi(f"Ürün kodu {kod} prosedürlerde yok")
    dedektor = kucult(str(ham.get("dedektor") or ""))
    if dedektor not in DEDEKTOR:
        raise SatirHatasi(f"Metal dedektör “geçti” ya da “kaldı” olmalı, “{ham['dedektor']}” yazıyor")
    giren = _sayi(ham["giren_kg"], ad["giren_kg"])
    if giren == 0:
        raise SatirHatasi("Giren kg sıfırdan büyük olmalı")
    return Kayit(
        no=str(ham["no"]).strip().upper(), urun_kod=kod, hat=str(ham["hat"]).strip(), tarih=_tarih(ham["tarih"]),
        giren_kg=giren, cikan_kg=_sayi(ham["cikan_kg"], ad["cikan_kg"]), fire_kg=_sayi(ham["fire_kg"], ad["fire_kg"]),
        nem=None if _bos(ham.get("nem")) else _sayi(ham["nem"], ad["nem"]), dedektor=dedektor,
        operator=str(ham.get("operator") or "").strip(), ham_parti=str(ham.get("ham_parti") or "").strip().upper(),
        sicaklik=sorted(sicaklik or []))


def oku(ad: str, icerik: bytes, urunler: Iterable[str]) -> Okuma:
    if not ad.lower().endswith(".xlsx"):
        raise SatirHatasi(f"{ad}: Excel (.xlsx) dosyası gerekiyor")
    try:
        kitap = load_workbook(io.BytesIO(icerik), read_only=True, data_only=True)
        sayfalar = {kucult(s.title): list(s.iter_rows(values_only=True)) for s in kitap.worksheets}
    except Exception as e:  # noqa: BLE001  bozuk dosyada openpyxl çok farklı hatalar verir
        raise SatirHatasi(f"{ad} açılamadı, dosya bozuk olabilir") from e
    satirlar = sayfalar.get("partiler") or next(iter(sayfalar.values()))
    basliklar = {kucult(b): alan for b, alan in SUTUNLAR.items()}
    alanlar = [basliklar.get(kucult(str(h or ""))) for h in (satirlar[0] if satirlar else ())]
    if eksik := [b for b, alan in SUTUNLAR.items() if alan in ZORUNLU and alan not in alanlar]:
        raise SatirHatasi(f"{ad} dosyasında şu sütunlar yok: {', '.join(eksik)}. Boş şablonu indirip onu doldur.")

    seritler: dict[str, list[tuple[float, float]]] = {}
    sonuc = Okuma()
    for i, s in enumerate(sayfalar.get("sıcaklık", [])[1:], 2):
        if len(s) < 3 or all(_bos(h) for h in s[:3]):
            continue
        try:
            seritler.setdefault(str(s[0]).strip().upper(), []).append((_sayi(s[1], "Dakika"), _sayi(s[2], "°C")))
        except SatirHatasi as e:
            sonuc.hatalar.append(f"Sıcaklık sayfası, satır {i}: {e}")
    gorulen: set[str] = set()
    for i, s in enumerate(satirlar[1:], 2):
        ham = {a: d for a, d in zip(alanlar, s, strict=False) if a}
        if all(_bos(d) for d in ham.values()):
            continue
        try:
            k = kayit_cevir(ham, urunler, seritler.get(str(ham.get("no") or "").strip().upper()))
            if k.no in gorulen:
                raise SatirHatasi(f"{k.no} dosyada iki kez var")
            gorulen.add(k.no)
            sonuc.kayitlar.append(k)
        except SatirHatasi as e:
            sonuc.hatalar.append(f"Satır {i}: {e}")
    return sonuc


def excel(satirlar: list[list[Any]], basliklar: Iterable[str] = SUTUNLAR, ad: str = "Partiler",
          sicaklik: list[list[Any]] | None = None) -> bytes:
    kitap = Workbook()
    sayfa = kitap.active
    sayfalar = [(sayfa, ad, list(basliklar), satirlar)]
    if sicaklik is not None:
        sayfalar.append((kitap.create_sheet(), "Sıcaklık", ["Parti no", "Dakika", "°C"], sicaklik))
    for s, baslik, ust, govde in sayfalar:
        s.title = baslik
        s.append(ust)
        for h in s[1]:
            h.font = Font(bold=True)
            s.column_dimensions[h.column_letter].width = 16
        for satir in govde:
            s.append([d.strftime("%d.%m.%Y") if isinstance(d, date) else d for d in satir])
            for h in s[s.max_row]:
                if h.data_type == "f":  # "=" ile başlayan yazı formül olarak çalışmasın
                    h.data_type = "s"
        s.freeze_panes = "A2"
    cikti = io.BytesIO()
    kitap.save(cikti)
    return cikti.getvalue()
