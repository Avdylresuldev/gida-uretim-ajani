"""Web arayüzü ve JSON API. Başlatmak için: python -m gida_ajani"""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from flask import Flask, Response, flash, g, redirect, render_template, request, url_for
from werkzeug.exceptions import HTTPException, NotFound

from .ajan import Ajan
from .aktar import ORNEK_SATIR, SUTUNLAR, Okuma, SatirHatasi, excel, kayit_cevir, oku
from .depo import ISLEM_ADI, Depo, DepoHatasi, _simdi
from .hesap import giris_kur, yonetici_ister
from .kontrol import Prosedur, kontrol, s
from .kural_modeli import KuralModeli
from .rehber import NEDEN_ADI, isler
from .veritabani import ornek_doldur
from .vt import KayitYok, Vt

ORNEKLER = Path(__file__).parent.parent / "ornekler"
ORNEK_GUN = date(2026, 12, 28)  # örnek kayıtlar Aralık 2026 tarihli, demo o güne göre çalışır
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DUZELTILMIS = "URT-315-duzeltilmis.xlsx"
AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
ARAC_ADI = {"stok_sorgula": "Stoğa baktı", "siparis_durumu": "Siparişe baktı", "parti_izle": "Partiyi izledi",
            "fire_raporu": "Fire raporuna baktı", "satinalma_talebi_ac": "Satın alma talebi istedi",
            "parti_bloke_et": "Partiyi durdurmak istedi"}
PROSEDUR_ALANI = {
    "sicak_alt": "En düşük sıcaklık, °C", "sicak_ust": "En yüksek sıcaklık, °C", "sure_dk": "En az süre, dakika",
    "nem_ust": "En yüksek nem, %", "fire_ust": "En yüksek fire, %", "kg_maliyet": "Bir kilonun maliyeti, TL",
}


def serit(sicaklik: list[tuple[float, float]], p: Prosedur, aralik: tuple[float, float] | None) -> dict[str, Any]:
    """Sıcaklık şeridinin çizim ölçüleri: 0-100 arası yüzde olarak."""
    son = max((d for d, _ in sicaklik), default=30) or 30
    ust = max([c for _, c in sicaklik] + [p.sicak_ust]) + 15
    x, y = (lambda d: round(4 + 93 * d / son, 2)), (lambda c: round(96 - 92 * (c - 30) / (ust - 30), 2))
    icinde = [(d, c) for d, c in sicaklik if aralik and aralik[0] <= d <= aralik[1]]
    daire = None
    if icinde:
        xs, ys = [x(d) for d, _ in icinde], [y(c) for _, c in icinde]
        daire = (min(xs) - 3, min(ys) - 7, max(xs) - min(xs) + 6, max(ys) - min(ys) + 14)
    return {"cizgi": " ".join(f"{x(d)},{y(c)}" for d, c in sicaklik), "bant": (y(p.sicak_ust), y(p.sicak_alt)),
            "daire": daire, "dakikalar": [(x(d), int(d)) for d in range(0, int(son) + 1, 10)],
            "ust": s(p.sicak_ust), "alt": s(p.sicak_alt)}


def cizelge(gunler: list[tuple[str, float]]) -> dict[str, Any]:
    """Günlük fire çizgisi."""
    en = max((v for _, v in gunler), default=1) * 1.25 or 1
    n = max(1, len(gunler) - 1)
    noktalar = [(round(6 + 88 * i / n, 2), round(88 - 76 * v / en, 2), g, v) for i, (g, v) in enumerate(gunler)]
    return {"noktalar": noktalar, "cizgi": " ".join(f"{x},{y}" for x, y, *_ in noktalar)}


def uygulama(klasor: Path, kurulum_kodu: str = "", demo: bool = False, istemci: Any = None,
             bugun: date | None = None) -> tuple[Flask, Vt]:
    """istemci ve bugun yalnızca testte verilir."""
    app = Flask(__name__)
    vt = Vt(klasor / "uretim.db", "")
    depo = Depo(vt)
    giris_kur(app, vt, klasor, kurulum_kodu, demo, acik=("api_kayitlar", "api_durum"))

    def anahtar() -> str:
        return vt.ayar("claude_anahtari") or os.environ.get("ANTHROPIC_API_KEY", "")

    def gun() -> date:
        return bugun or (ORNEK_GUN if demo or vt.ayar("ornek") else date.today())

    def ornek_yukle(kim: str) -> None:
        vt.ayar_yaz("ornek", "1")
        ornek_doldur(vt.db)
        yol = ORNEKLER / "uretim-kayitlari.xlsx"
        depo.ekle(oku(yol.name, yol.read_bytes(), depo.prosedurler()).kayitlar, kim)

    if demo:
        vt.ayar_yaz("kurum", "Örnek Kuruyemiş")
        ornek_yukle("demo")

    app.jinja_env.globals.update(NEDEN=NEDEN_ADI, ARAC=ARAC_ADI, ISLEM=ISLEM_ADI, SUTUN=SUTUNLAR, ALAN=PROSEDUR_ALANI,
                                 serit=serit, cizelge=cizelge)
    app.jinja_env.filters["s"] = s
    app.jinja_env.filters["tarih"] = lambda t: date.fromisoformat(t).strftime("%d.%m.%Y") if t else ""
    app.jinja_env.filters["ay"] = lambda a: f"{AYLAR[int(a[5:7]) - 1]} {a[:4]}"

    @app.context_processor
    def ek() -> dict[str, Any]:
        return {"okuma": "Claude" if anahtar() else "hazır kurallar", "gun": gun().isoformat(),
                "ornek_var": bool(demo or vt.ayar("ornek"))}

    @app.after_request
    def basliklar(y: Response) -> Response:
        y.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "frame-ancestors 'none'; form-action 'self'")
        y.headers["X-Content-Type-Options"] = "nosniff"
        return y

    @app.errorhandler(KayitYok)
    def kayit_yok(_: KayitYok) -> Any:
        return hata(NotFound())

    @app.errorhandler(HTTPException)
    def hata(e: HTTPException) -> Any:
        if request.path.startswith("/api/"):
            return {"hata": e.name}, e.code
        metin = {403: "Bu işlem için yetkin yok.", 404: "Aradığın kayıt burada yok.",
                 413: "Dosya çok büyük, en çok 5 MB olabilir."}.get(e.code or 500, "Beklenmeyen bir sorun oluştu.")
        return render_template("hata.html", metin=metin), e.code

    @app.errorhandler(DepoHatasi)
    def islem_hatasi(e: DepoHatasi) -> Any:
        flash(f"{e}. Hiçbir kayıt değişmedi.", "hata")
        return redirect(request.referrer or "/")

    def indir(icerik: bytes, ad: str, tur: str = XLSX) -> Response:
        return Response(icerik, mimetype=tur, headers={"Content-Disposition": f"attachment; filename={ad}"})

    # --- Sayfalar ---

    @app.get("/")
    def bugun_sayfasi() -> str:
        i = isler(depo)
        acik = {(r["konu"], r["is_kodu"]): r for r in depo.gorevler()}
        hepsi = depo.listele()
        return render_template("bugun.html", isler=i, onaylar=depo.onaylar(), gorev=acik, toplam=len(hepsi),
                               uygun=sum(not x["acik"] for x in hepsi),
                               ipucu=bool(vt.ayar("ornek")) and any(x.konu == "URT-315" for x in i))

    @app.post("/ornek")
    def ornek() -> Any:
        ornek_yukle(g.kullanici["ad"])
        return redirect("/")

    @app.get("/ornek/duzeltilmis.xlsx")
    def ornek_duzeltilmis() -> Response:
        return indir((ORNEKLER / DUZELTILMIS).read_bytes(), DUZELTILMIS)

    @app.get("/sablon.xlsx")
    def sablon() -> Response:
        olcum = [["URT-1", dk, c] for dk, c in ((0, 40), (2, 80), (4, 120), (6, 144))]
        return indir(excel([ORNEK_SATIR], sicaklik=olcum), "uretim-sablonu.xlsx")

    @app.post("/yukle")
    def yukle() -> Any:
        toplam: dict[str, int] = {}
        for d in [d for d in request.files.getlist("dosya") if d.filename]:
            try:
                o: Okuma = oku(d.filename or "", d.read(), depo.prosedurler())
            except SatirHatasi as e:
                flash(str(e), "hata")
                continue
            for h in o.hatalar[:8]:
                flash(f"{d.filename}: {h}", "hata")
            for a, n in depo.ekle(o.kayitlar, g.kullanici["ad"]).items():
                toplam[a] = toplam.get(a, 0) + n
        parca = [f"{toplam[a]} {ad}" for a, ad in (("yeni", "yeni kayıt"), ("degisti", "kayıt düzeltildi"),
                                                  ("ayni", "kayıt zaten vardı")) if toplam.get(a)]
        if parca:
            flash(", ".join(parca) + ".", "iyi")
        return redirect("/")

    @app.get("/partiler")
    def partiler() -> str:
        return render_template("partiler.html", kayitlar=depo.listele())

    @app.get("/parti/<no>")
    def parti(no: str) -> str:
        x = depo.getir(no)
        return render_template("parti.html", x=x, k=x["k"], p=x["p"], isler=[i for i in isler(depo) if i.konu == no],
                               gecmis=depo.gecmis(no), siparisler=depo.siparisler(x["k"].ham_parti),
                               gorev={(r["konu"], r["is_kodu"]): r for r in depo.gorevler()})

    @app.post("/parti/<no>/kabul")
    def parti_kabul(no: str) -> Any:
        depo.kabul(no, request.form.get("neden", ""), g.kullanici["ad"])
        flash(f"{no} kabul edildi. Kayıt değişirse yeniden karşına çıkar.", "iyi")
        return redirect(url_for("parti", no=no))

    # --- Onay ve görev ---

    @app.post("/onay-iste")
    def onay_iste() -> Any:
        arac, girdi = request.form.get("arac", ""), json.loads(request.form.get("girdi", "{}"))
        if arac not in ISLEM_ADI:
            return hata(NotFound())
        depo.onay_iste(arac, girdi, g.kullanici["ad"])
        flash("İstek yöneticinin onayına düştü. Onaylanınca yapılır.", "iyi")
        return redirect("/")

    @app.post("/onay/<int:kimlik>")
    @yonetici_ister
    def onay(kimlik: int) -> Any:
        evet = request.form.get("karar") == "evet"
        konu = depo.karar(kimlik, evet, g.kullanici["ad"])
        flash(f"{konu}: {'onaylandı ve yapıldı' if evet else 'reddedildi, hiçbir şey değişmedi'}.", "iyi")
        return redirect("/")

    @app.post("/gorev")
    def gorev_ver() -> Any:
        f = request.form
        depo.gorev_ver(f.get("konu", ""), f.get("kod", ""), f.get("baslik", ""), f.get("sorumlu", ""),
                       int(f["gun"]) if f.get("gun", "").isdigit() else 1, gun(), g.kullanici["ad"])
        flash(f"Görev {f['sorumlu']} adına açıldı.", "iyi")
        return redirect("/")

    @app.get("/gorevler")
    def gorevler() -> str:
        return render_template("gorevler.html", acik=depo.gorevler(), biten=depo.gorevler(False))

    @app.post("/gorev/<int:kimlik>/bitti")
    def gorev_bitti(kimlik: int) -> Any:
        depo.gorev_bitir(kimlik, gun(), g.kullanici["ad"])
        return redirect(url_for("gorevler"))

    # --- Soru sor ---

    @app.route("/sor", methods=["GET", "POST"])
    def sor() -> Any:
        if request.method == "POST" and (soru := request.form.get("soru", "").strip()[:500]):
            def sonra(arac: str, girdi: dict[str, Any]) -> None:
                """Ajan veriyi kendisi değiştiremez, isteği onay listesine düşer."""
                depo.onay_iste(arac, girdi, f"{g.kullanici['ad']} (asistan)")

            if istemci or not anahtar():
                ajan = Ajan(vt.db, sonra, istemci or KuralModeli())
            else:
                import anthropic

                ajan = Ajan(vt.db, sonra, anthropic.Anthropic(api_key=anahtar()))
            try:
                y = ajan.sor(soru)
            except Exception as e:  # noqa: BLE001  ağ, kota ve anahtar hataları ayrı türlerde gelir
                flash(f"Claude'a ulaşılamadı: {e}", "hata")
            else:
                adimlar = json.dumps([[a, ok] for a, _, ok in y.adimlar])
                with vt.db as db:
                    db.execute("INSERT INTO sohbet (zaman, kim, soru, cevap, adimlar) VALUES (?,?,?,?,?)",
                               (_simdi(), g.kullanici["ad"], soru, y.metin, adimlar))
            return redirect(url_for("sor"))
        gecmis = [{**dict(r), "adimlar": json.loads(r["adimlar"])}
                  for r in vt.db.execute("SELECT * FROM sohbet ORDER BY id DESC LIMIT 20")]
        return render_template("sor.html", gecmis=gecmis, onaylar=depo.onaylar())

    # --- Rapor ---

    @app.get("/rapor")
    def rapor() -> str:
        aylar = depo.aylar()
        ay = request.args.get("ay", "")
        ay = ay if ay in aylar else (aylar[0] if aylar else gun().strftime("%Y-%m"))
        gorevler = depo.gorevler()
        return render_template("rapor.html", r=depo.rapor(ay), ay=ay, aylar=aylar, acik=len(isler(depo)),
                               geciken=sum(x["son_gun"] < gun().isoformat() for x in gorevler), gorevler=len(gorevler))

    @app.get("/rapor.xlsx")
    def rapor_excel() -> Response:
        satirlar = [[k.no, k.urun_kod, k.ham_parti, k.hat, date.fromisoformat(k.tarih), k.giren_kg, k.cikan_kg,
                     k.fire_kg, k.nem, k.dedektor, k.operator, k.fire_yuzde,
                     "; ".join(i.mesaj for i in x["sorunlar"]), x["kabul"]]
                    for x in depo.listele(request.args.get("ay", "")) for k in [x["k"]]]
        return indir(excel(satirlar, [*SUTUNLAR, "Fire %", "Sorunlar", "Kabul"], "Rapor"), "uretim-raporu.xlsx")

    # --- Prosedürler ve yönetim ---

    @app.route("/prosedurler", methods=["GET", "POST"])
    def prosedurler() -> Any:
        if request.method == "POST":
            if g.kullanici["rol"] != "yonetici":
                return render_template("hata.html", metin="Prosedürü yalnızca yönetici değiştirebilir."), 403
            f = request.form
            try:
                kod, ad = f.get("kod", "").strip().upper(), f.get("ad", "").strip()
                if not kod or not ad:
                    raise ValueError
                sayi = {a: float(f.get(a, "").replace(",", ".")) for a in [*PROSEDUR_ALANI, "guvenlik"]}
            except ValueError:
                flash("Kod, ad ve bütün sınırlar yazılmalı. Sınırlar sayı olmalı.", "hata")
            else:
                stok = sayi.pop("guvenlik")
                depo.prosedur_yaz(Prosedur(kod, ad, **sayi), stok, g.kullanici["ad"])
                flash(f"{ad} prosedürü kaydedildi. Bütün partiler yeni sınırlarla yeniden kontrol edildi.", "iyi")
            return redirect(url_for("prosedurler"))
        stoklar = {r["kod"]: r["guvenlik_stogu_kg"] for r in vt.db.execute("SELECT kod, guvenlik_stogu_kg FROM urun")}
        return render_template("prosedurler.html", prosedurler=depo.prosedurler(), stoklar=stoklar,
                               gecmis={k: depo.gecmis(k)[:3] for k in stoklar})

    @app.route("/yonetim", methods=["GET", "POST"])
    @yonetici_ister
    def yonetim() -> Any:
        if request.method == "POST":
            if ad := request.form.get("kurum", "").strip():
                vt.ayar_yaz("kurum", ad)
            if "anahtar" in request.form:
                vt.ayar_yaz("claude_anahtari", request.form["anahtar"].strip())
            if "baglanti" in request.form:
                vt.ayar_yaz("baglanti_anahtari", secrets.token_urlsafe(24))
            flash("Ayarlar kaydedildi.", "iyi")
            return redirect(url_for("yonetim"))
        kullanicilar = vt.db.execute("SELECT * FROM kullanici WHERE aktif = 1 ORDER BY ad").fetchall()
        return render_template("yonetim.html", anahtar=vt.ayar("claude_anahtari"), kullanicilar=kullanicilar,
                               baglanti=vt.ayar("baglanti_anahtari"), adres=request.host_url,
                               ortamdan=bool(os.environ.get("ANTHROPIC_API_KEY")))

    @app.get("/yedek.db")
    @yonetici_ister
    def yedek() -> Response:
        with tempfile.TemporaryDirectory() as t:
            vt.yedek(Path(t) / "yedek.db")
            return indir((Path(t) / "yedek.db").read_bytes(), "uretim-yedek.db", "application/octet-stream")

    # --- API: ERP, Power Automate ya da n8n buraya bağlanır ---

    def yetkili() -> bool:
        beklenen = vt.ayar("baglanti_anahtari")
        gelen = request.headers.get("Authorization", "").removeprefix("Bearer ")
        return bool(beklenen) and secrets.compare_digest(gelen.encode(), beklenen.encode())

    @app.post("/api/kayitlar")
    def api_kayitlar() -> Any:
        if not yetkili():
            return {"hata": "Bağlantı anahtarı yanlış ya da açılmamış"}, 401
        govde = request.get_json(silent=True)
        if not isinstance(govde, list):
            return {"hata": "Kayıt listesi bekleniyor"}, 400
        p, kayitlar, sonuc = depo.prosedurler(), [], []
        for ham in govde:
            try:
                olcum = [(float(d), float(c)) for d, c in ham.get("sicaklik") or []]
                k = kayit_cevir({a: d for a, d in ham.items() if a != "sicaklik"}, p, olcum)
            except (SatirHatasi, AttributeError, TypeError, ValueError) as e:
                sonuc.append({"no": ham.get("no") if isinstance(ham, dict) else None, "hata": str(e)})
                continue
            kayitlar.append(k)
            sonuc.append({"no": k.no, "sorunlar": [i.mesaj for i in kontrol(k, p[k.urun_kod])]})
        depo.ekle(kayitlar, "bağlantı")
        return sonuc, 422 if any("hata" in x for x in sonuc) else 201

    @app.get("/api/isler")
    def api_durum() -> Any:
        if not yetkili():
            return {"hata": "Bağlantı anahtarı yanlış ya da açılmamış"}, 401
        return [{"konu": i.konu, "baslik": i.baslik, "neden": i.neden, "birim": i.birim, "adimlar": i.adimlar}
                for i in isler(depo)]

    return app, vt

