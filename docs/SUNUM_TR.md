# Ağ Akışı Tabanlı Saldırı Tespiti

## CIC-IDS2017 ve CIC-UNSW-NB15 Üzerinde Alan Kayması Analizi

<!-- pagebreak -->

## Özet

Bu çalışmada, ağ akışlarından benign/saldırı ayrımı yapan ikili bir sınıflandırıcı geliştirilmiş ve modelin farklı ağ ortamlarına aktarılabilirliği incelenmiştir. Model, CIC-IDS2017 ve CIC-UNSW-NB15 veri setlerinde eğitilmiş; CSE-CIC-IDS2018 ise dış test olarak kullanılmıştır. Aynı özellik vektörüne sahip tekrarlar eğitimden önce silinmiş, böylece veri sızıntısı önlenmiştir.

Aynı dağılım içinde Random Forest güçlüdür: kronolojik testte F1 **0.900**, ROC-AUC **0.997**; günler arası testte F1 **0.834**, ROC-AUC **0.965** elde edilmiştir. Buna karşılık leave-one-dataset-out (LODO) protokolünde model karşıt genelleşmektedir: 2017→UNSW yönünde ROC-AUC **0.400**, F1 **0.085**, yanlış pozitif oranı **%63.34**; UNSW→2017 yönünde ROC-AUC **0.492**, F1 **0.000** olmuştur.

Alan kaymasının başlıca nedenleri; farklı özellik çıkarım/ölçüm hatları, farklı benign protokol karışımı ve farklı saldırı ailesi dağılımıdır. 77 özelliğin **24'ü** 2017 ile UNSW arasında işaret değiştirmektedir. Örneğin DoS için `bwd_packet_length_std` korelasyonu 2017'de **+0.92**, UNSW'de **−0.37** olmuştur. Küçük ve kaynak veriden seçilen 5 özellikli lojistik model, 2017→UNSW yönünde ROC-AUC'yi **0.711**'e, F1'i **0.648**'e çıkarmıştır; ancak bu kazanç **%3.05 FPR** seviyesindedir ve **%1 FPR**'da recall sıfırdır.

## 1. Problem ve Motivasyon

Ağ tabanlı saldırı tespit sistemleri (IDS), ham paketler yerine genellikle akış (flow) kayıtları üzerinde çalışır. Bir akış; kaynak/hedef adresi, port, protokol, süre, paket sayısı ve paket boyu istatistikleri gibi özetlerle temsil edilir. Bu çalışmada amaç, tamamlanmış bir akışın benign mi yoksa saldırı mı olduğunu tahmin etmektir.

Temel araştırma sorusu şudur: **Aynı dağılım içinde başarılı olan bir model, etiket görmediği farklı bir ağ ortamında da güvenilir midir?** Bu soru, gerçek dağıtımda modelin her müşteri ağı için yeniden eğitilip eğitilmeyeceğini belirlediği için kritiktir.

Katkılar:

- Tekrarları temizleyen ve zaman/zamanlar arası/LODO protokollerini birlikte raporlayan bir değerlendirme hattı.
- Alan kaymasını yalnızca AUC ile değil, özellik-eylem korelasyonu ve saldırı ailesi bazında analiz etme.
- Küçük, kaynak veriden seçilen bir özellik setinin LODO'yu kısmen iyileştirdiğini gösterme.

## 2. Veri Setleri ve Ön İşleme

| Veri seti       | Rol      |   Ham satır | Tekilleştirme sonrası | Saldırı oranı |
| --------------- | -------- | ----------: | --------------------: | ------------: |
| CIC-IDS2017     | kaynak   |       2.10M |                 1.71M |         %16.9 |
| CIC-UNSW-NB15   | kaynak   |       3.54M |                 1.90M |          %4.2 |
| CSE-CIC-IDS2018 | dış test | 4.00M örnek |                 4.00M |          %5.5 |

CIC-IDS2017 ve CIC-UNSW-NB15 aynı özellik şemasına getirilmiştir: 76 CICFlowMeter istatistiği ve taşıma protokolü olmak üzere **77 özellik**. `BENIGN`/`Benign` etiketleri 0; diğer tüm etiketler, `- Attempted` varyantları dahil, 1 kabul edilmiştir.

Aynı 77 özellik vektörüne sahip satırlar eğitim öncesinde tekilleştirilmiştir. Çelişkili etikete sahip tekrar grupları atılmıştır. Bu adım önemlidir: ham veride CIC-IDS2017 için **%18.4**, UNSW için **%46.2** tekrar vardır. Tekrarlar tutulursa aynı akış hem eğitim hem test tarafında yer alabilir.

## 3. Yöntem

Model, 150 ağaçlı bir Random Forest'tır (`max_depth=25`, `min_samples_leaf=50`, `max_leaf_nodes=16384`, `class_weight="balanced_subsample"`). Eksik değerler `-999.0` sentinel'i ile doldurulur; bu, scikit-learn sürümüne bağlı NaN davranışından kaçınmak içindir.

Olasılıklar validation kümesinde isotonic regression ile kalibre edilir. Varsayılan eşik, validation üzerinde en iyi F1'i veren eşiktir; ayrıca %1 ve %0.1 FPR eşikleri raporlanır.

Değerlendirme protokolleri:

- **Kronolojik:** her kaynak dosyanın ilk %70'i eğitim, sonraki %15'i validation, son %15'i test.
- **Günler arası:** 2017'de Pazartesi–Çarşamba eğitim, Perşembe validation, Cuma test; UNSW'de 22 Ocak / 17 Şubat / 18 Şubat.
- **LODO:** kaynak verinin train+test satırları eğitim, kaynak validation satırları kalibrasyon/eşik; hedef verinin test günü değerlendirme.
- **Dış test:** CSE-CIC-IDS2018'den dosya başına 400.000 satırlık örnek.

LODO'da hedef etiketler hiçbir zaman eğitim, kalibrasyon veya eşik seçimi için kullanılmamıştır.

## 4. Deneysel Sonuçlar

| Deney                     | ROC-AUC | PR-AUC |    F1 |    FPR |
| ------------------------- | ------: | -----: | ----: | -----: |
| RF — kronolojik           |   0.997 |  0.967 | 0.900 |  %1.40 |
| RF — günler arası         |   0.965 |  0.754 | 0.834 |  %6.49 |
| LODO — UNSW→2017          |   0.492 |  0.321 | 0.000 |  %2.02 |
| LODO — 2017→UNSW          |   0.400 |  0.061 | 0.085 | %63.34 |
| 2018 dış test — `rf_time` |   0.747 |  0.276 | 0.194 |  %0.07 |

Aynı dağılım içinde model güçlüdür. Günler arası testte FPR %6.49'a çıkar; bunun nedeni sıralama kaybından çok eşik/kalibrasyon kaymasıdır. LODO'da ise ROC-AUC 0.5'in altına düşer: model yalnızca zayıflamaz, hedefte **ters yönde** sıralama üretir.

2018 dış testinde brute force, infiltration ve portscan aileleri iyi sıralanırken (AUC 0.98–0.99), 2018'in flood aileleri (DoS Hulk, DDoS-HOIC) benign trafikten daha düşük skor almıştır. Bu, tek bir AUC'nin saldırı ailesi farkını gizlediğini gösterir.

## 5. Alan Kaymasının Nedenleri

Alan kayması tek bir nedene indirgenemez. Kanıtlar dört katmanı işaret etmektedir:

| Katman                     | Kanıt                                                                                                                                  |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Ölçüm / özellik çıkarımı   | `bwd_header_length` medyanı 16 vs 640; `subflow_*` alanları %95 vs %5 dolu; init-window sıfır oranı ~%40 vs %86; adversarial AUC 1.000 |
| Trafik / protokol karışımı | 2017 benign %59 UDP; UNSW benign %86.5 TCP; 2017 saldırıların %99.9'u TCP                                                              |
| Saldırı ailesi             | 2017 DDoS/DoS/Portscan; UNSW Exploits/Fuzzers/Reconnaissance; 24/77 özellik işaret değiştiriyor                                        |
| Zaman / testbed / label    | 2015 vs 2017; UNSW "augmented" dosya, %46.2 tekrar; prevalans %16.9 vs %4.2                                                            |

**Ölçüm katmanı** yapay ama baskındır. Header uzunluğunun 16 yerine 640 olması, akış toplama/özellik çıkarım versiyonlarının farklı olduğunu düşündürür. Subflow alanlarının UNSW'de neredeyse tamamen sıfır olması, aynı özelliğin farklı bir akış birleştirme mantığıyla üretildiğini gösterir. Adversarial doğrulama, veri seti kaynağını **AUC 1.0000** ile ayırmaktadır; en önemli ayırt ediciler bu ölçüm özellikleridir.

**Trafik/protokol karışımı** da büyüktür. 2017 benign trafiğinin %59'u UDP iken UNSW benign trafiğinin %86.5'i TCP'dir. 2017'de saldırıların %99.9'u TCP olduğu için model "TCP = saldırı" gibi bir kısa yol öğrenebilir. Bu kural UNSW'de çöker.

**Saldırı ailesi kayması** gerçek koşullu kaymadır. 2017 DDoS/DoS ağırlıklıyken UNSW Exploits/Fuzzers ağırlıklıdır. Aynı etiket farklı davranışı temsil eder.

## 6. Özellik Analizi

Binary etiketle korelasyon, 77 özelliğin **24'ünün** 2017 ile UNSW arasında işaret değiştirdiğini göstermektedir. En büyük ters dönüş geri yönlü paket boyu bloğundadır:

| Özellik                 |  2017 |  UNSW |  2018 |
| ----------------------- | ----: | ----: | ----: |
| `bwd_packet_length_std` | +0.92 | −0.37 | +0.51 |
| `fwd_seg_size_min`      | +0.63 | −0.69 | +0.98 |

2017'de DoS/DDoS saldırıları benign trafikten daha büyük paketler üretirken, UNSW'de Exploits/Fuzzers saldırıları benign trafikten daha küçük paketler üretmektedir. Model 2017'de "büyük paket = saldırı" öğrenir; UNSW'de bu kural ters çalışır.

Buna karşılık bazı özellikler kararlıdır: `fwd_init_win_bytes` (2017/UNSW/2018 için +0.63/+0.80/+0.89), `bwd_init_win_bytes` ve `fin_flag_count`. Saldırı ailesi bazında ise Portscan 2017/2018'de tutarlıdır; DoS'ta UNSW açık bir aykırıdır; DDoS 2017/2018'de aynı yöndedir.

![2017 ile UNSW arasında en çok değişen özellikler](../reports/sunum/figures/dumbbell_2017_vs_unsw_top12.png)

![DoS için özellik-eylem korelasyonu: 2017 ve 2018 aynı yönde, UNSW ters yönde](../reports/attack-type/figures/shared_dos.png)

## 7. Özellik Alt Kümesi Deneyi

Yalnızca 2017 verisiyle seçilen 5 özellikli lojistik model, 2017→UNSW yönünde belirgin bir iyileşme sağlamıştır:

| Özellik seti       | Model    | ROC-AUC | PR-AUC |    F1 |    FPR |
| ------------------ | -------- | ------: | -----: | ----: | -----: |
| `source_stable5`   | Lojistik |   0.711 |  0.446 | 0.648 |  %3.05 |
| `stable5` (oracle) | Lojistik |   0.708 |  0.140 | 0.000 |  %0.28 |
| `drop_reversed`    | Lojistik |   0.656 |  0.118 | 0.058 |  %5.06 |
| `full`             | Lojistik |   0.605 |  0.093 | 0.049 |  %9.27 |
| `full`             | RF       |   0.400 |  0.061 | 0.085 | %63.34 |

Seçilen özellikler: `syn_flag_count`, `bwd_packet_length_min`, `protocol`, `fwd_seg_size_min`, `packet_length_min`. Model, 42–44 seed'lerinde aynı özellikleri seçmiş; AUC 0.7107–0.7109, F1 0.639–0.648 aralığında kalmıştır.

Ancak kritik sınır vardır: kazanç **%3.05 FPR** seviyesindedir. Hedef **%1 FPR** için recall **0.000**'dır; ROC eğrisi ~%0.03 ile ~%3.05 FPR arasında sıçrama yapmaktadır. 10–20 özellikli modeller 5 özellikli modelden daha kötüdür. Bu nedenle "10–15 ortak özellik" hipotezi bu fold'da desteklenmemektedir.

![LODO 2017→UNSW özellik alt kümesi karşılaştırması](../reports/lodo-feature-ablation/figures/auc_by_feature_set.png)

## 8. EFC: Negatif Sonuç

Benign-only Energy-based Flow Classifier (EFC) ayrı bir deney olarak değerlendirilmiştir. Tek sınıflı model, 100.000 benign akışla eğitilmiş ve eşik kaynak validation benignlerinde %1 FPR'a ayarlanmıştır.

Sonuçlar olumsuzdur: LODO'da ROC-AUC **0.384** ve **0.378**, hedef benign FPR **%49–68**; 2018 dış testinde AUC **0.47–0.63**. EFC, supervised RF'den hem aynı dağılım içinde hem de alanlar arası geçişte daha zayıftır. Bu nedenle üretim yolu olarak reddedilmiş, negatif bir açık-küme baseline'ı olarak belgelenmiştir.

## 9. Sonuç ve Öneriler

1. **Aynı dağılım içinde RF üretim modeli olarak kalmalıdır.** Kronolojik testte F1 0.900 ve ROC-AUC 0.997 ile güçlüdür.
2. **Zero-shot çapraz-ağ kullanımı güvenli değildir.** LODO'da AUC 0.5'in altına düşmekte, 2018'de flood aileleri kaçırılmaktadır.
3. **5 özellikli lojistik model taşınabilir bir adaydır**, ancak yalnızca ~%3 FPR bütçesinde. %1 FPR zorunluysa yeterli değildir.
4. **En umut verici pratik yol yerel uyarlamadır:** dağıtım ortamından toplanan etiketsiz benign trafikle eşik/kalibrasyon; mümkünse 100–1.000 etiketli hedef akışla few-shot fine-tuning.
5. **Veri harmonizasyonu yapılmalıdır.** Özellikle UNSW'nin "augmented" Kaggle sürümü yerine resmî UNSW-NB15 dağılımı kontrol edilmeli; header/subflow/init-window gibi ölçüm artifact'ları normalize edilmelidir.
6. **%1 FPR zorunlu ve yerel veri yoksa**, bu veri setleriyle zero-shot çözüm iddia edilmemelidir; her ortam için yerel yeniden eğitim gerekir.

## 10. Sınırlılıklar

- Yalnızca iki kaynak veri seti ve bir dış veri seti kullanılmıştır; sonuçlar tüm ağlara genellenemez.
- UNSW dosyası "augmented" bir Kaggle sürümüdür ve %46.2 tekrar içerir; bu, kaymanın bir kısmını yapay olarak büyütebilir.
- 2018 örneği dosya başına 400.000 satırla dengelenmiştir; saldırı oranı doğal değildir.
- Model tamamlanmış akışları sınıflar; paket/payload incelemez.
- 5 özellikli modelin %1 FPR davranışı yetersizdir; %3 FPR kabul edilebilir mi sorusu uygulama kararıdır.

## Kaynaklar

- Sharafaldin, I., Lashkari, A. H., Ghorbani, A. A. (2018). Toward Generating a New Intrusion Detection Dataset and Intrusion Traffic Characterization. CIC-IDS2017.
- Moustafa, N., Slay, J. (2015). UNSW-NB15: A Comprehensive Data Set for Network Intrusion Detection Systems.
- CSE-CIC-IDS2018. Canadian Institute for Cybersecurity.
- Breiman, L. (2001). Random Forests. Machine Learning, 45, 5–32.
