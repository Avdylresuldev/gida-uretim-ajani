"""Küçük bir üretim veritabanı. Bütün kayıtlar uydurmadır."""

from __future__ import annotations

import sqlite3

SEMA = """
CREATE TABLE urun (kod TEXT PRIMARY KEY, ad TEXT, guvenlik_stogu_kg REAL);
CREATE TABLE parti (no TEXT PRIMARY KEY, urun_kod TEXT REFERENCES urun, tedarikci TEXT,
                    giris_tarihi TEXT, kalan_kg REAL, durum TEXT DEFAULT 'serbest');
CREATE TABLE siparis (no TEXT PRIMARY KEY, musteri TEXT, urun_kod TEXT REFERENCES urun,
                      miktar_kg REAL, termin TEXT, durum TEXT);
CREATE TABLE siparis_parti (siparis_no TEXT REFERENCES siparis, parti_no TEXT REFERENCES parti, kg REAL);
CREATE TABLE uretim (tarih TEXT, hat TEXT, giren_kg REAL, cikan_kg REAL);
CREATE TABLE satinalma_talebi (id INTEGER PRIMARY KEY, urun_kod TEXT, miktar_kg REAL, gerekce TEXT);
CREATE TABLE denetim (id INTEGER PRIMARY KEY, zaman TEXT DEFAULT CURRENT_TIMESTAMP,
                      arac TEXT, girdi TEXT, sonuc TEXT);
"""

URUNLER = [("BDM", "Badem içi", 2000), ("FST", "Antep fıstığı", 1500), ("FND", "Fındık içi", 1000)]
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
URETIM = [
    ("2026-12-21", "Kavurma-1", 1000, 962), ("2026-12-21", "Kavurma-2", 1000, 958),
    ("2026-12-22", "Kavurma-1", 1100, 1060), ("2026-12-22", "Kavurma-2", 1050, 945),
    ("2026-12-23", "Kavurma-1", 980, 943), ("2026-12-23", "Kavurma-2", 1020, 912),
]


def baglan(yol: str = ":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(yol)
    db.row_factory = sqlite3.Row
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'urun'").fetchone():
        db.executescript(SEMA)
        db.executemany("INSERT INTO urun VALUES (?,?,?)", URUNLER)
        db.executemany("INSERT INTO parti VALUES (?,?,?,?,?,?)", PARTILER)
        db.executemany("INSERT INTO siparis VALUES (?,?,?,?,?,?)", SIPARISLER)
        db.executemany("INSERT INTO siparis_parti VALUES (?,?,?)", SIPARIS_PARTI)
        db.executemany("INSERT INTO uretim VALUES (?,?,?,?)", URETIM)
        db.commit()
    return db
