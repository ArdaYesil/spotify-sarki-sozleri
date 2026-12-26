<img src="docs/ikon.png" width="96" alt="Uygulama ikonu">

# Spotify Şarkı Sözleri

Spotify'da dinlediğin şarkının sözlerini, Spotify'ın **"Sözler"** bölümündeki gibi **hareketli ve şarkıyla senkron** şekilde ekranın istediğin yerinde gösteren küçük bir Windows uygulaması.

O an söylenen satır büyük ve parlak, söylenmiş satırlar üstte soluk, sıradaki satırlar altta daha soluk görünür; satır değiştikçe metin yumuşakça yukarı kayar. Pencere her zaman üstte kalır, **tam ekran video, tarayıcı ve oyunların üstünde de** görünür.

> Spotify hesabı, API anahtarı ya da giriş gerekmez.

---

## ✨ Özellikler

- **Senkron sözler:** Söylenen satır anında vurgulanır, geçmiş ve gelecek satırlar farklı tonlarda görünür.
- **Spotify tarzı animasyon:** Yumuşak kaydırma, aktif satırın hafifçe büyümesi, kenarlarda kaybolan satırlar.
- **Müzik araları:** Şarkının girişinde ve sözsüz bölümlerde Spotify'daki gibi dolan **• • •** noktaları.
- **İstediğin yere taşı, boyutlandır:** Sürükle-bırak, sağ alt köşeden boyutlandırma.
- **Müzik durunca kaybolur:** Spotify çalmıyorsa birkaç saniye sonra yavaşça gizlenir, müzik başlayınca geri gelir. `Ctrl+Alt+L` ile oyunun içinden de göster/gizle.
- **Hafif:** Yalnızca ekranda bir şey değiştiğinde çizer. Ölçülen kullanım (tek çekirdeğin yüzdesi): boşta ~%0.2, şarkı çalarken ~%4, otomatik senkron dinlerken ~%5–8.
- **Temalar:** Koyu, Spotify Yeşili, Gece Mavisi, Mor, Kırmızı, Şeffaf (sadece yazı).
- **Akıllı yazı rengi:** Yazı, arkasında görünen rengin zıttına kendiliğinden döner (kırmızıda turkuaz, beyazda siyah…); istersen hazır ya da kendi seçtiğin rengi kullan.
- **Tam ekranda görünür:** Pencere sürekli en üstte tutulur ve odak çalmaz; oyunun içinde tıklarsan oyun küçülmez.
- **Tam ekran oyunları otomatik algılar:** Sözleri gizleyen "özel tam ekran" modunu fark eder; Minecraft gibi güvenle çevrilebilen oyunları kendiliğinden kenarlıksız tam ekrana alır, hile korumalı oyunlara (Valorant, CS2…) hiç dokunmaz. Elle de `Ctrl+Alt+F` ile yapılabilir.
- **Kilitleme:** Tıklamalar pencereden geçip arkadaki uygulamaya gider.
- **Otomatik senkron:** Uygulama şarkıyı dinleyip sözleri kendisi oturtur; ileri-geri ayar yapmana gerek kalmaz.
- **Doğru söz sürümü:** Süresi Spotify'daki şarkıyla tutan söz kaydı seçilir; tutmazsa uyarır ve başka sürüme tek tıkla geçilir.
- **Şarkıya özel senkron:** Bir şarkıda yapılan ayar (otomatik ya da elle) yalnızca o şarkıya kaydedilir, diğerlerini bozmaz.
- **Ayarlar hatırlanır:** Konum, boyut, tema, yazı boyutu bir sonraki açılışta aynen gelir.
- **Windows ile başlat** seçeneği.
- **Önbellek:** Bir kez bulunan sözler bilgisayarda saklanır, tekrar indirilmez.

---

## 📋 Gereksinimler

- **Windows 10 veya 11**
- **Python 3.10 veya üstü** ([python.org](https://www.python.org/downloads/) — kurarken *"Add python.exe to PATH"* kutusunu işaretle)
- **Spotify masaüstü uygulaması** (web sürümü değil)
- İnternet bağlantısı (sözleri indirmek için)

---

## 🔧 Kurulum

### 1. Projeyi indir

Git ile:

```powershell
git clone https://github.com/ArdaYesil/spotify-sarki-sozleri.git
cd spotify-sarki-sozleri
```

ya da GitHub sayfasında **Code → Download ZIP** ile indirip bir klasöre çıkart.

### 2. Gerekli paketleri kur

```powershell
python -m pip install -r requirements.txt
```

Kurulan paketler:

| Paket | Ne için |
|---|---|
| `PySide6` | Pencere ve animasyonlar (Qt) |
| `requests` | Sözleri internetten indirmek |
| `winrt-*` | Windows'tan Spotify'ın çalan şarkısını ve süresini okumak |
| `numpy`, `soundcard` | Otomatik senkron için bilgisayarın sesini dinleyip çözümlemek |

> Bu adımı atlarsan da sorun değil: `Baslat.bat` ilk açılışta eksik paketleri kendisi kurar.

### 3. Başlat

`Baslat.bat` dosyasına **çift tıkla**. Konsol penceresi açılmadan sözler penceresi gelir ve saatin yanında mor nota simgesi belirir.

Elle başlatmak istersen:

```powershell
pythonw sozler.py
```

Her açılışta otomatik başlaması için: pencereye sağ tıkla → **Windows açılışında başlat**.

---

## 🎮 Kullanım

Spotify'da bir şarkı çal; sözler birkaç saniye içinde gelir.

### Fare ve klavye

| İşlem | Ne yapar |
|---|---|
| Sol tıkla sürükle | Pencereyi taşır |
| Sağ alt köşeden sürükle | Boyutlandırır |
| `Ctrl` + fare tekerleği | Yazı boyutunu değiştirir |
| `Shift` + fare tekerleği | Arka plan saydamlığını değiştirir |
| Sağ tık | Ayarlar menüsü |
| Tepsideki mor nota simgesine tıkla | Pencereyi gizler / gösterir |
| `Ctrl` + `Alt` + `L` | Pencereyi gizler / gösterir (oyun öndeyken de çalışır) |
| Tepsideki simgeye sağ tık | Ayarlar menüsü (pencere kilitliyken de çalışır) |
| `Ctrl` + `Alt` + `F` | Öndeki oyunu kenarlıksız tam ekran yapar / geri alır |

### Ayarlar menüsü

- **Gizle / Göster (Ctrl+Alt+L):** Müzik yokken *Göster* dersen pencere müzik başlayana kadar açık kalır.
- **Müzik çalmazken gizle:** Varsayılan olarak açık. Müzik durduktan 8 sn sonra pencere yavaşça kaybolur, müzik başlayınca geri gelir.
- **Söz yokken:** Sözü bulunamayan, enstrümantal ya da reklam olan parçalarda ne olacağı. *İnce satıra küçül* (varsayılan) yalnızca şarkı adını gösterir ve pencerenin kalanına yapılan tıklamalar arkaya geçer; *Tamamen gizlen* pencereyi kaybeder (`Ctrl+Alt+L` ile o şarkı için gösterebilirsin); *Büyük kutu kalsın* eski görünümdür. Sözlü şarkı gelince pencere kendiliğinden eski boyutuna döner.
- **Kilitle (tıklamalar arkaya geçsin):** Pencere tıklanamaz olur, oyun ya da video oynarken yanlışlıkla tıklamazsın. Kilidi açmak için tepsideki mor nota simgesine sağ tıkla.
- **Yazı boyutu**
- **Tema**
- **Yazı rengi:**
  - *Akıllı (arka planın zıttı)*, varsayılan: arkada görünen renge saniyede bir bakılır, yazı renk çemberinde tam karşıdaki tona geçer. Yalnızca ters çevirmek yetmediği için (grinin tersi yine gridir) açıklığı da okunacak şekilde ayarlanır; gri tonlarda siyah ya da beyaz olur. Geçişler yumuşaktır.
  - *Temanın kendi rengi*, 10 hazır renk ya da *Başka renk seç…*
- **Arka plan saydamlığı:** `%0` seçilirse sadece yazı görünür. Fareyi üzerine getirince pencerenin sınırları ve sağ alt köşedeki boyutlandırma tutamağı belirir; böylece saydamken de taşıyıp boyutlandırabilirsin. Tıklamaların pencereden arkaya geçmesini istiyorsan **Kilitle**'yi aç.
- **Ortalı yazı:** Varsayılan Spotify gibi sola yaslıdır.
- **Şarkı adını göster:** Üstteki "▶ Şarkı • Sanatçı" satırı.
- **Bu şarkının senkronu:** Sözler hâlâ önde/geride kalıyorsa 0.3 sn'lik adımlarla elle düzeltir. Elle ayar o şarkı için otomatik senkronu kapatır; **Sıfırla** dersen otomatik senkron yeniden dener.
- **Otomatik senkron (sesi dinleyerek):** Açık/kapalı. Altındaki *durum* satırı ne yaptığını gösterir: *dinleniyor*, *henüz emin değil*, *oturdu (+0.2 sn)*.
- **Başka söz sürümü dene (1/5):** Bulunan söz kayıtları arasında geçiş yapar; seçimin hatırlanır.
- **Tam ekran oyunlar:** otomatik algılamayı açıp kapatma ve en son kullanılan pencereyi kenarlıksız tam ekran yapma / geri alma.
- **Ekranın ortasına getir:** Pencereyi ortaya alır. (Kayıtlı konum artık bağlı olmayan bir monitördeyse, örneğin laptopu ikinci ekrandan ayırdıysan, uygulama açılışta pencereyi zaten kendiliğinden ana ekrana alır.)
- **Bu şarkının sözlerini yeniden ara**
- **Windows açılışında başlat**
- **Çıkış**

### 🎮 Tam ekran oyunlar

Video, tarayıcı ve "kenarlıksız / pencereli tam ekran" modundaki oyunlarda sözler zaten üstte görünür. Ama bazı oyunların **özel (exclusive) tam ekran** modunda Windows **hiçbir pencerenin oyunun üstünde görünmesine izin vermez**. Çözüm, oyunu kenarlıksız tam ekrana almaktır: görüntü yine tam ekran olur ama sözler üstte kalır.

**Otomatik algılama** (menü → *Tam ekran oyunlar* → *Otomatik algıla ve sözleri görünür yap*, varsayılan olarak açık): uygulama öndeki pencereyi 1.5 sn'de bir kontrol eder. Pencere ekranı kaplıyor ve özel tam ekrandaysa:

| Oyun | Ne yapılır |
|---|---|
| **Minecraft (Java)** ve istemcileri (SonOyuncu, Lunar, Badlion…) | Kendiliğinden F11'e basıp pencere moduna alır, sonra kenarlıksız tam ekrana çevirir. Bir bildirimle haber verir. |
| **Hile korumalı oyunlar** (Valorant, CS2, Fortnite, Apex, EasyAntiCheat / BattlEye / Vanguard kullananlar…) | **Hiç dokunmaz.** Sadece oyunun görüntü ayarından *Pencereli tam ekran / Kenarlıksız* seçmeni söyler. |
| **Diğer oyunlar** | Kendiliğinden dokunmaz; `Ctrl+Alt+F`'yi ya da oyunun kendi *Kenarlıksız* ayarını önerir (her oyun için bir kez). |

**Elle:** Oyun öndeyken **`Ctrl` + `Alt` + `F`**'ye bas. Oyun özel tam ekrandaysa önce pencere moduna alınır (Minecraft'ta F11, diğer oyunlarda Alt+Enter), sonra kenarlıksız tam ekrana çevrilir. Tekrar basınca eski haline döner. Aynı işlem menüdeki *Tam ekran oyunlar → Kenarlıksız tam ekran yap: <pencere adı>* ile de yapılabilir.

Uygulamadan çıkınca kenarlıksız yapılan pencereler otomatik olarak eski haline döner.

> **Hile korumalı oyunlarda** `Ctrl+Alt+F` kullanmak yerine oyunun kendi *Pencereli tam ekran* ayarını seçmen önerilir. Valorant: *Video → Görüntü Modu → Pencereli Tam Ekran*; CS2: *Video → Görüntü Modu → Tam Ekran Pencereli*.

---

## ⚙️ Nasıl çalışıyor?

```
 Spotify ──► Windows medya denetimleri (SMTC) ──► MediaWatcher ──┐
                                                                 ├──► LyricsOverlay (Qt penceresi, 60 fps)
 lrclib.net ◄── LyricsFetcher (şarkı adı + sanatçı + süre) ──────┤
                                                                 │
 Hoparlör sesi (loopback) ──► AutoSync (vokal ↔ söz eşleştirme) ─┘
```

### 1. Çalan şarkıyı ve süreyi okuma
Spotify, Windows'un **Global System Media Transport Controls (SMTC)** sistemine — ses düğmesine basınca çıkan medya kutusunun kullandığı sisteme — şarkı adını, sanatçıyı, albümü, şarkı süresini, o anki konumu ve çalma/duraklatma durumunu bildirir. `MediaWatcher` arka planda saniyede 4 kez bu bilgiyi `winrt` paketiyle okur.

Spotify konumu her saniye göndermez; sadece "şu an 1:54'teydi, bu bilgi şu saatte güncellendi" der. Uygulama bu zaman damgasından geçen süreyi ekleyerek gerçek konumu hesaplar ve kendi saatini milisaniye hassasiyetinde ilerletir. Spotify yaklaşık 4,5 saniyede bir yeni konum bildirir; her bildirimde saat yeniden eşitlenir (küçük farklar yumuşakça, ileri/geri sarma gibi büyük farklar hemen). Şarkı değişirken yeni ad gelmiş ama konum ve süre hâlâ eski şarkıya aitse bunlar kullanılmaz: saat sıfırdan başlatılır, söz araması doğru süre gelene kadar bekler.

### 2. Sözleri bulma
`LyricsFetcher`, şarkı değişince ücretsiz ve açık bir söz veritabanı olan **[LRCLIB](https://lrclib.net)**'e sorar. Sırasıyla şunları dener:

1. Şarkı adı + sanatçı + albüm + süre ile tam eşleşme
2. Albümsüz tam eşleşme
3. Temizlenmiş adla arama (`(Remastered)`, `(feat. …)`, `- Live` gibi ekler atılır), süresi en yakın sonucu seçer

Bulunan bütün kayıtlar aday olarak saklanır ve şu sırayla dizilir: **süresi Spotify'daki şarkıyla tutanlar** (en fazla 2 sn fark), zamanlamalı olanlar, adı birebir aynı olanlar, süre farkı en az olanlar. Sözlerin kaymasının en sık nedeni başka bir sürüme (radyo / albüm / canlı) ait söz kaydıdır; bu sıralama onu baştan eler. Tutan kayıt yoksa başlıkta **"⚠ farklı sürüm, kayabilir"** yazar ve menüden diğer adaylara geçilebilir.

Zamanlamalı sözler LRC biçimindedir (`[00:29.52] Gözyaşım kurak, bak bu son durak`) ve satır satır ayrıştırılır. Sadece düz sözler bulunursa satırlar şarkı süresine eşit dağıtılır ve başlıkta **"(zamanlama tahmini)"** yazar. Sonuç `%LOCALAPPDATA%\SpotifySozler\cache` klasörüne kaydedilir.

### 3. Otomatik senkron
Söz kaydı doğru sürüme ait olsa bile zamanlaması birkaç saniye kayık olabilir. Uygulama bunu tuşa basmadan kendisi düzeltir:

1. **Sesi dinler.** Windows'un "loopback" özelliğiyle hoparlöre giden ses, 16 kHz stereo olarak okunur. Ses **kaydedilmez, hiçbir yere gönderilmez**; sadece anlık olarak sayılara çevrilir.
2. **Vokali ayırır.** Şarkılarda vokal neredeyse her zaman ortadadır (iki kanalda eşit), enstrümanlar sağa-sola yayılır. Her 20 ms'de 200–4000 Hz bandında orta kanalın (L+R) yan kanala (L−R) göre baskın olduğu kısmın enerjisi hesaplanır: bu "şu an vokal var mı" sinyalidir.
3. **Sözlerle karşılaştırır.** Sözlerden iki beklenti çıkarılır: *satır söylenirken vokal yüksek olmalı* ve *satır başlarında vokal yükselmeli*. Ses sinyali bu beklentilerle −8 ile +8 sn arasındaki her kaydırma için (0.05 sn adımla) karşılaştırılır ve en iyi örtüşen kaydırma bulunur.
4. **Emin olmadan dokunmaz.** Yanlış bir "düzeltme", hiç düzeltmemekten kötüdür. Bu yüzden:
   - Söz kaydının süresi şarkıyla tutuyorsa zamanlaması da büyük ölçüde doğrudur; en fazla **±1.5 sn'lik ince ayar** yapılır. Daha büyük kaydırma (±8 sn) yalnızca süre tutmuyorsa (farklı sürüm) ve çok daha güçlü kanıtla kabul edilir.
   - En iyi kaydırma ikinci adaydan belirgin şekilde iyi olmalı, dinlenen sesin **ilk ve ikinci yarısı onu ayrı ayrı desteklemeli** ve en az 20 sn arayla yapılan iki tahmin tutmalıdır.
   - Koşullar sağlanmazsa sözler kayıttaki zamanlamayla akar.
5. **Kontrol etmeyi sürdürür.** İlk tahmin 35 sn dinledikten sonra yapılır ve oturana kadar 5 sn'de bir yinelenir; genelde 60–100 sn içinde oturur. Oturduktan sonra da şarkı boyunca 15 sn'de bir yeniden kontrol edilir ve kayma görülürse düzeltilir. Sonuç şarkıya (ve seçili söz sürümüne) kaydedilir; şarkı tekrar çaldığında o değerle başlar. Şarkı değişince önceki şarkıdan kalan ses ve tahminler atılır. Dinlemenin kendisi tek çekirdeğin ~%0.3'ünü, tahminler oturana kadar ~%1.6'sını, sonrasında ~%0.5'ini kullanır.

Sözler kaydırılınca zıplamaz; ekrandaki zaman yeni değere yumuşakça kayar.

Kural, ses kayıtları bilerek **başka şarkıların sözleriyle** eşleştirilerek sınandı (verilen her karar yanlıştır): önceki kural 72 denemenin 35'inde yanlış karar veriyordu, bu kural 2'sinde. Doğru sözler −5 ile +4 sn arasında kaydırıldığında, vokali net olan şarkıda kaymayı 0.1 sn hassasiyetle geri buldu.

### 4. Çizim ve animasyon
`LyricsOverlay`, çerçevesiz ve saydam bir **PySide6 (Qt)** penceresidir; her şeyi `QPainter` ile kendisi çizer:

- O anki konuma göre aktif satır bulunur (ikili arama). Pencere **yalnızca ekranda bir şey değiştiğinde** yeniden çizilir: satır geçişi animasyonu sırasında 60 fps, sabitken hiç çizim yok. Zamanlayıcı da duruma göre yavaşlar (animasyonda 60, sabitken 20, gizliyken 5 kez/sn); boşta işlemci kullanımı %2.2'den %0.23'e indi.
- Kaydırma, hedef satıra **üstel yumuşatma** ile yaklaşır; bu sayede Spotify'daki gibi yumuşak bir kayma olur.
- Her satırın bir "aktiflik" değeri vardır; aktif satır bu değerle beyaza döner ve %90'dan %100 boyuta büyür.
- Pencerenin üst ve alt kenarına yaklaşan satırlar yavaşça saydamlaşır.
- Müzik aralarında üç nokta, aranın ne kadarı geçtiğine göre sırayla dolar.

### 5. Tam ekranda üstte kalma
- Pencere `WindowStaysOnTopHint` ile açılır ve ayrıca her 0.8 saniyede Win32 `SetWindowPos(HWND_TOPMOST)` ile tekrar en üste alınır; tam ekran uygulamalar kendini öne çekse bile sözler üstte kalır.
- `WindowDoesNotAcceptFocus` sayesinde pencere tıklanınca odak çalmaz; tam ekran oyun ya da video küçülmez.
- **Kenarlıksız tam ekran** özelliği, oyun penceresinin başlık çubuğunu ve kenarlarını (`WS_CAPTION`, `WS_THICKFRAME`) kaldırıp pencereyi monitör boyutuna getirir. Eski stil ve konum saklanır, geri alınınca aynen geri yüklenir.
- `Ctrl+Alt+F` kısayolu Win32 `RegisterHotKey` ile kaydedilir, bu yüzden oyun öndeyken de çalışır.
- **Özel tam ekran algılama:** Öndeki pencere monitörü tamamen kaplıyorsa ve ya başlıksız + "her zaman üstte" ise (OpenGL oyunları, ör. Minecraft) ya da Windows `SHQueryUserNotificationState` ile "özel tam ekranda Direct3D oyunu çalışıyor" diyorsa özel tam ekran sayılır.
- **Hile koruması algılama:** Programın adı bilinen hile korumalı oyunlar listesindeyse ya da programın kendi klasöründe (ve oyunun üst klasörlerinde; `AppData`, `Program Files`, `steamapps` gibi ortak klasörlere çıkmadan) `EasyAntiCheat`, `BattlEye`, `Vanguard` gibi izler varsa oyun hile korumalı sayılır.

---

## 📁 Dosyalar

| Dosya | Açıklama |
|---|---|
| `sozler.py` | Uygulamanın tamamı |
| `Baslat.bat` | Çift tıklayınca paketleri kontrol edip konsolsuz başlatır |
| `requirements.txt` | Gerekli Python paketleri |
| `LICENSE` | MIT lisansı |

Uygulamanın bilgisayarda oluşturduğu şeyler:

| Konum | İçerik |
|---|---|
| `%LOCALAPPDATA%\SpotifySozler\cache\` | İndirilen sözlerin önbelleği |
| Kayıt Defteri: `HKCU\Software\ClaudeTools\SpotifySozler` | Pencere konumu, ayarlar ve şarkılara özel senkron ayarları |
| Kayıt Defteri: `HKCU\...\CurrentVersion\Run` | Sadece "Windows açılışında başlat" açıksa |

---

## 🔒 Gizlilik

- Spotify hesabına erişmez, giriş ya da anahtar istemez.
- İnternete sadece **şarkı adı, sanatçı, albüm ve süre** gönderilir (lrclib.net'e, sözleri bulmak için).
- Otomatik senkron için bilgisayarın sesi dinlenir ama **kaydedilmez ve hiçbir yere gönderilmez**; mikrofon kullanılmaz. İstemezsen menüden kapatabilirsin.
- Akıllı yazı rengi, arka plan saydamken yalnızca pencerenin kapladığı alanın rengine bakar; görüntü **kaydedilmez ve gönderilmez**. Hile korumalı bir oyun öndeyken ekran **hiç okunmaz**, temanın rengi esas alınır.
- Önbellek ve ayarlar yalnızca senin bilgisayarında durur.

---

## ❓ Sorun giderme

| Sorun | Çözüm |
|---|---|
| "Spotify'da bir şarkı çal" yazıyor | Spotify **masaüstü uygulamasının** açık olduğundan ve bir şarkı çaldığından emin ol. Web sürümü desteklenmez. |
| "Spotify çalıyor ama şarkı bilgisini paylaşmıyor" yazıyor | Spotify, Windows'a şarkı bilgisini göndermiyor. Spotify → **Ayarlar** → **Görüntüle** → *Medya yerleşimi* bölümündeki **"Medya tuşlarını kullanırken masaüstü yerleşimini göster"** seçeneğini aç. (İngilizce arayüzde: *Settings → Display → Media overlay → Show desktop overlay when using media keys*.) |
| Pencere hiç görünmüyor | Müzik çalmıyorsa *Müzik çalmazken gizle* yüzünden gizlenmiştir; müzik başlayınca gelir. Hemen görmek için `Ctrl+Alt+L`'ye bas. |
| "söz bulunamadı" yazıyor | Şarkı LRCLIB'de yok. Sonradan eklenmiş olabileceği için, şarkı son aramadan 3 gün sonra çaldığında kendiliğinden yeniden aranır. Hemen denemek için menüden **"Bu şarkının sözlerini yeniden ara"**. |
| Sözler şarkının önünde / gerisinde | Otomatik senkron açıksa şarkının ilk 1 dakikasında kendiliğinden düzelir. Başlıkta "⚠ farklı sürüm" yazıyorsa menüden **Başka söz sürümü dene**. Yine olmazsa menü → **Bu şarkının senkronu**. |
| Otomatik senkron hep "henüz emin değil" diyor | Şarkıda vokal ortada değil, çok az vokal var ya da oyun/Discord sesi çok baskın. Bu durumda uygulama bilerek dokunmaz; elle ayarla. |
| Oyunda sözler görünmüyor | Oyun özel tam ekranda. Oyunun ayarlarından **Kenarlıksız / Pencereli tam ekran** modunu seç ya da (hile korumalı değilse) oyun öndeyken `Ctrl+Alt+F`'ye bas. |
| `Ctrl+Alt+F` çalışmıyor | Kısayol başka bir program tarafından kullanılıyor olabilir (başlangıçta bildirim çıkar). Menüdeki **Tam ekran oyunlar → Kenarlıksız tam ekran yap** seçeneğini kullan. |
| Oyunun F11 / tam ekran ayarını bilerek kullanmak istiyorum | Menü → **Tam ekran oyunlar** → *Otomatik algıla*'nın işaretini kaldır. |
| Pencere kilitli, tıklanmıyor | Saatin yanındaki mor nota simgesine sağ tıkla → **Kilitle**'nin işaretini kaldır. |
| Pencere ekranın bir köşesinde kayboldu | Tepsideki simgeye sağ tıkla → **Ekranın ortasına getir**. |
| `python` bulunamadı hatası | Python'u yeniden kurup *"Add python.exe to PATH"* kutusunu işaretle. |

---

## 📄 Lisans

[MIT](LICENSE) — dilediğin gibi kullanabilir, değiştirebilir ve paylaşabilirsin.

Şarkı sözleri [LRCLIB](https://lrclib.net) topluluğundan gelir; sözlerin hakları sahiplerine aittir. Bu proje Spotify ile bağlantılı değildir.
