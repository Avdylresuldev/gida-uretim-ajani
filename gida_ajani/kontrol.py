"""Üretim kaydını prosedürdeki sınırlarla karşılaştırır. Dil modeli kullanmaz: aynı kayıt hep aynı sonucu verir."""

from __future__ import annotations

from dataclasses import dataclass, field

DENGE_PAYI = 0.01  # giren miktarın yüzde biri kadar tartı farkı olağan sayılır
DEDEKTOR = {"geçti": "geçti", "kaldı": "kaldı", "": "boş"}


@dataclass(frozen=True)
class Prosedur:
    kod: str
    ad: str
    sicak_alt: float
    sicak_ust: float
    sure_dk: float
    nem_ust: float
    fire_ust: float
    kg_maliyet: float = 0


@dataclass(frozen=True)
class Kayit:
    no: str
    urun_kod: str
    hat: str
    tarih: str
    giren_kg: float
    cikan_kg: float
    fire_kg: float
    nem: float | None = None
    dedektor: str = ""
    operator: str = ""
    ham_parti: str = ""
    sicaklik: list[tuple[float, float]] = field(default_factory=list)  # (dakika, °C)

    @property
    def fire_yuzde(self) -> float:
        return round(100 * self.fire_kg / self.giren_kg, 1)

    @property
    def kayip_kg(self) -> float:
        """Girenin ne çıkana ne fireye yazılmış kısmı. Eksi değer: çıkan, girenden fazla."""
        return round(self.giren_kg - self.cikan_kg - self.fire_kg, 1)

    @property
    def bos_alanlar(self) -> dict[str, str]:
        """Doldurulmamış kontroller: alan ve okunur adı."""
        hepsi = (("dedektor", "metal dedektör", self.dedektor), ("nem", "nem", self.nem is not None),
                 ("sicaklik", "sıcaklık", self.sicaklik), ("operator", "operatör", self.operator))
        return {alan: ad for alan, ad, dolu in hepsi if not dolu}


@dataclass(frozen=True)
class Sorun:
    kod: str
    mesaj: str
    alan: str  # formda kırmızıyla işaretlenecek alan
    aralik: tuple[float, float] | None = None  # sıcaklık şeridinde işaretlenecek dakikalar


def s(x: float) -> str:
    """Türkçe sayı: 1.050 ve 4,8"""
    return f"{x:,.1f}".removesuffix(".0").translate(str.maketrans(",.", ".,"))


def _disarida(sicaklik: list[tuple[float, float]], ust: float) -> tuple[float, float] | None:
    dakikalar = [d for d, c in sicaklik if c > ust]
    return (min(dakikalar), max(dakikalar)) if dakikalar else None


def pisme_suresi(sicaklik: list[tuple[float, float]], alt: float) -> float:
    """İki ölçümü de en düşük sıcaklığın üstünde olan zaman dilimlerinin toplamı, dakika."""
    return sum(b[0] - a[0] for a, b in zip(sicaklik, sicaklik[1:], strict=False) if min(a[1], b[1]) >= alt)


def kontrol(k: Kayit, p: Prosedur) -> list[Sorun]:
    """En ciddi sorun önce. Boş liste: kayıt prosedüre uyuyor."""
    sonuc = []
    if k.dedektor == "kaldı":
        sonuc.append(Sorun("metal", "Ürün metal dedektörden geçmemiş", "dedektor"))
    if k.sicaklik:
        if (sure := pisme_suresi(k.sicaklik, p.sicak_alt)) < p.sure_dk:
            sonuc.append(Sorun("az_kavrulmus", f"{s(p.sicak_alt)} °C üstünde {s(sure)} dakika kalmış, "
                               f"en az {s(p.sure_dk)} gerekiyor", "sicaklik", _disarida(k.sicaklik, p.sicak_alt)))
        if aralik := _disarida(k.sicaklik, p.sicak_ust):
            en = max(c for _, c in k.sicaklik)
            sonuc.append(Sorun("sicak", f"Kavurma {s(en)} °C'ye çıkmış, sınır {s(p.sicak_ust)} °C", "sicaklik", aralik))
    if k.nem is not None and k.nem > p.nem_ust:
        sonuc.append(Sorun("nem", f"Nem %{s(k.nem)}, sınır %{s(p.nem_ust)}", "nem"))
    if abs(k.kayip_kg) > DENGE_PAYI * k.giren_kg:
        sonuc.append(Sorun("denge", f"{s(k.kayip_kg)} kg ürün kayıtta yok" if k.kayip_kg > 0
                           else f"Çıkan, girenden {s(-k.kayip_kg)} kg fazla", "cikan_kg"))
    if k.fire_yuzde > p.fire_ust:
        sonuc.append(Sorun("fire", f"Fire %{s(k.fire_yuzde)}, sınır %{s(p.fire_ust)}", "fire_kg"))
    if bos := k.bos_alanlar:
        sonuc.append(Sorun("eksik", f"Formda boş yer var: {', '.join(bos.values())}", next(iter(bos))))
    return sonuc
