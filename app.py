import os, json, time, re
from datetime import datetime
from flask import Flask, send_from_directory, request, jsonify
from google import genai
from google.genai import types

def env_oku():
    env_yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if os.path.exists(env_yol):
        with open(env_yol, encoding='utf-8') as f:
            for satir in f:
                if '=' in satir and not satir.strip().startswith('#'):
                    k, v = satir.strip().split('=', 1)
                    os.environ.setdefault(k.strip(), v.strip())

env_oku()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY)

KLASOR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
odalar = {}

hazir_sorular = [
    {"metin": "Türkiye'nin başkenti neresidir?", "secenekler": ["İstanbul", "Ankara", "İzmir", "Bursa"], "dogru": "Ankara"},
    {"metin": "Güneş sistemindeki en büyük gezegen hangisidir?", "secenekler": ["Mars", "Venüs", "Jüpiter", "Satürn"], "dogru": "Jüpiter"},
    {"metin": "İstiklal Marşı'nın şairi kimdir?", "secenekler": ["Namık Kemal", "Mehmet Akif Ersoy", "Ziya Gökalp", "Yahya Kemal"], "dogru": "Mehmet Akif Ersoy"}
]

def eski_odalari_temizle():
    simdi = time.time()
    for k in [k for k, v in odalar.items() if simdi - v.get('olusturma_zamani', simdi) > 7200]:
        del odalar[k]

def temizle_sik(metin):
    s = str(metin).strip().lower()
    return re.sub(r'^[a-d][\)\.\-\:\s]+', '', s).strip()

def log_ekle(kod, mesaj, gonderen=""):
    if kod in odalar:
        saat = datetime.now().strftime("%H:%M:%S")
        yeni_id = len(odalar[kod]['loglar']) + 1
        odalar[kod]['loglar'].append({'id': yeni_id, 'metin': f"[{saat}] {mesaj}", 'kisa': mesaj, 'gonderen': gonderen})

def aktif_modeller():
    try:
        liste = [m.name.replace('models/', '') for m in client.models.list() if 'generateContent' in (m.supported_actions or [])]
        tercihler = ['gemini-2.5-flash', 'gemini-2.0-flash', 'gemini-2.5-pro', 'gemini-1.5-flash']
        sirali = [m for m in tercihler if m in liste] + [m for m in liste if m not in tercihler]
        return sirali if sirali else tercihler
    except Exception:
        return ['gemini-2.5-flash', 'gemini-2.0-flash']

@app.after_request
def onbellek_kapat(yanit):
    yanit.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return yanit

@app.route('/')
def ana_sayfa():
    return send_from_directory(os.path.join(KLASOR, 'templates'), 'index.html')
@app.route('/oda_kur', methods=['POST'])
def oda_kur():
    eski_odalari_temizle()
    v = request.json
    kod = "".join(str(v['oda_kodu']).split())
    tam_isim = f"{v.get('hayvan', '🦊')} {v['isim'].strip()}"
    odalar[kod] = {
        'oda_adi': v['oda_adi'], 'kurucu': tam_isim, 'puanlar': {tam_isim: 0}, 'seriler': {tam_isim: 0},
        'son_gorulme': {tam_isim: time.time()},
        'istatistik': {tam_isim: {'max_seri': 0, 'hiz_toplam': 0, 'dogru': 0, 'yanlis': 0}},
        'sorular': list(hazir_sorular), 'aktif_soru': 0, 'durum': 'bekleme',
        'cevaplayanlar': [], 'soru_baslangic': 0, 'loglar': [], 'tepkiler': [],
        'olusturma_zamani': time.time()
    }
    log_ekle(kod, f"🚀 '{v['oda_adi']}' odası {tam_isim} tarafından kuruldu.")
    return jsonify({'basari': True, 'tam_isim': tam_isim})

@app.route('/odaya_katil', methods=['POST'])
def odaya_katil():
    eski_odalari_temizle()
    v = request.json
    kod = "".join(str(v['oda_kodu']).split())
    temel_isim = f"{v.get('hayvan', '🐼')} {v['isim'].strip()}"
    if kod in odalar:
        o = odalar[kod]
        tam_isim = temel_isim
        sayac = 2
        while tam_isim in o['puanlar']:
            tam_isim = f"{temel_isim} ({sayac})"
            sayac += 1
        if o['durum'] == 'bekleme':
            o['puanlar'][tam_isim] = 0
            o['seriler'][tam_isim] = 0
            o['son_gorulme'][tam_isim] = time.time()
            o['istatistik'][tam_isim] = {'max_seri': 0, 'hiz_toplam': 0, 'dogru': 0, 'yanlis': 0}
            log_ekle(kod, f"🐾 {tam_isim} odaya katıldı.")
            return jsonify({'basari': True, 'seyirci': False, 'oda_adi': o['oda_adi'], 'tam_isim': tam_isim, 'oyuncular': list(o['puanlar'].keys())})
        else:
            seyirci_ad = f"👀 {tam_isim}"
            log_ekle(kod, f"{seyirci_ad} seyirci olarak yayına bağlandı!")
            return jsonify({'basari': True, 'seyirci': True, 'oda_adi': o['oda_adi'], 'tam_isim': seyirci_ad, 'oyuncular': list(o['puanlar'].keys())})
    return jsonify({'basari': False, 'mesaj': f"'{kod}' kodu bulunamadı!"})

@app.route('/mesaj_gonder', methods=['POST'])
def mesaj_gonder():
    v = request.json
    kod = "".join(str(v.get('oda_kodu', '')).split())
    isim = str(v.get('isim', '')).strip()
    metin = str(v.get('metin', '')).strip()
    if kod in odalar and metin:
        log_ekle(kod, f"💬 {isim}: {metin}", gonderen=isim)
        return jsonify({'basari': True})
    return jsonify({'basari': False})

@app.route('/tepki_gonder', methods=['POST'])
def tepki_gonder():
    v = request.json
    kod = "".join(str(v.get('oda_kodu', '')).split())
    if kod in odalar:
        yeni_id = len(odalar[kod]['tepkiler']) + 1
        odalar[kod]['tepkiler'].append({'id': yeni_id, 'emoji': v.get('emoji', '🔥')})
    return jsonify({'basari': True})

@app.route('/joker_log', methods=['POST'])
def joker_log():
    v = request.json
    kod = "".join(str(v.get('oda_kodu', '')).split())
    if kod in odalar:
        log_ekle(kod, f"🃏 {v.get('isim')} '{v.get('joker')}' jokerini kullandı!")
    return jsonify({'basari': True})

def unvanlari_hesapla(o):
    ist = o.get('istatistik', {})
    rozetler = []
    if not ist:
        return rozetler
    en_hizli = max(ist.items(), key=lambda x: x[1]['hiz_toplam'])
    if en_hizli[1]['hiz_toplam'] > 0:
        rozetler.append(f"⚡ Işık Hızı: {en_hizli[0]}")
    en_seri = max(ist.items(), key=lambda x: x[1]['max_seri'])
    if en_seri[1]['max_seri'] >= 2:
        rozetler.append(f"🔥 Alev Ustası ({en_seri[1]['max_seri']}x): {en_seri[0]}")
    keskinler = [k for k, v in ist.items() if v['dogru'] > 0 and v['yanlis'] == 0]
    if keskinler:
        rozetler.append(f"🧠 Keskin Nişancı: {', '.join(keskinler)}")
    return rozetler

@app.route('/oda_durum/<kod>')
def oda_durum(kod):
    kod = "".join(str(kod).split())
    if kod not in odalar:
        return jsonify({'basari': False})
    o = odalar[kod]
    kim = request.args.get('isim', '').strip()
    simdi = time.time()
    if kim and kim in o['son_gorulme']:
        o['son_gorulme'][kim] = simdi
    if o['kurucu'] in o['son_gorulme'] and simdi - o['son_gorulme'][o['kurucu']] > 12:
        aktifler = [k for k, t in o['son_gorulme'].items() if simdi - t <= 12 and k != o['kurucu']]
        if aktifler:
            eski_kurucu = o['kurucu']
            o['kurucu'] = aktifler[0]
            log_ekle(kod, f"👑 {eski_kurucu} ayrıldı, oda yöneticiliği {o['kurucu']} oyuncusuna devredildi!")
    kalan = 30
    if o['durum'] == 'oyun':
        gecen = simdi - o['soru_baslangic']
        kalan = max(0, int(30 - gecen))
        if gecen >= 30:
            log_ekle(kod, f"⏰ {o['aktif_soru'] + 1}. sorunun süresi doldu, otomatik geçiliyor.")
            o['aktif_soru'] += 1
            o['cevaplayanlar'] = []
            o['soru_baslangic'] = simdi
            kalan = 30
            if o['aktif_soru'] >= len(o['sorular']):
                o['durum'] = 'bitti'
                log_ekle(kod, "🏆 Tüm sorular bitti, yarışma tamamlandı!")
    idx = o['aktif_soru']
    soru = o['sorular'][idx] if idx < len(o['sorular']) else None
    sirali = sorted(o['puanlar'].items(), key=lambda x: x[1], reverse=True)
    return jsonify({
        'basari': True, 'durum': o['durum'], 'oda_adi': o['oda_adi'], 'kurucu': o['kurucu'],
        'oyuncular': list(o['puanlar'].keys()), 'soru': soru, 'no': idx + 1,
        'toplam': len(o['sorular']), 'kalan': kalan, 'siralama': sirali,
        'soru_listesi': o['sorular'] if kim == o['kurucu'] else [],
        'unvanlar': unvanlari_hesapla(o) if o['durum'] == 'bitti' else [],
        'loglar': o['loglar'], 'tepkiler': o['tepkiler'][-10:]
    })
@app.route('/dosyadan_soru_uret', methods=['POST'])
def dosyadan_soru_uret():
    kod = "".join(request.form.get('oda_kodu', '').split())
    if kod not in odalar:
        return jsonify({'basari': False, 'mesaj': 'Oda süresi dolmuş, lütfen yeni oda kurun!'})
    dosya = request.files.get('dosya')
    if not dosya:
        return jsonify({'basari': False, 'mesaj': 'Dosya seçin!'})
    log_ekle(kod, f"🤖 '{dosya.filename}' dosyası yapay zekaya gönderildi...")
    veri, mime = dosya.read(), dosya.mimetype or 'application/pdf'
    istek = f'Bu belgedeki veya görseldeki bilgileri okuyup tam {request.form.get("sayi","5")} adet Türkçe çoktan seçmeli quiz sorusu hazırla. Şıkların başına A) B) koyma. SADECE JSON döndür: [{{"metin":"Soru?","secenekler":["Şık 1","Şık 2","Şık 3","Şık 4"],"dogru":"Doğru şıkkın tam metni"}}]'
    son_hata = "Model bulunamadı"
    for model_adi in aktif_modeller():
        try:
            yanit = client.models.generate_content(model=model_adi, contents=[types.Part.from_bytes(data=veri, mime_type=mime), istek], config=types.GenerateContentConfig(response_mime_type="application/json"))
            odalar[kod]['sorular'] = json.loads(yanit.text)
            log_ekle(kod, f"✅ Yapay zeka {len(odalar[kod]['sorular'])} adet yeni soru üretti.")
            return jsonify({'basari': True, 'sayi': len(odalar[kod]['sorular'])})
        except Exception as e:
            son_hata = str(e)
    return jsonify({'basari': False, 'mesaj': f'Hata: {son_hata}'})

@app.route('/konudan_soru_uret', methods=['POST'])
def konudan_soru_uret():
    v = request.json
    kod = "".join(str(v.get('oda_kodu', '')).split())
    if kod not in odalar:
        return jsonify({'basari': False, 'mesaj': 'Oda süresi dolmuş, lütfen yeni oda kurun!'})
    konu = str(v.get('konu', '')).strip()
    sayi = str(v.get('sayi', '5'))
    if not konu:
        return jsonify({'basari': False, 'mesaj': 'Lütfen bir konu yazın!'})
    log_ekle(kod, f"🧠 '{konu}' konusu yapay zekaya gönderildi...")
    istek = f"'{konu}' konusu hakkında tam {sayi} adet Türkçe çoktan seçmeli quiz sorusu hazırla. Şıkların başına A) B) koyma, dogru alanına doğru şıkkın tam metnini yaz. SADECE JSON döndür: [{{\"metin\":\"Soru?\",\"secenekler\":[\"Şık 1\",\"Şık 2\",\"Şık 3\",\"Şık 4\"],\"dogru\":\"Doğru şıkkın tam metni\"}}]"
    son_hata = "Model bulunamadı"
    for model_adi in aktif_modeller():
        try:
            yanit = client.models.generate_content(model=model_adi, contents=[istek], config=types.GenerateContentConfig(response_mime_type="application/json"))
            odalar[kod]['sorular'] = json.loads(yanit.text)
            log_ekle(kod, f"✅ Yapay zeka '{konu}' konusunda {len(odalar[kod]['sorular'])} soru hazırladı.")
            return jsonify({'basari': True, 'sayi': len(odalar[kod]['sorular'])})
        except Exception as e:
            son_hata = str(e)
    return jsonify({'basari': False, 'mesaj': f'Hata: {son_hata}'})

@app.route('/soru_sil', methods=['POST'])
def soru_sil():
    v = request.json
    kod = "".join(str(v.get('oda_kodu', '')).split())
    idx = int(v.get('index', -1))
    if kod in odalar and 0 <= idx < len(odalar[kod]['sorular']) and len(odalar[kod]['sorular']) > 1:
        silinen = odalar[kod]['sorular'].pop(idx)
        log_ekle(kod, f"🗑️ Kurucu bir soruyu çıkardı: '{silinen['metin'][:25]}...'")
        return jsonify({'basari': True})
    return jsonify({'basari': False, 'mesaj': 'En az 1 soru kalmalıdır!'})

@app.route('/baslat', methods=['POST'])
def baslat():
    kod = "".join(str(request.json['oda_kodu']).split())
    o = odalar[kod]
    o['durum'] = 'oyun'
    o['aktif_soru'] = 0
    o['cevaplayanlar'] = []
    o['soru_baslangic'] = time.time()
    log_ekle(kod, "🔥 Yarışma başlatıldı! 1. Soru yayında.")
    return jsonify({'basari': True, 'soru': o['sorular'][0], 'no': 1, 'toplam': len(o['sorular'])})

@app.route('/cevapla', methods=['POST'])
def cevapla():
    v = request.json
    kod = "".join(str(v['oda_kodu']).split())
    o = odalar[kod]
    oyuncu = " ".join(str(v['isim']).split())
    carpan = 2 if v.get('cift_puan') else 1
    anahtar = f"{oyuncu}_{len(o['cevaplayanlar'])}" if oyuncu in o['cevaplayanlar'] else oyuncu
    o['cevaplayanlar'].append(anahtar)
    soru = o['sorular'][o['aktif_soru']]
    hedef = next((k for k in o['puanlar'] if k == oyuncu), oyuncu)
    if hedef not in o['istatistik']:
        o['istatistik'][hedef] = {'max_seri': 0, 'hiz_toplam': 0, 'dogru': 0, 'yanlis': 0}
    kalan = max(0, int(30 - (time.time() - o['soru_baslangic'])))
    verilen = temizle_sik(v['cevap'])
    dogru_olan = temizle_sik(soru['dogru'])
    if verilen == dogru_olan or (len(dogru_olan) == 1 and str(v['cevap']).strip().lower().startswith(dogru_olan + ")")):
        yeni_seri = o['seriler'].get(hedef, 0) + 1
        o['seriler'][hedef] = yeni_seri
        o['istatistik'][hedef]['dogru'] += 1
        o['istatistik'][hedef]['hiz_toplam'] += kalan
        if yeni_seri > o['istatistik'][hedef]['max_seri']:
            o['istatistik'][hedef]['max_seri'] = yeni_seri
        kombo_bonus = (yeni_seri - 1) * 20 if yeni_seri >= 2 else 0
        kazanilan = ((100 + (kalan * 2)) * carpan) + kombo_bonus
        o['puanlar'][hedef] = o['puanlar'].get(hedef, 0) + kazanilan
        ek = f" | 🔥 {yeni_seri}x Seri (+{kombo_bonus} Kombo)" if yeni_seri >= 2 else ""
        log_ekle(kod, f"⚡ {hedef}, {o['aktif_soru'] + 1}. soruyu bildi (+{kazanilan} Puan){ek}.")
        return jsonify({'dogru': True, 'seri': yeni_seri, 'mesaj': f'🎉 Doğru! +{kazanilan} Puan{ek}'})
    o['seriler'][hedef] = 0
    o['istatistik'][hedef]['yanlis'] += 1
    log_ekle(kod, f"❌ {hedef}, {o['aktif_soru'] + 1}. soruya YANLIŞ cevap verdi.")
    return jsonify({'dogru': False, 'seri': 0, 'mesaj': f"Yanlış Cevap! Doğrusu: {soru['dogru']}"})

@app.route('/sonraki', methods=['POST'])
def sonraki():
    kod = "".join(str(request.json['oda_kodu']).split())
    o = odalar[kod]
    gecen = time.time() - o['soru_baslangic']
    if gecen < 30 and len(o['cevaplayanlar']) < len(o['puanlar']):
        return jsonify({'basari': False, 'mesaj': f'⚠️ Karşı taraf daha cevaplamadı ({len(o["cevaplayanlar"])}/{len(o["puanlar"])}), lütfen bekleyiniz!'})
    o['aktif_soru'] += 1
    o['cevaplayanlar'] = []
    o['soru_baslangic'] = time.time()
    if o['aktif_soru'] >= len(o['sorular']):
        o['durum'] = 'bitti'
        log_ekle(kod, "🏆 Yarışma tamamlandı! Şampiyon podyumda!")
    else:
        log_ekle(kod, f"➡ {o['aktif_soru'] + 1}. soruya geçildi.")
    return jsonify({'basari': True})

@app.route('/tekrar_oyna', methods=['POST'])
def tekrar_oyna():
    kod = "".join(str(request.json['oda_kodu']).split())
    if kod in odalar:
        o = odalar[kod]
        for k in o['puanlar']:
            o['puanlar'][k] = 0
            o['seriler'][k] = 0
            o['istatistik'][k] = {'max_seri': 0, 'hiz_toplam': 0, 'dogru': 0, 'yanlis': 0}
        o['aktif_soru'] = 0
        o['durum'] = 'bekleme'
        o['cevaplayanlar'] = []
        log_ekle(kod, "🔁 Kurucu yeni tur başlattı! Puanlar ve rozetler sıfırlandı.")
        return jsonify({'basari': True})
    return jsonify({'basari': False})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5018))
    app.run(host='0.0.0.0', port=port, debug=False)
