# Gıda Üretim Ajanı

Fabrikadaki stok, sipariş, parti ve fire sorularını cevaplayan; gerektiğinde satın alma talebi açan ya da partiyi bloke eden bir yapay zeka ajanı. Veriyi değiştiren her adımda insandan onay ister.

*A tool-using agent for a food plant: checks stock, traces lots, reports waste, and asks a person before any write action. Read-only tools are also exposed over MCP.*

![Demo çıktısı](docs/demo.png)

## Çalıştır

```bash
pip install -r requirements.txt
python -m gida_ajani --demo                      # anahtar gerekmez
python -m gida_ajani "Badem stoğu yetiyor mu?"   # tek soru
python -m gida_ajani.mcp_sunucu                  # araçları MCP ile aç
```

Demo, Claude yerine kural tabanlı bir taklitle çalışır; ajan döngüsü ve onay akışı aynıdır. `ANTHROPIC_API_KEY` tanımlıysa tek soruda gerçek model kullanılır.

## Nasıl çalışır

```mermaid
flowchart LR
  A[Soru] --> B[Model]
  B -- araç ister --> C{Yazan<br>araç mı?}
  C -- hayır --> D[Çalıştır]
  C -- evet --> E{İnsan<br>onayı}
  E -- evet --> D
  E -- hayır --> F[Reddedildi bilgisi]
  D --> G[Denetim kaydı] --> B
  F --> G
  B -- bitti --> H[Cevap]
```

## Tasarım kararları

- **Onay prompt'ta değil kodda.** Model ikna edilse bile onayı atlayamaz, çünkü yazan araç onay işlevi "evet" demeden çalışmaz.
- **Model SQL yazmaz.** Yalnızca girdisi tanımlı araçları çağırır; fazladan alan ya da eksi miktar reddedilir ve nedeni modele söylenir.
- **Döngü sınırlı.** En fazla altı adım. Aynı yazma işlemi bir konuşmada ikinci kez denenmez, reddedilen işlem tekrar sorulmaz.
- **Her çağrı kayıtlı.** Başarısız olanlar da denetim tablosuna yazılır.
- **MCP'de yalnızca okuma.** Onay ekranı bu projede olduğu için yazan araçlar dışarı açılmaz.

## Sınırlar

- Veritabanı küçük ve uydurma. Gerçek ERP bağlantısı yok; `araclar.py` içindeki işlevler o noktada değişir.
- Ajan döngüsü sahte istemciyle test edildi, gerçek modelle başarı oranı ölçülmedi.
- Konuşma geçmişi tutulmaz, her soru baştan başlar.

## Test

```bash
pip install pytest && pytest
```

Testler onayın atlanamadığını, sonsuz döngünün durduğunu, bilinmeyen araç ve hatalı girdinin yakalandığını ve MCP sunucusunun yalnızca okuyan araçları açtığını kontrol eder.
