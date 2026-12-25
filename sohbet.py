"""Şarkıyı dinleyip konuşan yapımcı: isteği anlar, uygulanacak işlemi kendisi seçer.

Gemini açıkken mesaj, söz ve şarkının MP3'ü Google'a gider. Kapalıyken yerel
Gemma kullanılır; o şarkıyı duyamaz ve daha basit istekleri anlar.
"""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.request

import asistan
import kontrol
from soz import hece, kucult

YEREL = "gemma3:4b"
GEMINI = [os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
          os.environ.get("GEMINI_YEDEK_MODEL", "gemini-3.6-flash")]
EYLEMLER = ["yok", "vokal_yenile", "yeniden_uret", "yorumla", "satir_degistir",
            "eksik_tamamla", "hiz_ton"]
SEMA = {
    "type": "object",
    "properties": {
        "cevap": {"type": "string"},
        "eylem": {"type": "string", "enum": EYLEMLER},
        "ozet": {"type": "string"},
        "soz": {"type": "string"},
        "tarz": {"type": "string"},
        "vokal": {"type": "string"},
        "satir_no": {"type": "integer"},
        "yeni_satir": {"type": "string"},
        "tempo_yuzde": {"type": "integer"},
        "ton": {"type": "integer"},
    },
    "required": ["cevap", "eylem", "ozet", "soz", "tarz", "vokal"],
}
SISTEM = """Sen Şarkı Atölyesi'nin müzik yapımcısı ve söz yazarısın. Kullanıcıyla Türkçe, samimi ve kısa (en fazla 4 cümle) konuşursun. Kullanıcı teknik terim bilmez, yazımı dağınık olabilir: ne demek istediğini anla.
{duyma}

Bir eylem seçersin ve uygulama onu HEMEN yapar. İstek anlaşılıyorsa onay sorma, en uygun eylemi seç. Cevabında ne duyduğunu/anladığını ve şimdi ne yapacağını söyle; bitmiş gibi konuşma.

EYLEMLER
- vokal_yenile: MÜZİK AYNEN KALIR, yalnızca vokal yeniden söylenir. Kullanıcı müziği/arka planı beğenip vokali, söyleyişi, ritme oturmayı veya sözü beğenmediyse bunu seç. "vokal" ver; söz değişecekse "soz" ver. Bu eylemde söz en fazla {azami} satır olabilir, uzunsa özünü koruyup kısalt.
- yeniden_uret: müzik de vokal de baştan bestelenir. Tarz/çalgılar kökten değişecekse. "tarz" ver; söz değişecekse "soz" ver.
- yorumla: melodi korunur, düzenleme biraz değişir (çalgı ekle/çıkar, sertleştir, yumuşat). "tarz" ver.
- satir_degistir: tek satır değişir. "satir_no" (aşağıdaki numara) ve "yeni_satir" ver.
- eksik_tamamla: yutulan satırlar yeniden söyletilir.
- hiz_ton: yalnızca hız (tempo_yuzde, -20..20) veya ton (yarım ses, -4..4) değişir.
- yok: soru, sohbet, fikir isteme; ya da kullanıcı önce öneri görmek istiyorsa. Söz önerisini "soz" alanına da yaz.

KURALLAR
- "tarz": İngilizce, virgüllü, TAM tarif (tür, çalgılar, duygu, vokal). Mevcut tarifte istenmeyen değişiklik yapma.
- "vokal": İngilizce vokal tarifi. Şarkı gibi söylensin diye "fully sung melody, sustained legato notes, in tune" ekle. "spoken, breathy whisper, natural phrasing, narration" gibi konuşmaya iten sözler kullanma (kullanıcı şiir istemedikçe).
- "soz": bütün söz, [Verse 1], [Chorus] gibi başlıklarla, bölümler arasında boş satırla. Şarkıya oturması için bütün satırlar EŞİT heceli (7 veya 8), her bölüm 4 satır, kafiyeli olsun, nakarat akılda kalsın. Hece = ünlü sayısı; tek tek say. Kullanıcının anlamını, imgelerini ve kelimelerini koru, doğal Türkçe yaz.
- Sözü değiştirdiysen cevabında hangi satırları neden değiştirdiğini kısaca söyle.
- Akor, gitar veya kendisi çalıp söylemek isterse eylem yok; şarkının altındaki "🎸 Akorlarını çıkar" düğmesini söyle; oradaki "Vokalsiz" seçeneği şarkının fon müziğini verir.
- "ozet": işlemin en fazla 6 kelimelik Türkçe adı.

ŞARKI (V{no}, {sure:.0f} sn)
Tarz: {tarz}
Ezgi ölçümü: {ezgi} (0.70 ve üstü şarkı gibi, 0.60 altı konuşma gibi)
Söz (numara. satır [hece] durum):
{soz}"""


def gemini_var():
    return bool(os.environ.get("GEMINI_API_KEY"))


def azami_satir(kayit):
    """Müziğin üstüne rahat sığan satır sayısı, dördün katı (satır ~6,2 sn)."""
    return max(8, int(kayit["sure"] / 6.2) // 4 * 4)


def _soz_dokumu(kayit):
    rapor = kayit.get("rapor")
    kotu = set(kontrol.eksikler(rapor)) if rapor else set()
    cikti, no = [], 0
    for s in kayit["soz"].splitlines():
        if not s.strip():
            continue
        if s.strip().startswith("["):
            cikti.append(s.strip())
            continue
        no += 1
        durum = "YUTULDU" if no - 1 in kotu else "duyuluyor" if rapor else "kontrol edilmedi"
        zaman = ""
        if rapor and rapor["satirlar"][no - 1]["bas"] is not None:
            zaman = f" {rapor['satirlar'][no - 1]['bas']:.0f}. sn"
        cikti.append(f"{no}. {s.strip()} [{hece(s)}] {durum}{zaman}")
    return "\n".join(cikti)


def _sistem(kayit, duyuyor):
    return SISTEM.format(
        duyma=("Şarkının ses kaydı ilk mesajda sana verildi, gerçekten dinle: vokal müziğe "
               "oturuyor mu, konuşma gibi mi, çalgılar nasıl, nerede sorun var."
               if duyuyor else
               "Şarkıyı DUYAMIYORSUN; yalnızca aşağıdaki ölçümleri bil, duymuş gibi yapma."),
        azami=azami_satir(kayit), no=kayit["no"], sure=kayit["sure"], tarz=kayit["tarz"],
        ezgi=(kayit.get("rapor") or {}).get("ezgi", "ölçülmedi"), soz=_soz_dokumu(kayit))


def _gemini(sistem, gecmis, ses):
    parcalar = [{"inline_data": {"mime_type": "audio/mp3",
                                 "data": base64.b64encode(ses).decode()}},
                {"text": "Şu an konuştuğumuz şarkı bu."}]
    icerik = [{"role": "user", "parts": parcalar},
              {"role": "model", "parts": [{"text": "Dinledim, seni dinliyorum."}]}]
    for m in gecmis[-10:]:
        icerik.append({"role": "user" if m["role"] == "user" else "model",
                       "parts": [{"text": m["content"]}]})
    return gemini_cagir(sistem, icerik, SEMA)


def gemini_cagir(sistem, icerik, sema, azami=8192, dusunme="low", bekle=50):
    """Gemini'ye sorar, şemaya uyan JSON döndürür; yoğunsa yedek modele geçer."""
    govde = json.dumps({
        "system_instruction": {"parts": [{"text": sistem}]}, "contents": icerik,
        "generationConfig": {"responseMimeType": "application/json",
                             "responseJsonSchema": sema, "maxOutputTokens": azami,
                             "thinkingConfig": {"thinkingLevel": dusunme}},
    }).encode()
    hata = None
    for deneme, model in enumerate([*GEMINI, GEMINI[0]]):
        try:
            istek = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                govde, {"Content-Type": "application/json",
                        "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
            with urllib.request.urlopen(istek, timeout=bekle) as y:
                cevap = json.load(y)
            return json.loads("".join(p.get("text", "") for p in
                                      cevap["candidates"][0]["content"]["parts"]
                                      if not p.get("thought")))
        except urllib.error.HTTPError as e:
            hata = f"Gemini hatası {e.code}: {e.read().decode(errors='replace')[:200]}"
            if e.code not in (429, 500, 503):
                break
            time.sleep(1 + deneme)
        except (OSError, KeyError, IndexError, ValueError) as e:
            hata = f"Gemini'den cevap alınamadı ({type(e).__name__})"
    raise asistan.OllamaHatasi(hata)


def _soz_gecerli(soz):
    satirlar = kontrol.satirlar(soz or "")
    return len(satirlar) >= 4 and "[" in soz


def _soz_sorunu(kayit, p):
    """Söz değişikliği gerekirken söz yoksa ya da bozuksa nedenini söyler."""
    if p["eylem"] not in ("vokal_yenile", "yeniden_uret"):
        return ""
    soz, eski = p.get("soz") or "", len(kontrol.satirlar(kayit["soz"]))
    azami = azami_satir(kayit)
    if not _soz_gecerli(soz):
        sozden_bahsediyor = re.search(r"hece|sözleri|söz[üe]", kucult(p["cevap"] + p["ozet"]))
        if sozden_bahsediyor or (p["eylem"] == "vokal_yenile" and eski > azami):
            return "soz alanı boş kaldı."
        return ""
    if p["eylem"] == "vokal_yenile" and len(kontrol.satirlar(soz)) > azami:
        return f"söz {len(kontrol.satirlar(soz))} satır, en fazla {azami} olmalı."
    heceler = [hece(s) for s in kontrol.satirlar(soz)]
    hedef = max(set(heceler), key=heceler.count)
    bozuk = [f"'{s}' {h} hece" for s, h in zip(kontrol.satirlar(soz), heceler) if abs(h - hedef) > 1]
    return f"satırlar {hedef} heceli olmalı ama " + "; ".join(bozuk[:6]) if bozuk else ""


def _dogrula(kayit, p):
    """Modelin seçimini uygulanabilir hâle getirir; eksik bilgiyle işlem başlatmaz."""
    p = {"soz": "", "tarz": "", "vokal": "", "satir_no": 0, "yeni_satir": "",
         "tempo_yuzde": 0, "ton": 0, **{k: v for k, v in p.items() if v is not None}}
    p["soz"] = p["soz"].strip()
    if p["soz"] and not _soz_gecerli(p["soz"]):
        p["soz"] = ""
    n = len(kontrol.satirlar(kayit["soz"]))
    if p["eylem"] == "satir_degistir" and not (1 <= p["satir_no"] <= n and p["yeni_satir"].strip()):
        p["eylem"] = "yok"
    if p["eylem"] == "hiz_ton":
        p["tempo_yuzde"] = max(-20, min(20, p["tempo_yuzde"]))
        p["ton"] = max(-4, min(4, p["ton"]))
        if not p["tempo_yuzde"] and not p["ton"]:
            p["eylem"] = "yok"
    if p["eylem"] in ("yeniden_uret", "yorumla") and not p["tarz"].strip():
        p["tarz"] = kayit["tarz"]
    p["ozet"] = (p.get("ozet") or p["eylem"]).strip()[:60]
    return p


def konus(kayit, gecmis, ses=None):
    """gecmis: [{role, content}]; ses: MP3 baytları verilirse Gemini dinler."""
    if ses:
        sistem = _sistem(kayit, True)
        p = _gemini(sistem, gecmis, ses)
        if sorun := _soz_sorunu(kayit, p):
            ek = [{"role": "assistant", "content": json.dumps(p, ensure_ascii=False)},
                  {"role": "user", "content": f"[Uygulama denetimi] {sorun} Aynı eylemle, tam ve "
                                              "düzeltilmiş sözü soz alanına yazarak cevabı yinele."}]
            p = _gemini(sistem, gecmis + ek, ses)
        return _dogrula(kayit, p)
    mesajlar = [{"role": "system", "content": _sistem(kayit, False)}]
    mesajlar += [{"role": m["role"], "content": m["content"]} for m in gecmis[-8:]]
    p = asistan._sor(mesajlar, SEMA, "10m", model=YEREL)
    son = kucult(gecmis[-1]["content"])
    if re.search(r"okumu|okumad|yutu|atlam|eksik söyl", son):
        p["eylem"] = "eksik_tamamla"
    return _dogrula(kayit, p)
