# Faili Meçhul Geceler — Yayın ve Senaryo Kılavuzu

## Yayın Kimliği
- **Ad:** Faili Meçhul Geceler (`karanlik-dosya`)
- **Kategori:** True Crime (Türkçe)
- **Yayın Takvimi:** Haftada 2 gün — **Perşembe 21:00** ve **Pazar 21:00** (İstanbul saati / `Europe/Istanbul`)
- **Hedef Süre:** 15–22 dakika (~2.000–2.600 kelime)
- **Kalıcı RSS:** `https://2xdod.github.io/faili-mechul-geceler/karanlik-dosya.xml`

## İki Kişilik Program Formatı (Zorunlu — 9. Bölümden İtibaren)
- **Roller & Oran:**
  - **`Anlatıcı` (Erkek — `Charon`, ~%80):** Dosyayı kronolojik, kanıtlara sadık, karanlık ve sürükleyici bir belgesel anlatıcısı tonuyla anlatır.
  - **`Sunucu` (Kadın — `Kore`, ~%20):** Programı açar, dinleyicinin aklındaki kritik soruları tam dönüm noktalarında sorar (1–2 cümlelik ciddi, merak uyandıran sorular/tepkiler) ve bölümü kapatır. Asla geveze, aşırı neşeli veya sabah programı tonunda olmaz; True Crime atmosferinin ağırlığını korur.
- **Satır Formatı (ZORUNLU):**
  - Her konuşma paragrafı mutlaka `Sunucu:` veya `Anlatıcı:` önekiyle başlar ve aralarında tek boş satır bulunur.
  - Örnek:
    ```text
    Sunucu: Faili Meçhul Geceler'e hoş geldiniz. Karanlıkta kalmış gerçek dosyalar ve çözülemeyen gizemler ilginizi çekiyorsa, yeni bölümleri kaçırmamak için bizi Spotify'dan takip edebilirsiniz. Bu gece hangi dosyayı açıyoruz?

    Anlatıcı: Tarih, bir Aralık bin dokuz yüz kırk sekiz...
    ```
  - Her bölümde ortalama **8–12 doğal soru-cevap geçişi** olur; böylece seslendirme parçaları da doğal olarak `Sunucu:` geçişlerinden bölünür ve ses tonu baştan sona tutarlı kalır.

## Senaryo Kuralları (Zorunlu)
1. **Gerçek Araştırma:** Her bölüm öncesi mutlaka web aramasıyla doğrulanmış tarihler, isimler, adli bulgular ve teoriler toplanır. Uydurma isim, tarih veya istatistik asla yazılmaz.
2. **Tekrarsızlık:** Yeni konu seçmeden önce `episodes.json` içindeki tüm önceki bölümler kontrol edilir. `queue.json` içinde bekleyen konu varsa en eskisi alınır; yoksa yüksek merak uyandıran, gizem/bulmaca yönü güçlü gerçek bir faili meçhul vaka seçilir.
3. **Başlık Formatı:** `<Çarpıcı Gizem/Metafor>: <Vaka Adı>` (ör. *Tamam Shud: Somerton Sahilindeki Kimliksiz Adam*, *Kül Olmayan Gece: Sodder Çocukları*).
4. **Açılış & Spotify Takip Çağrısı (ZORUNLU):**
   - İlk replikte `Sunucu:` yayının adını ("Faili Meçhul Geceler") bir kez anar ve hemen doğal bir Spotify takip çağrısı yapar:
     > *"Karanlıkta kalmış gerçek dosyalar ve çözülemeyen gizemler ilginizi çekiyorsa, yeni bölümleri kaçırmamak için bizi Spotify'dan takip edebilirsiniz."*
5. **Sıfır Rakam Kuralı (ZORUNLU):**
   - Metinde **hiçbir rakam (`0-9`) bırakılmaz**. Tüm yıllar, tarihler, saatler ve sayılar Türkçe yazıyla yazılır (ör. `bin dokuz yüz kırk sekiz`, `altı buçuk`, `iki bin yirmi iki`, `yetmiş dört yıl`).
6. **Saf Seslendirme Formatı:**
   - `Sunucu:` ve `Anlatıcı:` önekleri dışında hiçbir sahne yönergesi, başlık, madde işareti, kalın/italik işareti veya `[müzik]` gibi not yer almaz.
7. **Kapanış:** `Anlatıcı:` gizemin neden hâlâ kapanmadığını vurgulayan vurucu bir son cümle kurar; `Sunucu:` kısa ve atmosferik bir veda ile bölümü kapatır (*"Faili Meçhul Geceler'de bu geceki dosyamızı burada kapatıyoruz..."*).

## Ses ve Teknik Standartlar
- **Model:** Gemini API TTS (`scripts/tts_gemini.py`, `gemini-3.8-flash-tts`, `language_code="tr-TR"`, yapılandırılmış `MultiSpeakerVoiceConfig` + `SpeechMetadata(speaker, style)`)
- **Sabit Sesler:** `Anlatıcı` = **`Charon`**, `Sunucu` = **`Kore`** (`--max-chars 1950 --workers 1`, geçişler otomatik olarak `Sunucu:` repliklerinden bölünür)
- **Mastering:** WAV başlık/C2PA metadata temizliği, parça bazlı RMS seviye eşitleme, 15–25 ms yumuşak fade, FFmpeg `highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=11`, 44.1 kHz, Mono, 128 kbps MP3, gömülü 3000×3000 kapak + ID3 etiketleri.
