# Üretim Asistanı

https://github.com/user-attachments/assets/1362b70a-7f52-46b7-9d06-73d8271c8b46

2 dakikalık Türkçe tanıtım. **Video sessiz başlar, sesi hoparlör simgesinden aç.** Konuşan ses bilgisayarla üretildi, videodaki firmalar, kişiler ve kayıtlar uydurma. Video açılmazsa [buradan indir](https://github.com/Avdylresuldev/gida-uretim-ajani/raw/main/docs/tanitim.mp4).

Gıda fabrikasının üretim kayıtlarını prosedürle karşılaştırır. **Sınırı aşan partiyi bulur, yanlış yeri fırın şeridinde ya da formda kırmızıyla gösterir, kimin ne yapacağını söyler.** Görev verir, onay ister, aylık raporu çıkarır.

*Checks every production lot of a food plant against the procedure: roasting curve, moisture, metal detector, mass balance, waste. It marks the problem on the record itself, says what to do next, assigns the task and asks a person before anything changes. Runs on your own computer.*

![Ana sayfa](docs/bugun.png)

## Hemen dene

**Windows, hiçbir şey kurmadan:**

1. [UretimAsistani.exe dosyasını indir](https://github.com/Avdylresuldev/gida-uretim-ajani/releases/latest/download/UretimAsistani.exe).
2. Çift tıkla. Windows uyarı verirse **Ek bilgi**, sonra **Yine de çalıştır** de. Uyarı, dosyanın ücretli bir imzası olmadığı için çıkar.
3. Siyah pencerede **1** yazıp Enter'a bas. Tarayıcı kendiliğinden açılır.

**Mac ve Linux** (Python 3.11 ya da yenisi gerekir):

```bash
git clone https://github.com/Avdylresuldev/gida-uretim-ajani
cd gida-uretim-ajani
./baslat.sh --demo
```

Windows'ta kaynak koddan çalıştırmak istersen `baslat.bat` dosyasına çift tıkla.

## İki dakikalık örnek

1. Ana sayfada en üstte **Metal dedektörden geçmemiş ürün var** yazıyor. Formdaki "kaldı" kırmızıyla işaretli, aynı ham maddenin girdiği siparişler de altında.
2. **Partiyi durdur** de. İstek sarı kutuya düşer, **Onayla** deyince parti kapanır. Onaysız hiçbir şey değişmez.
3. **Kavurma sıcaklığı sınırı aşmış** işini aç. Fırının şeridinde 155 derecenin aşıldığı yer çizili.
4. Üstteki satırdan düzeltilmiş Excel'i indir ve kutuya bırak. **Giren ve çıkan ürün tutmuyor** işi kendiliğinden kapanır.
5. **Sor** sayfasında "Badem stoğu yetiyor mu? Yetmiyorsa talep aç." örneğine tıkla.
6. **Rapor** sayfasında fireyi, maliyetini ve en sık sorunları gör.

| Sıcaklık şeridi | Aylık rapor |
| --- | --- |
| ![Parti](docs/parti.png) | ![Rapor](docs/rapor.png) |

## Kendi fabrikanda kullan

1. Programı aç, **2** yaz. Fabrika adını, kullanıcı adını ve parolanı gir.
2. **Prosedürler** sayfasına ürünlerini ve kendi sınırlarını yaz: sıcaklık, süre, nem, fire.
3. Boş Excel şablonunu indir, üretim kayıtlarını yaz ve ana sayfadaki kutuya bırak. Yanlış satır diğerlerini durdurmaz, hangi satırda ne olduğu yazar.
4. Ekip arkadaşlarına **Yönetim** sayfasından hesap aç. Prosedürü ve onayları yalnızca yönetici değiştirir.

**ERP'ye bağlamak için** Yönetim sayfasından bağlantı anahtarı oluştur. Logo gibi bir ERP, Power Automate ya da n8n kaydı `POST /api/kayitlar` ile gönderir, açık işleri `GET /api/isler` ile okur. Hazır Logo eklentisi yoktur, bağlantı bu iki adresle kurulur.

**Ofisteki herkes için** bir sunucuya Docker ile kurulur:

```bash
docker compose up -d
docker compose logs      # ilk kurulum adresi ve kodu burada yazar
```

Program yalnızca o makineden açılır. Ağa açarken önüne https sağlayan nginx ya da Caddy koy, ayarları `.env.example` dosyasında. Parolanı unutursan: `python -m gida_ajani parola KULLANICI`.

## Neleri yakalar

| Sorun | Söylediği |
| --- | --- |
| Ürün metal dedektörden geçmemiş | Hemen durdur, hangi siparişlere bakılacağı |
| Kavurma kısa ya da fazla sıcak | Şeritte tam yeri, kaliteye ya da bakıma hazır mesaj |
| Nem sınırın üstünde | Yeniden kurut, bir daha ölç |
| Giren ve çıkan ürün tutmuyor | Kaç kilo kayıp, hangi fişlere bakılacağı |
| Fire yüksek | Sınırın üstündeki kısmın kaç lira ettiği |
| Formda boş yer var | Kime tamamlatılacağı |
| Stok siparişe yetmiyor | Kaç kilo eksik, tek tuşla satın alma talebi |

## Nasıl çalışır

```mermaid
flowchart LR
  A[Excel ya da ERP] --> B{Prosedürle<br>karşılaştır}
  B -- uygun --> C[Rapor]
  B -- sorun var --> D[Yerini göster,<br>ne yapılacağını söyle]
  D --> E[Görev]
  D --> F{Yönetici<br>onayı} -- evet --> G[Durdur ya da<br>talep aç]
  H[Soru] --> I[Asistan] --> F
```

| Dosya | Görevi |
| --- | --- |
| `kontrol.py` | Kaydı sınırlarla karşılaştırır, dil modeli kullanmaz |
| `rehber.py` | Her sorunu yapılacak işe ve hazır mesaja çevirir |
| `ajan.py`, `araclar.py` | Soruyu cevaplayan asistan ve kullanabildiği altı araç |
| `depo.py`, `veritabani.py` | Kayıtlar, onaylar, görevler, rapor |
| `aktar.py` | Excel |
| `mcp_sunucu.py` | Okuyan araçları MCP ile dışarı açar |
| `hesap.py`, `calistir.py` | Kurulum, giriş, başlatma |

**Kararlar ve nedenleri**

- **Gıda güvenliği kontrolünü model yapmaz.** Aynı kayıt her zaman aynı sonucu verir, denetimde nedeni gösterilebilir.
- **Onay prompt'ta değil kodda.** Asistan ikna edilse bile veriyi değiştiremez, isteği yöneticinin önüne düşer.
- **Model SQL yazmaz.** Yalnızca girdisi tanımlı araçları çağırır, her çağrı denetim tablosuna yazılır.
- **Metal dedektörden geçmeyen parti kabul edilemez.** Diğer sorunlar nedeni yazılarak kabul edilir, bu edilmez.
- **MCP'de yalnızca okuma.** Yazan araçlar dışarı açılmaz.

## Ölçüm

`python degerlendir.py` 600 uygun yapay kayda bilerek hata koyar:

| Konan hata | Yakalanan |
| --- | --- |
| Metal dedektör, sıcaklık aşımı, kısa kavurma, nem, fire, boş yer | her biri 600/600 |
| Yüzde 2'den çok ürün kayıp | 600/600 |
| **Yüzde 1'den az ürün kayıp** | **0/600** |
| Uygun kayıtta boş alarm | 0/600 |

Yüzde 1'in altındaki kayıp tartı farkı sayılır ve bilerek geçilir. Kurallar kesin olduğu için diğer sonuçlar beklenen sonuçtur; asıl iş kaydın doğru girilmesidir.

## Güvenlik ve KVKK

- Kayıtlar senin bilgisayarında durur. Anahtar girmezsen hiçbir şey dışarı çıkmaz.
- Claude anahtarı girersen **Sor** sayfasına yazdığın soru ile cevabı için gereken stok, sipariş ve müşteri adları Anthropic'e gider. Burada maskeleme yoktur, soruya kişisel bilgi yazma.
- Herkes kendi hesabıyla girer. Kimin neyi durdurduğu, kabul ettiği ve değiştirdiği kayıtlıdır.

## Sınırlar

- Örnek fabrika, partiler ve **prosedür sınırları uydurma**. Kendi onaylı prosedürünü yazmadan kullanma.
- Asistan sahte cevaplarla test edildi, gerçek modelle başarı oranı ölçülmedi.
- Sıcaklık fırından canlı okunmaz, Excel ya da bağlantı ile gelir.
- Resmî HACCP ya da ISO kaydı yerine geçmez.

## Geliştirme

```bash
pip install -r requirements-gelistirme.txt
pytest
python -m gida_ajani.komut --demo      # asistanı komut satırında dene
```

Yazı tipi: Fira Sans (SIL Open Font License).
