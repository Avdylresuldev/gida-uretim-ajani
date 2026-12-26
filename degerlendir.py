"""Kontrolleri ölçer: uygun kayıtlara bilerek hata konur, kaçı yakalanıyor ve boş alarm var mı?

python degerlendir.py
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import replace

from gida_ajani.kontrol import Kayit, Prosedur, kontrol
from gida_ajani.veritabani import URUNLER

ADET = 600
PROSEDUR = [Prosedur(u[0], u[1], *u[3:9]) for u in URUNLER]


def uygun(r: random.Random, p: Prosedur) -> Kayit:
    giren = r.randrange(600, 1500, 5)
    fire = round(giren * r.uniform(0.01, p.fire_ust / 100), 1)
    orta = (p.sicak_alt + p.sicak_ust) / 2
    olcum = [(d, round(40 + (orta - 40) * min(1, d / 8) + r.uniform(-2, 2), 1)) for d in range(0, 34, 2)]
    return Kayit("URT-1", p.kod, "K1", "2026-12-28", giren, round(giren - fire - giren * r.uniform(-0.009, 0.009), 1),
                 min(fire, giren * p.fire_ust / 100), round(r.uniform(1.5, p.nem_ust), 1), "geçti", "A", "", olcum)


HATA: dict[str, tuple[str, Callable[[Kayit, Prosedur, random.Random], Kayit]]] = {
    "metal dedektörden geçmemiş": ("metal", lambda k, p, r: replace(k, dedektor="kaldı")),
    "tek ölçümde sınır aşılmış": ("sicak", lambda k, p, r: replace(k, sicaklik=[
        (d, p.sicak_ust + r.uniform(0.5, 15) if d == 16 else c) for d, c in k.sicaklik])),
    "kısa kavrulmuş": ("az_kavrulmus", lambda k, p, r: replace(k, sicaklik=k.sicaklik[:r.randrange(3, 10)])),
    "nem yüksek": ("nem", lambda k, p, r: replace(k, nem=p.nem_ust + r.uniform(0.1, 3))),
    "yüzde 2'den çok ürün kayıp": ("denge", lambda k, p, r: replace(
        k, cikan_kg=k.giren_kg - k.fire_kg - k.giren_kg * r.uniform(0.02, 0.1))),
    "yüzde 1'den az ürün kayıp": ("denge", lambda k, p, r: replace(
        k, cikan_kg=k.giren_kg - k.fire_kg - k.giren_kg * r.uniform(0.002, 0.009))),
    "fire yüksek": ("fire", lambda k, p, r: replace(
        k, fire_kg=k.giren_kg * (p.fire_ust / 100 + r.uniform(0.002, 0.08)))),
    "formda boş yer": ("eksik", lambda k, p, r: replace(k, **{r.choice(["dedektor", "operator"]): ""})),
}

if __name__ == "__main__":
    r = random.Random(1)
    kayitlar = [(uygun(r, p), p) for _ in range(ADET // len(PROSEDUR)) for p in PROSEDUR]
    print(f"{'uygun kayıtta boş alarm':<30}{sum(bool(kontrol(k, p)) for k, p in kayitlar):>4}/{len(kayitlar)}")
    for ad, (kod, boz) in HATA.items():
        n = sum(any(s.kod == kod for s in kontrol(boz(k, p, r), p)) for k, p in kayitlar)
        print(f"{ad:<30}{n:>4}/{len(kayitlar)}")
