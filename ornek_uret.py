"""Örnek üretim kayıtlarını üretir: python ornek_uret.py. Yedi kayda bilerek hata konur."""

import math
import random
from datetime import date, timedelta
from pathlib import Path

from gida_ajani.aktar import excel
from gida_ajani.veritabani import URUNLER

HEDEF = Path("ornekler")
SINIR = {u[0]: u for u in URUNLER}
OPERATOR = {"Kavurma-1": "A. Yılmaz", "Kavurma-2": "S. Demir"}


def serit(kod: str, r: random.Random, tepe: float = 0, kisa: bool = False) -> list[tuple[int, float]]:
    """İki dakikada bir ölçüm: ısınır, aralıkta kalır, soğur. tepe: sınırın kaç derece üstüne çıkar."""
    alt, ust = SINIR[kod][3], SINIR[kod][4]
    orta, son, noktalar = (alt + ust) / 2, 18 if kisa else 32, []
    for dk in range(0, son + 1, 2):
        c = 40 + (orta - 40) * min(1, dk / 8) ** 0.7
        if dk > son - 4:
            c -= (orta - 95) * (dk - son + 4) / 4
        if tepe and 14 <= dk <= 20:
            c += (ust + tepe - orta) * math.sin(math.pi * (dk - 12) / 10)
        noktalar.append((dk, round(c + r.uniform(-1.6, 1.6), 1)))
    return noktalar


def uret() -> tuple[list[list], list[list]]:
    r, satirlar, sicaklik = random.Random(7), [], []
    ham = {"BDM": ["PRT-101", "PRT-102"], "FST": ["PRT-103", "PRT-104"], "FND": ["PRT-105"]}
    for i in range(18):
        no, kod, hat = f"URT-{301 + i}", ("BDM", "FST", "FND")[i % 3], f"Kavurma-{1 + i % 2}"
        gun = date(2026, 12, 21) + timedelta(days=i // 3)
        giren = r.randrange(900, 1150, 10)
        fire = round(giren * r.uniform(0.028, 0.042))
        satir = [no, kod, ham[kod][i % len(ham[kod])], hat, gun, giren, giren - fire - r.randrange(0, 5), fire,
                 round(r.uniform(2.1, 2.8), 1), "geçti", OPERATOR[hat]]
        noktalar = serit(kod, r, tepe=13 if no == "URT-307" else 0, kisa=no == "URT-312")
        if no == "URT-308":
            satir[9] = "kaldı"
        elif no == "URT-310":
            satir[8] = 4.8
        elif no == "URT-314":
            satir[7], satir[6] = round(giren * 0.106), giren - round(giren * 0.106) - 2
        elif no == "URT-315":
            satir[6] -= 48
        elif no == "URT-317":
            satir[9] = satir[10] = ""
        satirlar.append(satir)
        sicaklik += [[no, d, c] for d, c in noktalar]
    return satirlar, sicaklik


if __name__ == "__main__":
    HEDEF.mkdir(exist_ok=True)
    satirlar, sicaklik = uret()
    (HEDEF / "uretim-kayitlari.xlsx").write_bytes(excel(satirlar, sicaklik=sicaklik))
    duzgun = next(s for s in satirlar if s[0] == "URT-315")
    duzgun[6] += 48
    (HEDEF / "URT-315-duzeltilmis.xlsx").write_bytes(
        excel([duzgun], sicaklik=[s for s in sicaklik if s[0] == "URT-315"]))
    print(f"{len(satirlar)} kayıt yazıldı")
