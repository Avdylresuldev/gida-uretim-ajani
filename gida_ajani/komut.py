"""Komut satırı.

python -m gida_ajani.komut --demo                 hazır senaryolar, anahtar gerekmez
python -m gida_ajani.komut "Badem stoğu ne?"      tek soru
"""

from __future__ import annotations

import argparse
import os
from typing import Any

from .ajan import Ajan
from .kural_modeli import KuralModeli
from .veritabani import baglan

DEMO = [
    ("Badem stoğu yetiyor mu? Yetmiyorsa satın alma talebi aç.", True),
    ("PRT-104 partisinde aflatoksin şüphesi var. İzle ve bloke et.", False),
    ("Hangi hatta fire yüksek?", True),
]


def elle_onay(ad: str, girdi: dict[str, Any]) -> bool:
    print(f"  ONAY GEREKİYOR: {ad} {girdi}")
    return input("  Onaylıyor musun? (e/h) ").strip().lower() == "e"


def yazdir(ajan: Ajan, soru: str) -> None:
    print(f"\nSORU   {soru}")
    sonuc = ajan.sor(soru)
    for ad, girdi, basarili in sonuc.adimlar:
        print(f"  {'✓' if basarili else '✗'} {ad} {girdi}")
    print(f"CEVAP  {sonuc.metin}")


def main() -> None:
    p = argparse.ArgumentParser(description="Gıda üretimi için araç kullanan ajan.")
    p.add_argument("soru", nargs="?")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--db", default=":memory:")
    a = p.parse_args()
    db = baglan(a.db)
    gercek = bool(os.environ.get("ANTHROPIC_API_KEY")) and not a.demo
    istemci = None if gercek else KuralModeli()
    print("Model:", "Claude" if gercek else "yerel kural taklidi (gerçek model değil)")

    if a.demo:
        for soru, karar in DEMO:
            def onay(ad: str, girdi: dict[str, Any], karar: bool = karar) -> bool:
                print(f"  ONAY   {ad}: {'evet' if karar else 'hayır'}")
                return karar

            yazdir(Ajan(db, onay, istemci), soru)
        print("\nDENETİM KAYDI")
        for s in db.execute("SELECT id, arac, sonuc FROM denetim"):
            print(f"  {s['id']} {s['arac']:<20} {s['sonuc'][:70]}")
    elif a.soru:
        yazdir(Ajan(db, elle_onay, istemci), a.soru)
    else:
        p.print_help()


if __name__ == "__main__":
    main()
