# Ağ Akışı Tabanlı Saldırı Tespiti: Proje Durum Raporu

**Tarih:** 8 Aralık 2026

## ÖZET

Bu çalışmada, ağ akışlarından benign/saldırı ayrımı yapan ikili bir sınıflandırıcı geliştirilmiş ve modelin farklı ağ ortamlarına aktarılabilirliği incelenmiştir. Model, CIC-IDS2017 ve CIC-UNSW-NB15 veri setlerinde eğitilmiş; CSE-CIC-IDS2018 veri seti yalnızca dış test için kullanılmıştır. Aynı özellik vektörüne sahip tekrarlar eğitim öncesinde silinerek veri sızıntısı önlenmiştir. Aynı dağılım içinde kalibre edilmiş Random Forest güçlü sonuç vermektedir: kronolojik test kümesinde F1 0,900 ve ROC-AUC 0,997; günler arası testte F1 0,834 ve ROC-AUC 0,965 elde edilmiştir. Buna karşılık leave-one-dataset-out (LODO) protokolünde model karşıt genelleşmektedir: 2017→UNSW yönünde ROC-AUC 0,400, F1 0,085 ve yanlış pozitif oranı %63,34; UNSW→2017 yönünde ROC-AUC 0,492 ve F1 0,000 olmuştur. Alan kaymasının başlıca nedenleri ölçüm/özellik çıkarım farkları, farklı benign protokol karışımı ve farklı saldırı ailesi dağılımıdır. Yetmiş yedi özelliğin 24'ü 2017 ile UNSW arasında işaret değiştirmektedir. Yalnızca benign veriyle eğitilen Energy-based Flow Classifier (EFC) da ortamlar arasında başarısız olmuş; bu durum sorunun tek bir model seçiminden kaynaklanmadığını göstermiştir.

**Anahtar Kelimeler:** Ağ akışı sınıflandırma, saldırı tespiti, Random Forest, alan kayması, kalibrasyon, LODO.

## 1. Problem ve Motivasyon

Ağ tabanlı saldırı tespit sistemleri (IDS), ham paketler yerine genellikle akış (flow) kayıtları üzerinde çalışır. Bir akış; süre, paket sayısı, paket boyu istatistikleri ve varışlar arası süreler gibi özetlerle temsil edilir. Bu çalışmadaki görev, tamamlanmış bir akışın benign mi yoksa saldırı mı olduğunu tahmin etmektir.

Pratik soru yalnızca aynı dağılımdan gelen akışların sınıflandırılabilmesi değildir. Asıl araştırma sorusu, bir ağ ortamında eğitilen modelin etiket görmediği farklı bir ağ ortamında da güvenilir kalıp kalmadığıdır:

> Bir ağ ortamında eğitilen model, etiket görmediği farklı bir ağ ortamında da güvenilir midir?

Bu soru dağıtım açısından kritiktir. Çapraz-ağ aktarımı başarısız olursa her müşteri ağının yerel eğitim veya yeniden kalibrasyon gerektirmesi gerekir. Çalışmanın iki pratik amacı vardır: sızıntısız ve yeniden üretilebilir bir ikili sınıflandırıcı geliştirmek ve bu sınıflandırıcının çıktısını ayrı bir metin sınıflandırıcısıyla birleştirilebilecek kalibre edilmiş bir olasılık olarak sunmaktır.

## 2. Veri Setleri

### 2.1. Kaynaklar ve Kapsam

Çalışmada iki kaynak veri seti eğitim ve aynı dağılım içi değerlendirme için, bir veri seti ise yalnızca dış test için kullanılmıştır. CIC-IDS2017 ve CIC-UNSW-NB15 aynı CICFlowMeter özellik şemasını paylaştığı için tek bir şema altında birleştirilebilmiştir. Kullanılan veri setlerinin özeti Tablo 2.1'de verilmiştir.

**Tablo 2.1.** Kullanılan veri setleri, tekilleştirme özeti ve saldırı oranları.

| Veri seti | Rol | Ham satır | Tekilleştirme sonrası | Saldırı oranı | Tekrar oranı |
|---|---|---:|---:|---:|---:|
| CIC-IDS2017 | Eğitim / aynı dağılım | 2.099.976 | 1.712.807 | %16,9 | %18,4 |
| CIC-UNSW-NB15 | Eğitim / aynı dağılım | 3.540.241 | 1.903.290 | %4,2 | %46,2 |
| Birleşik | Eğitim / aynı dağılım | 5.640.217 | 3.616.097 | %10,2 | — |
| CSE-CIC-IDS2018 | Yalnızca dış test | — | 4.000.000 örnek | %5,5 | — |

CIC-IDS2017 veri seti Sharafaldin vd. (2018) tarafından, CIC-UNSW-NB15 veri seti Moustafa ve Slay (2015) tarafından oluşturulmuştur. CSE-CIC-IDS2018 veri seti Canadian Institute for Cybersecurity tarafından yayımlanmıştır. 2018 veri seti 63 milyon satırla çok büyük ve ağırlıklı olarak benign olduğu, CIC-DDoS2019 ise 70 milyon satırla neredeyse tamamen DDoS trafiği içerdiği için etkin yapılandırmaya dahil edilmemiştir. Bu seçim, eğitim ve yineleme maliyetini yönetilebilir tutarken DoS, DDoS, brute force, web saldırıları, infiltration, port tarama, botnet, fuzzer, exploit, keşif, shellcode, backdoor ve worm gibi çeşitli saldırı ailelerini korumaktadır.

### 2.2. Etiketleme

Hedef değişken ikilidir. `BENIGN`, `Benign` ve `0` etiketleri benign sınıfına (0), diğer tüm etiketler saldırı sınıfına (1) eşlenmiştir. CIC-IDS2017 veri setindeki `- Attempted` varyantları da saldırı olarak kabul edilmiştir. Orijinal etiket, saldırı ailesi bazında raporlama için saklanmıştır. Tekilleştirme sonrası veri yaklaşık %90 benign olduğu için etiket düzeyinde örnek ağırlıklandırma yerine `class_weight="balanced_subsample"` kullanılmıştır.

### 2.3. Tekilleştirme ve Sızıntı Kontrolü

Bu veri setlerinde aynı özellik vektörünün tekrar etmesi ciddi bir sızıntı kaynağıdır. Tekilleştirme, herhangi bir bölme işleminden önce 77 model özelliğinin hash'i üzerinden yapılmıştır. Üyeleri ikili etiket konusunda çelişen tekrar grupları atılmıştır; CIC-IDS2017 veri setinde 757, UNSW veri setinde 708 çelişkili grup bulunmuştur. Tekilleştirme sonrasında CIC-IDS2017 veri setinden 387.169, UNSW veri setinden 1.636.951 satır çıkarılmıştır.

Tekilleştirme sonrasında hiçbir özellik hash'inin birden fazla veri setinde yer almadığı doğrulanmıştır. Ayrıca `verify_splits` kontrolü, hem kronolojik hem de günler arası protokol için hiçbir özellik hash'inin birden fazla bölmede bulunmadığını garanti etmektedir. Bu adım uygulanmasaydı neredeyse aynı satırlar hem eğitim hem test tarafında yer alabilir ve tüm metrikler iyimser çıkardı.

### 2.4. Özellik Ön İşleme

Modelde 76 CICFlowMeter akış istatistiği ile taşıma protokolü olmak üzere toplam 77 özellik kullanılmıştır. Kimlikler, IP adresleri, portlar, zaman damgaları ve ham etiket yalnızca meta veri olarak saklanmış; özellik olarak kullanılmamıştır. Ön işleme adımları şunlardır:

1. Seçilen sütunların sayısal tipe dönüştürülmesi ve hatalı değerlerin zorla sayıya çevrilmesi.
2. `+inf` ve `-inf` değerlerinin `NaN` ile değiştirilmesi.
3. Eksik değerlerin `-999.0` sentinel değeriyle doldurulması.
4. Değerlerin `float32` tipine dönüştürülmesi.

Sentinel değeri, scikit-learn sürümüne bağlı `NaN` davranışına güvenmemek için açıkça kullanılmıştır. `-1` değeri, bazı CICFlowMeter özelliklerinde (örneğin başlangıç pencere boyutları) meşru bir değer olabildiği için tercih edilmemiştir.

## 3. Model ve Değerlendirme Tasarımı

### 3.1. Sınıflandırıcı

Model, 150 ağaçlı bir Random Forest sınıflandırıcıdır. Kullanılan hiperparametreler şunlardır: `max_depth=25`, `min_samples_leaf=50`, `max_leaf_nodes=16384`, `max_features="sqrt"`, `class_weight="balanced_subsample"`, `bootstrap=True`. Random Forest, özellik ölçeklemesine duyarlı olmaması, karışık dağılımlarla iyi çalışması, birkaç milyon satır üzerinde rahatça eğitilebilmesi ve küçük bir artefakt üretmesi nedeniyle tercih edilmiştir. `max_leaf_nodes` sınırı artefakt boyutunu yaklaşık 11 MB'ta tutmaktadır. Nihai model 2,53 milyon satır üzerinde yaklaşık 29,4 dakikada eğitilmiştir (Breiman, 2001).

### 3.2. Kalibrasyon ve Eşik Seçimi

Random Forest olasılıkları varsayılan olarak kalibre değildir. Bu nedenle doğrulama kümesinde, en fazla 200.000 satırla sınırlandırılmış bir isotonic regresyon uyarlanmış ve sonraki tüm olasılıklara uygulanmıştır. Çalışma eşiği doğrulama kümesinde en iyi F1 değerine göre seçilmiş ve test kümesinde asla yeniden ayarlanmamıştır. Her koşu için ayrıca sabit 0,5 eşiği, en iyi F1 eşiği, %1 yanlış pozitif oranı (FPR) eşiği ve %0,1 FPR eşiği raporlanmıştır.

### 3.3. Değerlendirme Protokolleri

Çalışmada dört değerlendirme protokolü kullanılmıştır. Kronolojik protokol, her kaynak dosyanın zaman damgasına göre sıralanıp ilk %70'inin eğitim, sonraki %15'inin doğrulama ve son %15'inin test olarak ayrılmasıyla oluşturulmuştur. Günler arası protokolde CIC-IDS2017 için 3–5 Temmuz eğitim, 6 Temmuz doğrulama ve 7 Temmuz test; CIC-UNSW-NB15 için 22 Ocak eğitim, 17 Şubat doğrulama ve 18 Şubat test olarak kullanılmıştır. LODO protokolünde hedef veri seti dışındaki veri setinin eğitim ve test satırları eğitim için, doğrulama satırları kalibrasyon ve eşik seçimi için kullanılmış; hedef veri setinin test günü değerlendirilmiştir. Dış test protokolünde CSE-CIC-IDS2018 veri setinden dosya başına 400.000 satırlık bir örnek alınmıştır. Protokollerin özeti Tablo 3.1'de verilmiştir.

**Tablo 3.1.** Değerlendirme protokollerinde kullanılan eğitim, doğrulama ve test kümeleri.

| Protokol | Eğitim | Doğrulama | Test |
|---|---|---|---|
| Kronolojik | her kaynak dosyanın ilk %70'i | sonraki %15 | son %15 |
| Günler arası | 2017 Pazartesi–Çarşamba; UNSW 22 Ocak | 2017 Perşembe; UNSW 17 Şubat | 2017 Cuma; UNSW 18 Şubat |
| LODO | kaynak veri setinin eğitim ve test satırları | kaynak veri setinin doğrulama satırları | hedef veri setinin test günü |
| Dış 2018 | kullanılmaz | kullanılmaz | dosya başına 400.000 satırlık örnek |

LODO protokolünde eşik kaynak doğrulama kümesinde seçilmiş ve hedef veri setine değiştirilmeden uygulanmıştır. Hedef etiketler hiçbir zaman eğitim, kalibrasyon veya eşik seçimi için kullanılmamıştır. Bu nedenle LODO sonuçlarında ROC-AUC ve PR-AUC değerleri, işletim noktasıyla birlikte yorumlanmıştır.

### 3.4. Veri Setlerinin Birleştirilmesi

Kronolojik ve günler arası modeller, ayrı ayrı veri setlerine eğitilmiş modeller değildir. Her iki veri seti tek bir eğitim kümesinde birleştirilmiş ve protokol başına tek bir model eğitilmiştir. Veri seti bazlı sonuçlar, birleşik modelin test tahminlerinin `dataset` sütununa göre gruplanmasıyla elde edilmiştir. Buna göre bir veri seti için raporlanan değerler, ayrı eğitilmiş bir modelin değil, birleşik modelin dış örneklem tahminlerinin ilgili veri setine ait kırılımının sonucudur. LODO protokolü bu durumun istisnasıdır; orada model gerçekten bir veri setinde eğitilip diğerinde test edilmektedir.

## 4. Bulgular

### 4.1. Kronolojik Bölme

Kronolojik test kümesi 542.418 akış ve 49.123 saldırı içermektedir; saldırı oranı %9,1'dir. Doğrulama kümesinde en iyi F1 değerini veren eşik 0,464 olarak seçilmiştir. Bu eşikte elde edilen sonuçlar Tablo 4.1'de, veri seti bazlı kırılım ise Tablo 4.2'de verilmiştir.

**Tablo 4.1.** Kronolojik test kümesinde temel performans metrikleri.

| Metrik | Değer |
|---|---:|
| Eşik | 0,464 |
| Kesinlik | 0,869 |
| Duyarlılık | 0,933 |
| F1 | 0,900 |
| Yanlış pozitif oranı | %1,40 |
| ROC-AUC | 0,9970 |
| PR-AUC | 0,9673 |
| Brier skoru | 0,0130 |

**Tablo 4.2.** Kronolojik test kümesinde veri seti bazlı sonuçlar.

| Veri seti | Satır | Saldırı | F1 | FPR |
|---|---:|---:|---:|---:|
| CIC-IDS2017 | 256.924 | 30.378 | 0,995 | %0,03 |
| CIC-UNSW-NB15 | 285.494 | 18.745 | 0,760 | %2,56 |

Birleşik skor belirgin bir asimetriyi gizlemektedir. Model CIC-IDS2017 test diliminde neredeyse kusursuz çalışırken CIC-UNSW-NB15 diliminde benign akışların %2,56'sını yanlış pozitif olarak işaretlemektedir. Eşik sıkılaştırıldığında UNSW yanlış pozitifleri azalmakta, ancak UNSW duyarlılığı büyük ölçüde düşmektedir. Bu durum dağıtım için temel ödünleşimi oluşturmaktadır. Saldırı ailesi bazında DDoS (0,999), Generic (0,916), Exploits (0,906), Worms (0,889), DoS (0,853), Reconnaissance (0,851), Backdoor (0,782), Shellcode (0,737) ve Fuzzers (0,731) ailelerinde yüksek duyarlılık elde edilirken; Analysis (0,103), Botnet - Attempted (0,035) ve Heartbleed (0,000) aileleri F1 eşiğinde zayıf tespit edilmiştir. Küçük ailelerin varyansı yüksektir ve bu aileler için sınıfa özel eşikler veya daha fazla eğitim örneği gereklidir.

### 4.2. Günler Arası Bölme

Günler arası test kümesi 1.031.710 akış ve 147.145 saldırı içermektedir; saldırı oranı %14,3'tür. Eşik, doğrulama günlerinde 0,336 olarak seçilmiştir; dolayısıyla bu bölüm hem görülmeyen saldırı ailelerini hem de eşik aktarımını ölçmektedir. Sonuçlar Tablo 4.3'te ve veri seti bazlı kırılım Tablo 4.4'te verilmiştir.

**Tablo 4.3.** Günler arası test kümesinde temel performans metrikleri.

| Metrik | Değer |
|---|---:|
| Eşik | 0,336 |
| Kesinlik | 0,718 |
| Duyarlılık | 0,994 |
| F1 | 0,834 |
| FPR | %6,49 |
| ROC-AUC | 0,9654 |
| PR-AUC | 0,7541 |

**Tablo 4.4.** Günler arası test kümesinde veri seti bazlı sonuçlar.

| Veri seti | F1 | FPR |
|---|---:|---:|
| CIC-IDS2017 (Cuma) | 0,984 | %0,96 |
| CIC-UNSW-NB15 (18 Şubat) | 0,638 | %8,63 |

Birleşik F1 makul görünmekle birlikte eşiğe aşırı bağımlıdır. Eşik 0,5'e çıkarıldığında CIC-IDS2017 duyarlılığı sıfıra çökmektedir; çünkü Cuma gününe ait DDoS, Portscan ve Botnet akışlarının tamamı 0,336'nın hemen üzerinde kalibre edilmiş olasılıklar almaktadır. Sıralama kalitesi hâlâ yüksektir (2017 ROC-AUC 0,995), ancak Perşembe günü öğrenilen olasılık ölçeği Cuma gününe aktarılamamaktadır. Bu sonuç, dağıtımdan önce yerel trafik üzerinde yeniden kalibrasyon yapılması gerektiğini gösteren en açık kanıttır.

### 4.3. Leave-One-Dataset-Out

Her iki LODO katlaması, deneyi yönetilebilir tutmak için 100 ağaçla çalıştırılmıştır. Eşik kaynak doğrulama gününde seçilmiş ve hedef veri setine değiştirilmeden uygulanmıştır. Sonuçlar Tablo 4.5'te verilmiştir.

**Tablo 4.5.** LODO protokolünde kaynak ve hedef veri seti bazlı sonuçlar.

| Eğitim | Test | Satır | Saldırı | ROC-AUC | F1 | FPR |
|---|---|---:|---:|---:|---:|---:|
| UNSW | CIC-IDS2017 Cuma | 346.315 | 98.635 | 0,492 | 0,000 | %2,02 |
| CIC-IDS2017 | UNSW 18 Şubat | 685.395 | 48.510 | 0,400 | 0,085 | %63,34 |

Çalışmanın en önemli sonucu, her iki LODO ROC-AUC değerinin de 0,5'in altında kalmasıdır. Model yalnızca aynı dağılımdakinden daha kötü değildir; hedef ortamdaki saldırıları rastgeleden daha kötü sıralamaktadır. Bu durum sıradan aşırı öğrenme değil, karşıt genelleşmedir. Random Forest, iki ortam arasında yönü tersine dönen ayırt edici doğrultular öğrenmektedir. Tek özellik AUC değerleri bu ters dönüşü somutlaştırmaktadır: `bwd_packet_length_mean` özelliği CIC-IDS2017 testinde 0,965 AUC'ye sahipken UNSW testinde 0,235'e düşmektedir; `total_fwd_packets` 0,707'den 0,285'e gerilemektedir. Buna karşılık `fwd_init_win_bytes` (0,736 ve 0,898) ile `flow_duration` (0,719 ve 0,730) aynı yönde kalmaktadır.

Bu sonuç sınıflandırıcının bozuk olduğu anlamına gelmemektedir. Bir ağ ortamında eğitilen modelin, uyarlama yapılmadan başka bir ortama aktarılamayacağını göstermektedir. Birleşik model bu etkinin en kötü kısmını görmekle birlikte UNSW yanlış pozitif oranı (%2,56) hâlâ 2017 oranından (%0,03) çok daha yüksektir. Standartlaştırılmış lojistik regresyon temel çizgisi de beş kaynak örneklemesi üzerinde benzer biçimde rastgele sonuç vermektedir (UNSW→2017 AUC 0,507 ± 0,123; 2017→UNSW AUC 0,593 ± 0,028). Dolayısıyla karşıt genelleşme yalnızca ağaç tabanlı modele özgü değildir.

### 4.4. Dış CSE-CIC-IDS2018 Testi

Kaydedilmiş dört Random Forest artefaktı, CSE-CIC-IDS2018 veri setinden alınan 4 milyon satırlık örnek üzerinde değerlendirilmiştir. Örnek, dosya başına 400.000 satırla dengelenmiştir; bu nedenle saldırı yaygınlığı doğal değildir. Sonuçlar Tablo 4.6'da verilmiştir.

**Tablo 4.6.** CSE-CIC-IDS2018 dış testinde Random Forest modellerinin sonuçları.

| Model | ROC-AUC | Kendi eşiğinde F1 | FPR |
|---|---:|---:|---:|
| Kronolojik RF | 0,7467 | 0,194 | %0,07 |
| Günler arası RF | 0,6538 | 0,297 | %6,02 |

Sıralama kısmen korunmaktadır, ancak işletim noktası zayıftır. Brute-force ve infiltration dosyaları iyi sıralanırken (AUC 0,98–0,99), 2018 veri setinin flood aileleri (DoS Hulk, DDoS-HOIC) benign trafikten daha düşük skor almıştır. Bu sonuç, tek bir AUC değerinin saldırı ailesi farkını gizleyebildiğini göstermektedir.

### 4.5. EFC Açık Küme Temel Çizgisi

Açık küme karşılaştırması için yalnızca benign akışlarla eğitilen tek sınıflı bir Energy-based Flow Classifier (EFC) ayrı bir deney olarak değerlendirilmiştir. Model 100.000 benign akışla eğitilmiş, 20 kantil kutusu kullanılmış ve eşik kaynak doğrulama benign enerjilerinde %1 FPR'a ayarlanmıştır. Saldırılar modelin eğitiminde veya eşik seçiminde hiç kullanılmamıştır. Sonuçlar Tablo 4.7'de verilmiştir.

**Tablo 4.7.** EFC modelinin protokol bazlı ROC-AUC ve F1 sonuçları.

| Protokol | ROC-AUC | F1 |
|---|---:|---:|
| Kronolojik, birleşik | 0,912 | 0,440 |
| Günler arası, birleşik | 0,956 | 0,567 |
| LODO UNSW→2017 | 0,384 | 0,254 |
| LODO 2017→UNSW | 0,378 | 0,093 |

EFC aynı dağılım içinde denetimli Random Forest'tan belirgin biçimde zayıftır ve veri setleri arasında o da karşıt genelleşmektedir. LODO katlamalarında hedef benign akışların %49–68'i kaynak eşiğinde alarm üretmektedir. CSE-CIC-IDS2018 dış testinde ise AUC 0,47–0,63 aralığında kalmakta ve yalnızca DDoS-LOIC-HTTP ailesinde anlamlı duyarlılık (0,51) elde edilmektedir. EFC bu nedenle dağıtım adayı olarak değil, belgelenmiş olumsuz bir açık küme temel çizgisi olarak tutulmuştur.

## 5. Alan Kaymasının Nedenleri

Alan kayması tek bir nedene indirgenemez. Bulgular dört katmanı işaret etmektedir.

### 5.1. Ölçüm ve Özellik Çıkarımı

`bwd_header_length` medyanı bir veri setinde 16 iken diğerinde 640'tır. `subflow_*` alanları bir veri setinde yaklaşık %95, diğerinde yaklaşık %5 doludur. Initial-window sıfır oranı yaklaşık %40'a karşı %86'dır. Bu farklar, akış toplama ve özellik çıkarım sürümlerinin farklı olduğunu düşündürmektedir. Adversarial doğrulama, veri seti kaynağını yalnızca 77 özellikten ROC-AUC 1,0000 ve doğruluk 0,9999 ile ayırmaktadır. En güçlü kaynak ayırt edicileri `bwd_init_win_bytes`, `subflow_bwd_bytes`, `subflow_fwd_bytes`, `bwd_packet_per_bulk_avg` ve `syn_flag_count` özellikleridir. Etiketler devreye girmeden önce bile girdiler ortamı ele vermektedir.

### 5.2. Özellik Yön Değişimi

77 özelliğin 24'ü CIC-IDS2017 ile CIC-UNSW-NB15 arasında işaret değiştirmektedir. En büyük ters dönüş geri yönlü paket boyu bloğundadır: `bwd_packet_length_std` için rank-biserial korelasyon 2017'de +0,889, UNSW'de −0,510'dur. CIC-IDS2017 veri setinde DoS ve DDoS saldırıları benign trafikten daha büyük paketler üretirken, UNSW veri setinde Exploits ve Fuzzers saldırıları benign trafikten daha küçük paketler üretmektedir. Model 2017'de “büyük paket = saldırı” kuralını öğrenmekte, bu kural UNSW'de ters çalışmaktadır. Buna karşılık `fwd_init_win_bytes` gibi başlangıç penceresi özellikleri kararlı kalmaktadır (2017, UNSW ve 2018 için sırasıyla +0,631, +0,800 ve +0,891).

### 5.3. Trafik ve Protokol Karışımı

CIC-IDS2017 benign trafiğinin yaklaşık %59'u UDP iken CIC-UNSW-NB15 benign trafiğinin yaklaşık %86,5'i TCP'dir. CIC-IDS2017 saldırılarının yaklaşık %99,9'u TCP olduğu için model “TCP = saldırı” gibi bir kısa yol öğrenebilmektedir. Bu kural UNSW ortamında çökmektedir. Farklı benign protokol karışımı, alan kaymasının ölçüm kadar belirgin olmayan ancak göz ardı edilemez bir bileşenidir.

### 5.4. Saldırı Ailesi Kayması

CIC-IDS2017 DDoS, DoS ve Portscan ağırlıklıyken CIC-UNSW-NB15 Exploits, Fuzzers ve Reconnaissance ağırlıklıdır. Aynı ikili etiket farklı davranışları temsil etmektedir. Bu durum gerçek koşullu kaymadır ve modelin hedef ortamda yalnızca zayıflamasına değil, bazı ailelerde ters yönde sıralama üretmesine yol açmaktadır. LODO ROC-AUC değerlerinin 0,5'in altına düşmesinin başlıca açıklaması budur.

## 6. Çalışmanın Mevcut Durumu

### 6.1. Tamamlanan Çalışmalar

- Sızıntısız ETL hattı: okuma, denetim, tekilleştirme, bölme ve doğrulama adımları.
- Random Forest protokolleri: kronolojik, günler arası, LODO, adversarial doğrulama ve lojistik temel çizgi.
- CSE-CIC-IDS2018 dış değerlendirmesi ve dosya/saldırı ailesi bazlı kırılımlar.
- Özellik–etiket ve saldırı türü korelasyon analizleri.
- İki özellik alt kümesi ablasyonu: 2017→UNSW ve 2018→2017 yönleri.
- Dört koşudan oluşan ayrı EFC deneyi.
- Yeniden üretilebilir çıktılar: `runs/`, `experiments/`, `reports/`, `docs/REPORT.md` ve `docs/EXPERIMENTS.md`.
- Bölme oluşturma, doğrulama ve rapor üretimini kapsayan test paketi.

### 6.2. Açık Konular

- Uçtan uca doğrulanmış bir alan uyarlaması yöntemi henüz yoktur; yalnızca özellik alt kümesi tanıları mevcuttur.
- Yalnızca iki kaynak veri seti ve bir dış veri seti kullanılmıştır; genellenebilirlik sınırlıdır.
- UNSW dosyası %46,2 tekrar içeren “augmented” bir Kaggle sürümüdür; bu durum kaymanın bir kısmını yapay olarak büyütüyor olabilir.
- Sunum ve raporlama çıktılarının son biçimlendirmesi sürmektedir.

## 7. Sınırlılıklar

- Her iki veri setinde etiket gürültüsü vardır. UNSW örnekleme öncesinde yaklaşık %97,5 benign'tir ve saldırı etiketleri kabadır.
- Tek akış granülerliği kullanılmaktadır; ana bilgisayar geçmişi, çoklu akış kampanyaları veya zaman penceresi bağlamı yoktur.
- Kronolojik 2017 test kümesi gün sonundaki DDoS trafiğiyle baskındır; 2017 için saldırı ailesi düzeyindeki sonuçlar günler arası sonuçlarla birlikte okunmalıdır.
- UNSW yalnızca 2015'te birkaç günü kapsamaktadır; buradaki “zamansal” doğrulama aslında günler arası doğrulamadır.
- 2018 örneği dosya başına 400.000 satırla dengelenmiştir; saldırı yaygınlığı doğal değildir.
- Model tamamlanmış akışları sınıflandırmaktadır; paket bazında sınıflandırma yapamaz ve payload incelemez.
- Yalnızca iki kaynak veri seti kullanıldığı için sonuçlar tüm ağlara genellenemez.

## 8. Planlanan Çalışmalar

1. Yerel yeniden kalibrasyon: eşik ve kalibratörün dağıtım ağından toplanan etiketsiz benign trafikle uyarlanması ve işletim noktasının geri kazanılıp kazanılmadığının ölçülmesi.
2. Az örnekli hedef uyarlaması: 100–1.000 etiketli hedef akış mevcutsa son katmanların yeniden eğitilmesi ve kazanımın ölçülmesi.
3. Özellik harmonizasyonu: UNSW'nin augmented sürümünün incelenmesi ve header uzunluğu, subflow alanları ile initial-window sıfırları gibi ölçüm artefaktlarının normalize edilmesi.
4. Taşınabilir özellik seti: kaynak veriden seçilen beş özellikli lojistik modelin 2017→UNSW ROC-AUC değerini 0,400'den 0,711'e çıkarması, ancak bunu yalnızca yaklaşık %3 FPR bütçesinde başarması nedeniyle düşük katılıklı dağıtım için uygunluğunun test edilmesi.
5. Füzyon arayüzü: `FlowScorer` olasılığının metin sınıflandırıcısıyla ortak veri üzerinde doğrulanması; çünkü kalibrasyon yalnızca doğrulama dağılımı altında anlamlıdır.

## 9. Sonuç

Bu çalışma, aynı dağılım içinde güçlü bir ağ akışı sınıflandırıcısının farklı ağ ortamlarına güvenilir biçimde aktarılamadığını göstermiştir. Kalibre edilmiş Random Forest, kronolojik test kümesinde F1 0,900 ve ROC-AUC 0,997 değerlerine ulaşmakta; günler arası testte de F1 0,834 ve ROC-AUC 0,965 ile güçlü kalmaktadır. Ancak LODO protokolünde ROC-AUC değerleri 0,5'in altına düşmektedir; bu, modelin hedef ortamda rastgeleden daha kötü sıralama ürettiği anlamına gelir. Alan kayması; ölçüm ve özellik çıkarım farkları, farklı benign protokol karışımı, saldırı ailesi dağılımı ve 77 özelliğin 24'ünün yön değiştirmesiyle açıklanmaktadır. Yalnızca benign veriyle eğitilen EFC temel çizgisi de aynı başarısızlığı göstermiştir. Bu nedenle model aynı dağılım içinde güçlü bir dedektör olarak değerlendirilmekte, ancak dağıtımdan önce yerel trafikle yeniden kalibre edilmesi veya yeniden eğitilmesi gerekmektedir. En umut verici pratik yön, dağıtım ortamından toplanan etiketsiz benign trafikle eşik/kalibrasyon uyarlaması ve mümkünse az sayıda etiketli hedef akışla ince ayardır.

<!-- pagebreak -->

## Kaynaklar

1. Breiman, L. (2001). Random Forests. *Machine Learning*, 45(1), 5–32.
2. Canadian Institute for Cybersecurity. (2018). *CSE-CIC-IDS2018: A Realistic Cyber Defense Dataset*. University of New Brunswick.
3. Moustafa, N., & Slay, J. (2015). UNSW-NB15: A Comprehensive Data Set for Network Intrusion Detection Systems. *Proceedings of the 2015 Military Communications and Information Systems Conference (MilCIS)*, 1–6.
4. Sharafaldin, I., Lashkari, A. H., & Ghorbani, A. A. (2018). Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization. *Proceedings of the 4th International Conference on Information Systems Security and Privacy (ICISSP)*, 108–116.
