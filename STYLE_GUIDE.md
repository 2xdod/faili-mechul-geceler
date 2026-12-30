# Faili Meçhul Geceler — Yayın ve Senaryo Kılavuzu

## Yayın Kimliği
- **Ad:** Faili Meçhul Geceler (`karanlik-dosya`)
- **Kategori:** True Crime (Türkçe)
- **Yayın Takvimi:** Haftada 2 gün — **Çarşamba 21:00** ve **Pazar 21:00** (İstanbul saati / `Europe/Istanbul`)
- **Hedef Süre:** 15–22 dakika (~2.000–3.000 kelime)
- **Kalıcı RSS:** `https://2xdod.github.io/faili-mechul-geceler/karanlik-dosya.xml`

## Senaryo Kuralları (Zorunlu)
1. **Gerçek Araştırma:** Her bölüm öncesi mutlaka web aramasıyla doğrulanmış tarihler, isimler, adli bulgular ve teoriler toplanır. Uydurma isim, tarih veya istatistik asla yazılmaz.
2. **Tekrarsızlık:** Yeni konu seçmeden önce `episodes.json` içindeki tüm önceki bölümler kontrol edilir. `queue.json` içinde bekleyen konu varsa en eskisi alınır; yoksa yüksek merak uyandıran, gizem/bulmaca yönü güçlü gerçek bir faili meçhul vaka seçilir.
3. **Başlık Formatı:** `<Çarpıcı Gizem/Metafor>: <Vaka Adı>` (ör. *Tamam Shud: Somerton Sahilindeki Kimliksiz Adam*, *Var Olmayan Adres: Julia Wallace Cinayeti*).
4. **Açılış & Spotify Takip Çağrısı (ZORUNLU):**
   - İlk paragrafta yayının adı ("Faili Meçhul Geceler") bir kez anılır.
   - Hemen başında doğal ve atmosferi bozmayan bir Spotify takip çağrısı yer alır:
     > *"Karanlıkta kalmış gerçek dosyalar ve çözülemeyen gizemler ilginizi çekiyorsa, yeni bölümleri kaçırmamak için bizi Spotify'dan takip edebilirsiniz."*
5. **Sıfır Rakam Kuralı (ZORUNLU — Trendyol-TTS İçin):**
   - Metinde **hiçbir rakam (`0-9`) bırakılmaz**. Tüm yıllar, tarihler, saatler ve sayılar Türkçe yazıyla yazılır (ör. `bin dokuz yüz kırk sekiz`, `altı buçuk`, `iki bin yirmi iki`, `yetmiş dört yıl`).
6. **Saf Seslendirme Formatı:**
   - Sahne yönergesi, başlık, madde işareti, kalın/italik işaretleri veya `[müzik]` gibi notlar kesinlikle yoktur.
   - Yalnızca yüksek sesle okunacak akıcı paragraflar, aralarında tek boş satır.
7. **Kapanış:** Gizemin neden hâlâ kapanmadığını vurgulayan vurucu bir son cümle ve kısa veda (*"Faili Meçhul Geceler'de bu geceki dosyamızı burada kapatıyoruz..."*).

## Ses ve Teknik Standartlar
- **Model:** `Trendyol/Trendyol-TTS` (`voxcpm==2.0.3`, `normalize=False`)
- **Sabit Anlatıcı Sesi:** `voice_samples/anchor.wav` + `voice_samples/anchor.txt` (03 — gizemli hikâyeci tonu)
- **Mastering:** FFmpeg `highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=11`, 44.1 kHz, Mono, 128 kbps MP3, gömülü 3000×3000 kapak + ID3 etiketleri.
