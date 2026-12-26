"""Bulunan sorunu yapılacak işe çevirir. Metinler sabittir, model yazmaz: aynı hatada herkes aynı adımı görür."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import quote

from .araclar import UrunGirdi, stok_sorgula
from .depo import Depo
from .kontrol import s

SIRA = ("metal", "az_kavrulmus", "nem", "sicak", "denge", "fire", "eksik")
NEDEN_ADI = {"metal": "Metal dedektör", "az_kavrulmus": "Az kavrulma", "nem": "Yüksek nem", "sicak": "Fazla sıcaklık",
             "denge": "Kayıp ürün", "fire": "Yüksek fire", "eksik": "Boş form"}

# kod: (başlık, listede yazan kısa iş, neden önemli, adımlar, mesajın gideceği birim)
METIN: dict[str, tuple[str, str, str, list[str], str]] = {
    "metal": ("Metal dedektörden geçmemiş ürün var", "Hemen durdur",
              "Üründe metal parça olabilir. Bu parti sevk edilirse müşteri zarar görür.",
              ["Partiyi durdur, sevkiyata çıkmasın.", "Ürünü dedektörden yeniden geçir, ayrılan ürünü kaliteye ver.",
               "Yeni sonucu forma yazıp yeniden yükle."], "Kalite"),
    "az_kavrulmus": ("Kavurma kısa sürmüş", "Kaliteye sor, gerekirse yeniden kavur",
                     "Ürün doğru sıcaklıkta yeterince kalmamış. Mikrop yükü ve raf ömrü güvence altında değil.",
                     ["Partiyi beklemeye al.", "Kaliteden mikrobiyoloji sonucu iste.",
                      "Kalite karar verince kabul et ya da durdur."], "Kalite"),
    "nem": ("Ürün fazla nemli", "Yeniden kurut",
            "Yüksek nem küf riskini artırır. Paketlenirse rafta bozulabilir.",
            ["Partiyi paketlemeden ayır.", "Yeniden kurut ve nemi bir daha ölç.", "Yeni değeri forma yazıp yükle."],
            "Üretim"),
    "sicak": ("Kavurma sıcaklığı sınırı aşmış", "Tadına ve rengine bak, fırını kontrol ettir",
              "Ürün yanmış ya da acımış olabilir. Aynı fırında sonraki parti de aynı duruma düşebilir.",
              ["Numuneye bak: renk ve tat uygun mu?", "Bakımdan fırının sıcaklık ayarını kontrol etmesini iste.",
               "Ürün iyiyse nedenini yazıp kabul et, değilse durdur."], "Bakım"),
    "denge": ("Giren ve çıkan ürün tutmuyor", "Tartı fişlerine bak",
              "Kaybolan kilo ya yanlış yazılmıştır ya da kayıt dışı kalmıştır. İkisi de stoğu bozar.",
              ["Çıkış ve fire tartı fişlerini formla karşılaştır.", "Yanlış olan sayıyı düzelt.",
               "Düzelen Excel'i yükle. Eskisinin yerine kendisi geçer."], "Üretim"),
    "fire": ("Fire sınırın üstünde", "Hattı kontrol ettir",
             "Bu partide olması gerekenden fazla ürün atılmış.",
             ["Aynı hattın son partilerine bak: hep mi yüksek?",
              "Bakımdan elek ve kırıcı ayarını kontrol etmesini iste.",
              "Nedenini yazıp kaydı kapat."], "Bakım"),
    "eksik": ("Üretim formu eksik doldurulmuş", "Operatöre tamamlat",
              "Boş kontrol, yapılmamış kontrol sayılır. Denetimde sorulur.",
              ["Vardiya sorumlusundan boş yeri doldurmasını iste.", "Kontrol yapılmadıysa şimdi yap.",
               "Tamamlanan Excel'i yükle."], "Üretim"),
}


@dataclass(frozen=True)
class Is:
    sira: tuple[int, str]
    konu: str
    kod: str
    baslik: str
    yap: str
    neden: str
    adimlar: list[str]
    kayit: dict[str, Any] | None = None
    sorun: Any = None
    birim: str = ""
    mesaj: str = ""
    dugmeler: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)  # (yazı, araç, girdi)
    siparisler: list[Any] = field(default_factory=list)

    @property
    def mailto(self) -> str:
        return f"mailto:?subject={quote(f'{self.konu}: {self.baslik}')}&body={quote(self.mesaj)}"


def _tarih(t: str) -> str:
    return date.fromisoformat(t).strftime("%d.%m.%Y")


def isler(depo: Depo) -> list[Is]:
    sonuc = []
    for x in depo.listele():
        if not x["acik"]:
            continue
        k, p, sorun = x["k"], x["p"], x["acik"][0]
        baslik, yap, neden, adimlar, birim = METIN[sorun.kod]
        siparisler = depo.siparisler(k.ham_parti) if sorun.kod in ("metal", "nem", "az_kavrulmus") else []
        if sorun.kod == "fire":
            fazla = (k.fire_kg - k.giren_kg * p.fire_ust / 100) * (p.kg_maliyet or 0)
            neden += f" Sınırın üstündeki kısım yaklaşık {s(round(fazla))} TL."
        diger = "".join(f" Ayrıca: {i.mesaj}." for i in x["acik"][1:])
        mesaj = (f"Merhaba,\n\n{k.no} numaralı {p.ad} partisinde sorun var. {k.hat}, {_tarih(k.tarih)}.\n"
                 + "\n".join(f"- {i.mesaj}" for i in x["acik"])
                 + "\n\nYapılacaklar:\n" + "\n".join(f"{n}. {a}" for n, a in enumerate(adimlar, 1)))
        dugme = [("Partiyi durdur", "parti_bloke_et", {"parti_no": k.no, "neden": sorun.mesaj})]
        sonuc.append(Is((SIRA.index(sorun.kod), k.no), k.no, sorun.kod, baslik, yap, f"{sorun.mesaj}. {neden}{diger}",
                        adimlar, x, sorun, birim, mesaj, dugme, siparisler))
    for kod, p in depo.prosedurler().items():
        d = stok_sorgula(depo.vt.db, UrunGirdi(urun_kod=kod))
        if d["eksik_kg"] > 0 and d["bekleyen_siparis_kg"] and not depo.vt.db.execute(
                "SELECT 1 FROM satinalma_talebi WHERE urun_kod = ?", (kod,)).fetchone():
            girdi = {"urun_kod": kod, "miktar_kg": d["eksik_kg"],
                     "gerekce": "Bekleyen sipariş ve güvenlik stoğu karşılanmıyor"}
            sonuc.append(Is((len(SIRA), kod), p.ad, "stok", "Stok bekleyen siparişe yetmiyor", "Satın alma talebi aç",
                            f"Serbest stok {s(d['serbest_stok_kg'])} kg. "
                            f"Bekleyen sipariş {s(d['bekleyen_siparis_kg'])} kg, "
                            f"güvenlik stoğu {s(d['guvenlik_stogu_kg'])} kg. Eksik: {s(d['eksik_kg'])} kg.",
                            ["Talebi aç, yönetici onaylasın.", "Tedarikçiden termin al.",
                             "Mal gelince ham partiyi stoğa ekle."],
                            dugmeler=[("Talebi aç", "satinalma_talebi_ac", girdi)]))
    return sorted(sonuc, key=lambda i: i.sira)
