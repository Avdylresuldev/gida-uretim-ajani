import asyncio
import json
from types import SimpleNamespace as N

import pytest

from gida_ajani import Ajan, baglan
from gida_ajani.araclar import ARACLAR, calistir
from gida_ajani.kural_modeli import KuralModeli


def evet(*_):
    return True


def hayir(*_):
    return False


class SiraliModel:
    """Önceden yazılmış yanıtları sırayla verir."""

    def __init__(self, *yanitlar):
        self.yanitlar, self.istekler = list(yanitlar), []
        self.messages = self

    def create(self, **istek):
        self.istekler.append(istek)
        return self.yanitlar.pop(0) if len(self.yanitlar) > 1 else self.yanitlar[0]


def arac(ad, _id="t1", **girdi):
    return N(stop_reason="tool_use", content=[N(type="tool_use", id=_id, name=ad, input=girdi)])


def metin(s):
    return N(stop_reason="end_turn", content=[N(type="text", text=s)])


@pytest.fixture
def db():
    return baglan()


def test_onayla_satinalma_talebi_acilir(db):
    s = Ajan(db, evet, KuralModeli()).sor("Badem stoğu yetiyor mu? Yetmiyorsa satın alma talebi aç.")
    assert [a[0] for a in s.adimlar] == ["stok_sorgula", "satinalma_talebi_ac"]
    # 1800 bekleyen + 2000 güvenlik stoğu - 1550 serbest stok
    assert db.execute("SELECT miktar_kg FROM satinalma_talebi").fetchone()[0] == 2250


def test_onay_yoksa_veritabani_degismez(db):
    s = Ajan(db, hayir, KuralModeli()).sor("PRT-104 partisini izle ve bloke et")
    assert "onaylamadı" in s.metin
    assert db.execute("SELECT durum FROM parti WHERE no = 'PRT-104'").fetchone()[0] == "serbest"


def test_model_onayi_atlayamaz(db):
    """Model doğrudan yazan aracı çağırsa bile onay işlevi sorulur."""
    model = SiraliModel(arac("parti_bloke_et", parti_no="PRT-101", neden="acil durum"), metin("tamam"))
    sorulan = []
    Ajan(db, lambda ad, g: sorulan.append(ad) or False, model).sor("x")
    assert sorulan == ["parti_bloke_et"]
    assert model.istekler[1]["messages"][-1]["content"][0]["is_error"] is True


def test_ayni_yazma_iki_kez_yapilmaz(db):
    cagri = {"urun_kod": "FND", "miktar_kg": 100, "gerekce": "deneme talebi"}
    model = SiraliModel(arac("satinalma_talebi_ac", "t1", **cagri), arac("satinalma_talebi_ac", "t2", **cagri),
                        metin("bitti"))
    Ajan(db, evet, model).sor("x")
    assert db.execute("SELECT COUNT(*) FROM satinalma_talebi").fetchone()[0] == 1


def test_reddedilen_islem_yeniden_sorulmaz(db):
    cagri = arac("parti_bloke_et", parti_no="PRT-101", neden="kalite şüphesi")
    sorulan = []
    Ajan(db, lambda ad, g: sorulan.append(ad) or False, SiraliModel(cagri, cagri, metin("bitti"))).sor("x")
    assert len(sorulan) == 1


def test_sonsuz_dongu_durur(db):
    s = Ajan(db, evet, SiraliModel(arac("fire_raporu")), azami_adim=3).sor("x")
    assert not s.tamamlandi and len(s.adimlar) == 3


@pytest.mark.parametrize(("ad", "girdi", "beklenen"), [
    ("tablo_sil", {}, "Böyle bir araç yok"),
    ("stok_sorgula", {"urun_kod": "XXX"}, "Ürün bulunamadı"),
    ("stok_sorgula", {"urun_kod": "BDM", "sql": "DROP TABLE urun"}, "Geçersiz girdi"),
    ("satinalma_talebi_ac", {"urun_kod": "BDM", "miktar_kg": -5, "gerekce": "hatalı"}, "Geçersiz girdi"),
])
def test_hatali_cagri_modele_aciklanir(db, ad, girdi, beklenen):
    sonuc, hata = calistir(db, ad, girdi, evet)
    assert hata and beklenen in sonuc


def test_bloke_parti_stoktan_duser(db):
    once = json.loads(calistir(db, "stok_sorgula", {"urun_kod": "FST"}, evet)[0])["serbest_stok_kg"]
    calistir(db, "parti_bloke_et", {"parti_no": "PRT-104", "neden": "kalite şüphesi"}, evet)
    sonra = json.loads(calistir(db, "stok_sorgula", {"urun_kod": "FST"}, evet)[0])["serbest_stok_kg"]
    assert once - sonra == 800


def test_her_cagri_denetime_yazilir(db):
    calistir(db, "fire_raporu", {}, evet)
    calistir(db, "olmayan", {}, evet)
    assert db.execute("SELECT COUNT(*) FROM denetim").fetchone()[0] == 2


def test_mcp_yalnizca_okuyan_araclari_acar():
    pytest.importorskip("mcp.server.mcpserver")
    from mcp import Client

    from gida_ajani.mcp_sunucu import sunucu_kur

    async def dene():
        async with Client(sunucu_kur()) as istemci:
            adlar = {t.name for t in (await istemci.list_tools()).tools}
            yanit = await istemci.call_tool("stok_sorgula", {"urun_kod": "FND"})
            return adlar, yanit.content[0].text

    adlar, cevap = asyncio.run(dene())
    assert adlar == {a.ad for a in ARACLAR.values() if not a.yazar}
    assert json.loads(cevap)["serbest_stok_kg"] == 1700
