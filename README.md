<p align="center"><img src="assets/icon.png" width="128" alt=""></p>

# videmere

**Önemli olana yer aç.**

Videmere, Windows için bir video küçültme uygulaması. Videoları ya da klasörleri pencereye bırakırsınız; her videonun küçültülmüş bir kopyası ayrı bir klasöre kaydedilir. Orijinal dosyalar değişmez.

Ayar seçmeniz gerekmez. Videmere videonun ekran kaydı mı yoksa telefon ya da kamera görüntüsü mü olduğunu kendisi anlar ve ona göre sıkıştırır. Ölçümlerde 305 MB'lık bir ekran kaydı 6,4 MB'a, 436 MB'lık bir telefon videosu 51 MB'a indi.

![Videmere penceresi](assets/screenshot.png)

## İki biçim

- **En küçük boyut:** Dosyalar en çok küçülür (AV1). Windows 11, güncel tarayıcılar, VLC ve son yıllardaki telefonlar bu videoları oynatır. Windows 10'da Microsoft Store'daki ücretsiz "AV1 Video Extension" gerekir. WhatsApp ve bazı eski cihazlar açamaz.
- **WhatsApp uyumlu:** Videolar WhatsApp dahil her yerde oynar (H.264). Dosyalar biraz daha büyük olur. WhatsApp videoları en çok 720p gönderdiği için çözünürlük de 720p'ye iner. 64 MB'tan büyük bir sonuç çıkarsa listede uyarı görünür: WhatsApp böyle dosyaları video olarak göndermeyebilir, "Belge" olarak göndermek gerekir.

## Kurulum ve kullanım

1. [Sürümler](../../releases/latest) sayfasından zip dosyasını indirin.
2. Zip'i kalıcı bir klasöre çıkarın, örneğin `Belgeler`, ve `Videmere.exe`'yi açın.
3. Biçimi seçin, videoları ya da klasörleri pencereye bırakın.

Kurulum gerekmez. Kaldırmak için klasörü silmeniz yeterli. Videolar hiçbir yere gönderilmez, her şey bilgisayarınızda olur.

Program imzalı olmadığı için ilk açılışta "Windows bilgisayarınızı korudu" uyarısı çıkabilir. **Ek bilgi → Yine de çalıştır** ile açılır.

**Ayarlar** menüsünden Videmere'yi sağ tık **Gönder** menüsüne ekleyebilir ya da masaüstüne kısayol koyabilirsiniz. Kısayolun üzerine video bırakmak da olur.

## Nasıl çalışır?

- **Kopyalar ayrı klasöre gider.** Bir klasör verirseniz yanında `Klasör (Küçültülmüş)` adında yeni bir klasör açılır; klasör yapısı, fotoğraflar ve diğer dosyalar da oraya kopyalanır. Tek tek verilen videolar yanlarındaki `Küçültülmüş` klasörüne gider. WhatsApp biçiminde bu klasörlerin adı `WhatsApp için` olur.
- **Dosya tarihleri korunur.**
- **Yapılmış olanı atlar.** Aynı klasörü yeniden verirseniz yalnızca yeni videolar işlenir.
- **Yarım dosya bırakmaz.** İşlem durdurulursa ya da bilgisayar kapanırsa bozuk bir çıktı kalmaz.
- **Küçültemiyorsa dokunmaz.** Sonuç orijinalden büyük çıkarsa orijinal olduğu gibi kopyalanır. WhatsApp biçiminde bu yalnızca orijinal zaten WhatsApp'a uygunsa yapılır.
- **Bilgisayarı yormaz.** Düşük öncelikte çalışır; bu sırada bilgisayar uykuya geçmez.
- **Yeni sürümü haber verir.** Açılışta GitHub'a en son sürümü sorar, yeni sürüm varsa pencerede bir bağlantı gösterir. Hiçbir bilgi gönderilmez.

Desteklenen dosyalar: mp4, mov, mkv, webm, avi, wmv, flv, m4v, ts, mts, m2ts, 3gp, mpg.

## HandBrake ile karşılaştırma

İki gerçek video HandBrake'in iki ayarıyla ve Videmere'nin "En küçük boyut" biçimiyle küçültüldü.

**Ekran kaydı:** 6 dk 56 sn, 720p, 305 MB

| | HandBrake varsayılan | HandBrake küçük dosya | Videmere |
|---|---|---|---|
| Boyut | 13,5 MB | 11,5 MB | 6,4 MB |
| Kalite (VMAF) | 96,7 | 94,6 | 96,5 |
| İşlem süresi | 33 sn | 34 sn | 43 sn |

**Telefon videosu:** 4 dk 37 sn, 1080p, 436 MB

| | HandBrake varsayılan | HandBrake küçük dosya | Videmere |
|---|---|---|---|
| Boyut | 137,6 MB | 26,7 MB | 51,2 MB |
| Kalite (VMAF) | 88,6 | 76,7 | 95,2 |
| İşlem süresi | 2 dk 5 sn | 1 dk 37 sn | 1 dk 49 sn |

- **VMAF:** Netflix'in geliştirdiği, görüntü kalitesini insan gözüne yakın biçimde ölçen bir puan. 100 orijinalle aynı demektir; 95 ve üstünde çoğu izleyici farkı görmez.
- **HandBrake varsayılan:** HandBrake'in hazır "Fast 1080p30" ayarı (x264, RF 22).
- **HandBrake küçük dosya:** Boyutu düşürmek için elle kurulmuş ayar (x264, RF 30, en çok 720p, AAC 160 kbps).
- Ölçüm bilgisayarı AMD Ryzen 5 5600. Sonuçlar videonun içeriğine göre değişir.

## Teknik ayrıntılar

| | En küçük boyut | WhatsApp uyumlu |
|---|---|---|
| Görüntü | SVT-AV1, 10 bit | x264 (H.264 High), 8 bit |
| Kalite (CRF) | Ekran kaydı 48, kamera 40 | Ekran kaydı 26, kamera 23 |
| Kısa kenar en çok | Ekran kaydı 720, kamera 1080 piksel | 720 piksel |
| Kare hızı en çok | 60 fps | 30 fps |
| Ses | Opus 48 kbps, stereo | AAC 128 kbps, stereo |

İçerik tespiti: videonun üç yerinden kısa parçalar alınır; kareler arasındaki değişim çok azsa ekran kaydı sayılır. Ayarlar [`videmere/media.py`](videmere/media.py) dosyasının başındadır.

## Geliştirme

Python 3.12 ya da üstü ve `libsvtav1`, `libopus`, `libx264` içeren bir ffmpeg gerekir ([gyan.dev](https://www.gyan.dev/ffmpeg/builds/) "full" sürümü).

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m videmere                                     # pencere
.venv\Scripts\python -m videmere --console [--whatsapp] <klasör>    # konsol
.venv\Scripts\python -m pytest
.\build.ps1                                                          # dist\ altına zip
```

Videmere adını İngiltere'nin göller bölgesindeki Windermere'den alır. Eski adı ClipLean'di.

## Lisans

[GPL-3.0](LICENSE). Video işleme için [FFmpeg](https://ffmpeg.org) kullanılır. Başlıktaki yazı tipi Igino Marini'nin IM Fell DW Pica'sıdır ([SIL Open Font License](assets/fonts/OFL.txt)).
