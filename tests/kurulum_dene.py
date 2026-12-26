"""Çalışan programı dışarıdan dener: kurar, örnek kayıtları yükler, sorunlu partiyi durdurur.

python tests/kurulum_dene.py             ilk kurulum
python tests/kurulum_dene.py --tekrar    yeniden başlatınca kayıtlar duruyor mu?

GitHub Actions bunu temiz Windows, Mac ve Linux makinelerinde çalıştırır. Ek kütüphane istemez.
"""

import http.cookiejar
import os
import sys
import time
import urllib.parse
import urllib.request

ADRES = "http://127.0.0.1:5005"
HESAP = {"ad": "deneme", "parola": "yalnizca-deneme-icin"}
acici = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def iste(yol: str, form: dict | None = None) -> str:
    veri = None if form is None else urllib.parse.urlencode(form).encode()
    with acici.open(ADRES + yol, veri, timeout=60) as y:
        return y.read().decode("utf-8", errors="replace")


def bekle(saniye: int = 240) -> None:
    son = time.monotonic() + saniye
    while time.monotonic() < son:
        try:
            iste("/saglik")
            return
        except OSError:
            time.sleep(1)
    sys.exit("Program açılmadı")


if __name__ == "__main__":
    bekle()
    if "--tekrar" in sys.argv:
        iste("/giris", HESAP)
        assert "Durduruldu" in iste("/partiler"), "kayıtlar kaybolmuş"
        sys.exit(print("Yeniden başlatınca kayıtlar duruyor"))
    iste("/kurulum", {**HESAP, "parola2": HESAP["parola"], "kurum": "Deneme Gıda", "kod": os.environ["KURULUM_KODU"]})
    assert "Metal dedektörden geçmemiş" in iste("/ornek", {}), "sorunlu parti bulunamadı"
    girdi = '{"parti_no": "URT-308", "neden": "Metal dedektörden geçmedi"}'
    assert "Onayla" in iste("/onay-iste", {"arac": "parti_bloke_et", "girdi": girdi}), "onay istenmedi"
    assert "onaylandı ve yapıldı" in iste("/onay/1", {"karar": "evet"}), "parti durdurulamadı"
    print("Kuruldu, metal dedektörden geçmeyen partiyi buldu, onayla durdurdu")
