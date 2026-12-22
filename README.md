<p align="center"><img src="assets/icon.png" width="128" alt=""></p>

# videmere

**Önemli olana yer aç.**

Videmere, Windows için bir video küçültme uygulaması. Videoları ya da klasörleri pencereye bırakırsınız; her videonun küçültülmüş bir kopyası ayrı bir klasöre kaydedilir. Orijinal dosyalar değişmez.

Videmere videonun durağan mı (ders, sunum, ekran paylaşımı) yoksa hareketli mi (telefon, kamera, oyun) olduğunu kendisi anlar ve ona göre sıkıştırır. Ölçümlerde 305 MB'lık bir ekran kaydı 6,4 MB'a, 436 MB'lık bir telefon videosu 51 MB'a indi.

![Videmere penceresi](assets/screenshot.png)

## İndirme ve kullanım

1. [Sürümler](../../releases/latest) sayfasından zip dosyasını indirin.
2. Zip'i kalıcı bir klasöre çıkarın ve `Videmere.exe`'yi açın. Kurulum gerekmez; kaldırmak için klasörü silmeniz yeterli.
3. Biçimi seçin, videoları ya da klasörleri pencereye bırakın.

Program imzalı olmadığı için ilk açılışta "Windows bilgisayarınızı korudu" uyarısı çıkabilir. **Ek bilgi → Yine de çalıştır** ile açılır.

**Ayarlar** menüsünden Videmere'yi sağ tık **Gönder** menüsüne ekleyebilir ya da masaüstüne kısayol koyabilirsiniz.

## Biçimler

| | Kalite | Boyut | Uyumluluk |
|---|---|---|---|
| Ne için | Çoğu video | Arşiv ve paylaşım | WhatsApp, eski cihazlar |
| Görüntü | Neredeyse hiç değişmez | Biraz yumuşar; saniyede 60 karelik videolar 30'a iner | 720p'ye iner |
| Biçim | AV1 + Opus | AV1 + Opus | H.264 + AAC |
| Nerede oynar | Windows 11, güncel tarayıcılar, VLC, son yılların telefonları | Aynı | Her yerde |

Boyut biçiminde çıkan dosya, Kalite'nin çıkardığının yaklaşık yarısı ile üçte ikisi kadardır.

Windows 10'da AV1 videolar için Microsoft Store'daki ücretsiz "AV1 Video Extension" gerekir. Uyumluluk biçiminde 64 MB'tan büyük bir sonuç çıkarsa listede uyarı görünür; WhatsApp böyle dosyaları ancak "Belge" olarak gönderir. Ayarların ayrıntısı [`videmere/media.py`](videmere/media.py) dosyasının başındadır.

## Nasıl çalışır?

- Klasör verirseniz yanında `Klasör (videmere)` adında bir kopyası açılır: klasör yapısı, fotoğraflar ve diğer dosyalar korunur, videolar küçülür. Tek tek verilen videolar yanlarındaki `videmere` klasörüne gider.
- Orijinaller değişmez, dosya tarihleri korunur. Videolar bilgisayarınızdan çıkmaz.
- Aynı klasörü yeniden verirseniz yalnızca yeni videolar işlenir.
- İşlem yarıda kalırsa bozuk dosya bırakmaz. Küçültemediği videoyu olduğu gibi kopyalar.
- Düşük öncelikte çalışır; bu sırada bilgisayar uykuya geçmez.
- Yeni sürüm çıkınca pencerede haber verir.

Desteklenen dosyalar: mp4, mov, mkv, webm, avi, wmv, flv, m4v, ts, mts, m2ts, 3gp, mpg.

## HandBrake ile karşılaştırma

İki gerçek video HandBrake'in iki ayarıyla ve Videmere'nin "Kalite" biçimiyle küçültüldü.

**Ekran kaydı:** 6 dk 56 sn, 720p, 305 MB

| | HandBrake (Varsayılan) | HandBrake (Özelleştirilmiş) | Videmere (Kalite) |
|---|---|---|---|
| Boyut | 13,5 MB | 11,5 MB | 6,4 MB |
| Kalite (VMAF) | 96,7 | 94,6 | 96,5 |
| İşlem süresi | 33 sn | 34 sn | 43 sn |

**Telefon videosu:** 4 dk 37 sn, 1080p, 436 MB

| | HandBrake (Varsayılan) | HandBrake (Özelleştirilmiş) | Videmere (Kalite) |
|---|---|---|---|
| Boyut | 137,6 MB | 26,7 MB | 51,2 MB |
| Kalite (VMAF) | 88,6 | 76,7 | 95,2 |
| İşlem süresi | 2 dk 5 sn | 1 dk 37 sn | 1 dk 49 sn |

- **VMAF:** Netflix'in geliştirdiği, görüntü kalitesini insan gözüne yakın biçimde ölçen bir puan. 100 orijinalle aynı demektir; 95 ve üstünde çoğu izleyici farkı görmez.
- **HandBrake (Varsayılan):** HandBrake'in hazır "Fast 1080p30" ayarı (x264, RF 22).
- **HandBrake (Özelleştirilmiş):** Boyutu düşürmek için elle kurulmuş ayar (x264, RF 30, en çok 720p, AAC 160 kbps).
- Ölçüm bilgisayarı AMD Ryzen 5 5600. Sonuçlar videonun içeriğine göre değişir.

## Kaynaktan derleme

Python 3.15 ve `libsvtav1`, `libopus`, `libx264` içeren bir ffmpeg gerekir ([gyan.dev](https://www.gyan.dev/ffmpeg/builds/) "full" sürümü). `pip install -r requirements-dev.txt` ile bağımlılıkları kurup `.\build.ps1` ile `dist\` altına zip oluşturun.

Videmere adını İngiltere'nin göller bölgesindeki Windermere'den alır.

## Lisans

[GPL-3.0](LICENSE). Video işleme için [FFmpeg](https://ffmpeg.org) kullanılır. Başlıktaki yazı tipi Igino Marini'nin IM Fell DW Pica'sıdır ([SIL Open Font License](assets/fonts/OFL.txt)).
