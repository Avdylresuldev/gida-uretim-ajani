"""Tablolar ve örnek kayıtlar. Örnek firmalar, partiler ve sınırlar uydurmadır."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SEMA = """
CREATE TABLE IF NOT EXISTS urun (
  kod TEXT PRIMARY KEY, ad TEXT, guvenlik_stogu_kg REAL,
  sicak_alt REAL, sicak_ust REAL, sure_dk REAL, nem_ust REAL, fire_ust REAL, kg_maliyet REAL);
CREATE TABLE IF NOT EXISTS parti (
  no TEXT PRIMARY KEY, urun_kod TEXT REFERENCES urun, tedarikci TEXT, giris_tarihi TEXT, kalan_kg REAL,
  durum TEXT DEFAULT 'serbest');
CREATE TABLE IF NOT EXISTS siparis (
  no TEXT PRIMARY KEY, musteri TEXT, urun_kod TEXT REFERENCES urun, miktar_kg REAL, termin TEXT, durum TEXT);
CREATE TABLE IF NOT EXISTS siparis_parti (siparis_no TEXT REFERENCES siparis, parti_no TEXT REFERENCES parti, kg REAL);
CREATE TABLE IF NOT EXISTS kayit (
  id INTEGER PRIMARY KEY, no TEXT UNIQUE, urun_kod TEXT REFERENCES urun, ham_parti TEXT, hat TEXT, tarih TEXT,
  giren_kg REAL, cikan_kg REAL, fire_kg REAL, nem REAL, dedektor TEXT DEFAULT '', operator TEXT DEFAULT '',
  sicaklik TEXT DEFAULT '[]', durum TEXT DEFAULT 'serbest', kabul TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS satinalma_talebi (id INTEGER PRIMARY KEY, urun_kod TEXT, miktar_kg REAL, gerekce TEXT);
CREATE TABLE IF NOT EXISTS onay (
  id INTEGER PRIMARY KEY, arac TEXT, girdi TEXT, isteyen TEXT, zaman TEXT, karar TEXT DEFAULT '',
  veren TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS gorev (
  id INTEGER PRIMARY KEY, konu TEXT, is_kodu TEXT, baslik TEXT, sorumlu TEXT, son_gun TEXT, acan TEXT,
  bitti TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS gecmis (id INTEGER PRIMARY KEY, konu TEXT, zaman TEXT, kim TEXT, olay TEXT);
CREATE TABLE IF NOT EXISTS sohbet (id INTEGER PRIMARY KEY, zaman TEXT, kim TEXT, soru TEXT, cevap TEXT, adimlar TEXT);
CREATE TABLE IF NOT EXISTS denetim (
  id INTEGER PRIMARY KEY, zaman TEXT DEFAULT CURRENT_TIMESTAMP, arac TEXT, girdi TEXT, sonuc TEXT);
"""

# kod, ad, güvenlik stoğu, en az °C, en çok °C, aralıkta en az dakika, en çok nem %, en çok fire %, kg maliyeti TL
URUNLER = [
    ("BDM", "Badem içi", 2000, 135, 155, 14, 3.5, 5, 410),
    ("FST", "Antep fıstığı", 1500, 120, 140, 12, 4.0, 6, 890),
    ("FND", "Fındık içi", 1000, 130, 150, 12, 3.0, 5, 460),
]
PARTILER = [
    ("PRT-101", "BDM", "Ege Tarım", "2026-12-01", 900, "serbest"),
    ("PRT-102", "BDM", "Toros Kuruyemiş", "2026-12-08", 650, "serbest"),
    ("PRT-103", "FST", "Güney Fıstık", "2026-12-05", 2100, "serbest"),
    ("PRT-104", "FST", "Güney Fıstık", "2026-12-12", 800, "serbest"),
    ("PRT-105", "FND", "Karadeniz Fındık", "2026-12-10", 1700, "serbest"),
]
SIPARISLER = [
    ("SIP-2001", "Örnek Market", "FST", 500, "2026-12-29", "hazırlanıyor"),
    ("SIP-2002", "Deneme Gıda", "FST", 300, "2026-12-24", "sevk edildi"),
    ("SIP-2003", "Örnek Market", "BDM", 1800, "2027-01-04", "bekliyor"),
]
SIPARIS_PARTI = [("SIP-2001", "PRT-103", 200), ("SIP-2001", "PRT-104", 300), ("SIP-2002", "PRT-104", 300)]


def ornek_doldur(db: sqlite3.Connection) -> None:
    with db:
        db.executemany("INSERT OR IGNORE INTO urun VALUES (?,?,?,?,?,?,?,?,?)", URUNLER)
        db.executemany("INSERT OR IGNORE INTO parti VALUES (?,?,?,?,?,?)", PARTILER)
        db.executemany("INSERT OR IGNORE INTO siparis VALUES (?,?,?,?,?,?)", SIPARISLER)
        if not db.execute("SELECT 1 FROM siparis_parti").fetchone():
            db.executemany("INSERT INTO siparis_parti VALUES (?,?,?)", SIPARIS_PARTI)


def baglan(yol: str | Path = ":memory:") -> sqlite3.Connection:
    """Komut satırı ve MCP için örnek kayıtlı veritabanı."""
    from .aktar import oku
    from .depo import kayit_yaz

    db = sqlite3.connect(yol)
    db.row_factory = sqlite3.Row
    db.executescript(SEMA)
    if not db.execute("SELECT 1 FROM urun").fetchone():
        ornek_doldur(db)
        ornek = Path(__file__).parent.parent / "ornekler" / "uretim-kayitlari.xlsx"
        for k in oku(ornek.name, ornek.read_bytes(), {u[0] for u in URUNLER}).kayitlar:
            kayit_yaz(db, k)
        db.commit()
    return db
