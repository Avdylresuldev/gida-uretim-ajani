"""Aynı araçları MCP üzerinden açar: python -m gida_ajani.mcp_sunucu

Yalnızca OKUYAN araçlar açılır. Yazan araçların onayı bu projenin kendi
arayüzünde alındığı için dışarıya verilmez.
"""

from __future__ import annotations

import os

from mcp.server.mcpserver import MCPServer

from .araclar import calistir
from .veritabani import baglan


def sunucu_kur(yol: str = ":memory:") -> MCPServer:
    db = baglan(yol)
    sunucu = MCPServer("gida-uretim")

    def oku(ad: str, **girdi: str) -> str:
        sonuc, hata = calistir(db, ad, girdi, onay=lambda *_: False)
        return f"HATA: {sonuc}" if hata else sonuc

    @sunucu.tool()
    async def stok_sorgula(urun_kod: str) -> str:
        """Ürünün serbest stoğu ve eksiği. Kodlar: BDM, FST, FND."""
        return oku("stok_sorgula", urun_kod=urun_kod)

    @sunucu.tool()
    async def siparis_durumu(siparis_no: str) -> str:
        """Siparişin durumu ve termini. Örnek: SIP-2001"""
        return oku("siparis_durumu", siparis_no=siparis_no)

    @sunucu.tool()
    async def parti_izle(parti_no: str) -> str:
        """Partinin tedarikçisi ve girdiği siparişler. Örnek: PRT-104"""
        return oku("parti_izle", parti_no=parti_no)

    @sunucu.tool()
    async def fire_raporu() -> str:
        """Üretim hatlarının fire yüzdesi."""
        return oku("fire_raporu")

    return sunucu


if __name__ == "__main__":
    sunucu_kur(os.environ.get("GIDA_DB", ":memory:")).run("stdio")
