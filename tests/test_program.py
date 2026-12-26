import io
from datetime import date

import pytest
from openpyxl import load_workbook

from gida_ajani.aktar import ORNEK_SATIR, SUTUNLAR, SatirHatasi, excel, kayit_cevir, oku
from gida_ajani.kontrol import Kayit, Prosedur, kontrol
from gida_ajani.web import DUZELTILMIS, ORNEKLER, uygulama

KOD, PAROLA = "yalnizca-test", "yalnizca-deneme-icin"
P = Prosedur("BDM", "Badem içi", 135, 155, 14, 3.5, 5, 400)
IYI = [(d, 145.0) for d in range(0, 31, 2)]
SATIR = dict(zip(SUTUNLAR.values(), ORNEK_SATIR, strict=True))


def kayit(**k):
    return Kayit(
        **{
            "no": "URT-1",
            "urun_kod": "BDM",
            "hat": "K1",
            "tarih": "2026-12-28",
            "giren_kg": 1000,
            "cikan_kg": 960,
            "fire_kg": 38,
            "nem": 2.8,
            "dedektor": "geçti",
            "operator": "A",
            "sicaklik": IYI,
            **k,
        }
    )


@pytest.fixture
def demo(tmp_path):
    return uygulama(tmp_path, demo=True)[0].test_client()


@pytest.fixture
def kurulu(tmp_path):
    app, _ = uygulama(tmp_path, KOD, bugun=date(2026, 12, 28))
    c = app.test_client()
    c.post("/kurulum", data={"kurum": "Deneme", "ad": "Avdy", "parola": PAROLA, "parola2": PAROLA, "kod": KOD})
    c.post("/ornek")
    return app, c


# --- Kontroller ---


def test_uygun_kayitta_bos_alarm_yok():
    assert kontrol(kayit(), P) == []


@pytest.mark.parametrize(
    ("degisen", "kod", "metin"),
    [
        ({"dedektor": "kaldı"}, "metal", "geçmemiş"),
        ({"sicaklik": [*IYI[:5], (10, 163.0), *IYI[6:]]}, "sicak", "163 °C"),
        ({"sicaklik": IYI[:5]}, "az_kavrulmus", "8 dakika"),
        ({"nem": 3.6}, "nem", "%3,6"),
        ({"cikan_kg": 912}, "denge", "50 kg ürün kayıtta yok"),
        ({"cikan_kg": 990}, "denge", "28 kg fazla"),
        ({"cikan_kg": 935, "fire_kg": 60}, "fire", "%6, sınır %5"),
        ({"dedektor": "", "operator": ""}, "eksik", "metal dedektör, operatör"),
    ],
)
def test_her_sorun_yakalanir(degisen, kod, metin):
    (sorun,) = kontrol(kayit(**degisen), P)
    assert sorun.kod == kod and metin in sorun.mesaj


def test_sinirdaki_deger_sorun_degil():
    assert kontrol(kayit(nem=3.5, cikan_kg=950, fire_kg=50, sicaklik=[(d, 155.0) for d in range(0, 15, 2)]), P) == []


def test_en_ciddi_sorun_once():
    assert [s.kod for s in kontrol(kayit(dedektor="kaldı", nem=9, fire_kg=90, cikan_kg=910), P)] == [
        "metal",
        "nem",
        "fire",
    ]


# --- Excel ---


@pytest.mark.parametrize(
    ("degisen", "hata"),
    [
        ({"no": ""}, "boş olamaz"),
        ({"giren_kg": "çok"}, "sayı olmalı"),
        ({"giren_kg": 0}, "sıfırdan büyük"),
        ({"tarih": "dün"}, "28.12.2026"),
        ({"urun_kod": "XXX"}, "prosedürlerde yok"),
        ({"dedektor": "belki"}, "geçti"),
        ({"fire_kg": -1}, "eksi olamaz"),
    ],
)
def test_yanlis_satir_nedeniyle_reddedilir(degisen, hata):
    with pytest.raises(SatirHatasi, match=hata):
        kayit_cevir({**SATIR, **degisen}, {"BDM"})


def test_farkli_yazimlar_okunur():
    k = kayit_cevir(
        {**SATIR, "giren_kg": "1.050,5", "cikan_kg": "1.010", "dedektor": "GEÇTİ", "urun_kod": "bdm"}, {"BDM"}
    )
    assert (k.giren_kg, k.cikan_kg, k.dedektor, k.urun_kod) == (1050.5, 1010, "geçti", "BDM")


def test_dosyadaki_hatali_satir_digerlerini_engellemez():
    dosya = excel([ORNEK_SATIR, [*ORNEK_SATIR[:5], "x", *ORNEK_SATIR[6:]], ORNEK_SATIR], sicaklik=[["URT-1", 0, 40]])
    o = oku("a.xlsx", dosya, {"BDM"})
    assert len(o.kayitlar) == 1 and o.kayitlar[0].sicaklik == [(0, 40)]
    assert "Satır 3" in o.hatalar[0] and "iki kez" in o.hatalar[1]
    for ad, icerik in (("a.csv", b""), ("a.xlsx", b"bozuk"), ("a.xlsx", excel([], ["Başka"]))):
        with pytest.raises(SatirHatasi):
            oku(ad, icerik, {"BDM"})


def test_esittir_ile_baslayan_yazi_formul_olmaz():
    assert load_workbook(io.BytesIO(excel([["=1+1"]]))).active.cell(2, 1).data_type != "f"


# --- Program ---


def test_kurulmadan_hicbir_sayfa_acilmaz(tmp_path):
    c = uygulama(tmp_path, KOD)[0].test_client()
    for yol in ("/", "/partiler", "/sor", "/rapor.xlsx", "/yedek.db"):
        assert c.get(yol).headers["Location"] == "/kurulum"


def test_demo_sayfalari(demo):
    for yol in (
        "/",
        "/partiler",
        "/parti/URT-307",
        "/parti/URT-301",
        "/gorevler",
        "/sor",
        "/rapor",
        "/rapor?ay=2020-01",
        "/rapor.xlsx",
        "/prosedurler",
        "/yonetim",
        "/hesabim",
        "/sablon.xlsx",
        "/ornek/duzeltilmis.xlsx",
    ):
        assert demo.get(yol).status_code == 200, yol
    assert demo.get("/parti/YOK").status_code == 404
    assert "Bugün 8 iş var" in demo.get("/").text


def test_duzeltilen_excel_isi_kapatir(demo):
    assert "Giren ve çıkan ürün tutmuyor" in demo.get("/").text
    r = demo.post(
        "/yukle",
        data={"dosya": (io.BytesIO((ORNEKLER / DUZELTILMIS).read_bytes()), DUZELTILMIS)},
        follow_redirects=True,
    )
    assert "1 kayıt düzeltildi" in r.text and "Bugün 7 iş var" in r.text and "tutmuyor" not in r.text


def test_durdurma_onaysiz_yapilmaz(kurulu):
    app, c = kurulu
    istek = {"arac": "parti_bloke_et", "girdi": '{"parti_no": "URT-308", "neden": "Dedektörden geçmedi"}'}
    c.post("/onay-iste", data=istek)
    c.post("/onay-iste", data=istek)  # iki kez basılsa da tek istek olur
    assert c.get("/").text.count('class="bekleyen"') == 1 and "Durduruldu" not in c.get("/partiler").text
    c.post("/yonetim/kullanici", data={"ad": "Deniz", "parola": PAROLA, "rol": "calisan"})
    calisan = app.test_client()
    calisan.post("/giris", data={"ad": "Deniz", "parola": PAROLA})
    assert calisan.post("/onay/1", data={"karar": "evet"}).status_code == 403
    assert calisan.post("/prosedurler", data={"kod": "BDM"}).status_code == 403
    assert "onaylandı ve yapıldı" in c.post("/onay/1", data={"karar": "evet"}, follow_redirects=True).text
    assert "Durduruldu" in c.get("/partiler").text and "Metal dedektörden geçmemiş ürün" not in c.get("/").text
    assert c.post("/onay/1", data={"karar": "evet"}).status_code == 404  # aynı karar iki kez verilmez


def test_asistan_veriyi_kendisi_degistiremez(kurulu):
    c = kurulu[1]
    c.post("/sor", data={"soru": "Badem stoğu yetiyor mu? Yetmiyorsa talep aç."})
    sayfa = c.get("/sor").text
    assert "eksik 2250 kg" in sayfa and "onayına gitti" in sayfa and "Avdy (asistan)" in sayfa
    assert "Stok bekleyen siparişe yetmiyor" in c.get("/").text
    c.post("/onay/1", data={"karar": "evet"})
    assert "Stok bekleyen siparişe yetmiyor" not in c.get("/").text


def test_kabul_nedeni_ister_metal_kabul_edilmez(kurulu):
    c = kurulu[1]
    assert (
        "kabul edilemez" in c.post("/parti/URT-308/kabul", data={"neden": "bir şey olmaz"}, follow_redirects=True).text
    )
    assert "Neden kabul ettiğini yaz" in c.post("/parti/URT-314/kabul", data={"neden": " "}, follow_redirects=True).text
    c.post("/parti/URT-314/kabul", data={"neden": "Elek değişti, denendi"})
    assert "Fire sınırın üstünde" not in c.get("/").text and "Avdy: Elek değişti" in c.get("/parti/URT-314").text


def test_gorev_verilir_gecikince_gorunur(tmp_path):
    app, vt = uygulama(tmp_path, demo=True)
    c = app.test_client()
    form = {"konu": "URT-310", "kod": "nem", "baslik": "Ürün fazla nemli", "sorumlu": "Üretim", "gun": "1"}
    assert "Görev Üretim adına açıldı" in c.post("/gorev", data=form, follow_redirects=True).text
    assert "açık bir görev zaten var" in c.post("/gorev", data=form, follow_redirects=True).text
    with vt.db as db:
        db.execute("UPDATE gorev SET son_gun = '2026-12-20'")
    assert "gecikti" in c.get("/gorevler").text and "gecikti" in c.get("/").text
    c.post("/gorev/1/bitti")
    assert "0 açık görev" in c.get("/gorevler").text


def test_prosedur_degisince_partiler_yeniden_kontrol_edilir(kurulu):
    c = kurulu[1]
    form = {
        "kod": "FST",
        "ad": "Antep fıstığı",
        "sicak_alt": "120",
        "sicak_ust": "140",
        "sure_dk": "12",
        "nem_ust": "4",
        "fire_ust": "12,5",
        "kg_maliyet": "890",
        "guvenlik": "1500",
    }
    r = c.post("/prosedurler", data=form, follow_redirects=True).text
    assert "en yüksek fire 6 yerine 12,5" in r and "Fire sınırın üstünde" not in c.get("/").text
    assert "sayı olmalı" in c.post("/prosedurler", data={**form, "nem_ust": "az"}, follow_redirects=True).text


def test_rapor_rakamlari(demo):
    sayfa = demo.get("/rapor").text
    assert "Aralık 2026 raporu" in sayfa and "18 partiden 11" in sayfa and "%61" in sayfa
    satirlar = load_workbook(io.BytesIO(demo.get("/rapor.xlsx?ay=2026-12").data)).active
    assert satirlar.max_row == 19


def test_baska_program_baglanir(kurulu):
    c = kurulu[1]
    assert c.get("/api/isler").status_code == 401  # anahtar açılmadan bağlantı yok
    c.post("/yonetim", data={"baglanti": "1"})
    anahtar = c.get("/yonetim").text.split("Bearer ")[1].split("<")[0].strip()
    baslik = {"Authorization": f"Bearer {anahtar}"}
    govde = [{**SATIR, "no": "URT-900", "nem": 9, "sicaklik": IYI}, {"no": "URT-901"}]
    r = c.post("/api/kayitlar", json=govde, headers=baslik)
    assert (
        r.status_code == 422 and r.json[0]["sorunlar"] == ["Nem %9, sınır %3,5"] and "boş olamaz" in r.json[1]["hata"]
    )
    assert "URT-900" in {i["konu"] for i in c.get("/api/isler", headers=baslik).json}
    assert c.post("/api/kayitlar", json=[], headers={"Authorization": "Bearer yanlis"}).status_code == 401
