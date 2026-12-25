"""Türkçe istekleri ve sözün duygusunu yerel Ollama ile ayarlara çevirir."""
import json
import re
import urllib.error
import urllib.request

from soz import kucult
from tarzlar import DUYGULAR, TARZLAR, VOKALLER

OLLAMA = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen2.5-coder:7b"


class OllamaHatasi(RuntimeError):
    pass


def _sor(mesajlar, sema, bellekte_tut=0, model=MODEL):
    govde = {"model": model, "stream": False, "format": sema,
             "keep_alive": bellekte_tut,  # 0: ekran kartını müzik modeline bırak
             "options": {"temperature": 0}, "messages": mesajlar}
    try:
        cevap = urllib.request.urlopen(urllib.request.Request(
            OLLAMA, json.dumps(govde).encode(),
            {"Content-Type": "application/json"}), timeout=120)
        return json.loads(json.load(cevap)["message"]["content"])
    except urllib.error.HTTPError as e:
        raise OllamaHatasi(f"Ollama hata verdi: {e.read().decode(errors='replace')[:200]}") from e
    except OSError as e:
        raise OllamaHatasi("Ollama'ya ulaşılamadı. Ollama uygulamasını açıp tekrar dene.") from e
    except (ValueError, KeyError) as e:
        raise OllamaHatasi("Ollama'nın cevabı okunamadı, tekrar dene.") from e


def bellegi_bosalt(*modeller):
    """Müzik modeline yer açmak için sohbet modelini ekran kartından indirir."""
    for ad in modeller:
        try:
            urllib.request.urlopen(urllib.request.Request(
                OLLAMA.replace("/chat", "/generate"),
                json.dumps({"model": ad, "keep_alive": 0}).encode(),
                {"Content-Type": "application/json"}), timeout=15).read()
        except OSError:
            pass  # Ollama kapalıysa boşaltacak bir şey de yok


# ---------- söze göre öneri ----------
DUYGU_ORNEKLERI = [
    ("Gittin, odam sessiz kaldı\nHer gece adını sayıklarım", "hüzün, özlem, ayrılık"),
    ("Yıkılsın bu duvarlar\nSusmayacağım, korkmam sizden", "öfke, isyan"),
    ("Sıla uzak, yollar kar\nAnam ağlar, ben ağlarım", "memleket, gurbet, dert"),
    ("Eller havaya, gece bizim\nZıpla zıpla", "neşe, eğlence"),
    ("Düşsem de kalkarım yine\nSabah olacak elbet", "umut, güç"),
    ("Kalbim senin, gel sarıl bana", "aşk, romantik"),
    ("Eski mahalle, çocukluğum\nSiyah beyaz fotoğraflar", "nostalji, anılar"),
]


def oner(soz, bellekte_tut=0):
    """Sözün duygusunu bulur; o duyguya uyan 3 farklı (tarz, vokal) döndürür."""
    adlar = list(DUYGULAR)
    sema = {"type": "object", "required": ["duygu"],
            "properties": {"duygu": {"type": "string", "enum": adlar}}}
    duygu = _sor([
        {"role": "system", "content":
            "Türkçe şarkı sözünün baskın duygusunu seç: " + "; ".join(adlar)
            + ". Öfke yalnızca başkaldırı, kavga ve meydan okuma varsa seçilir."},
        *(m for soz_, d in DUYGU_ORNEKLERI for m in (
            {"role": "user", "content": soz_},
            {"role": "assistant", "content": json.dumps({"duygu": d}, ensure_ascii=False)})),
        {"role": "user", "content": soz[:2500]}], sema, bellekte_tut)["duygu"]
    return duygu, DUYGULAR[duygu]


# ---------- hız ve ton (kodla) ----------
_MIKTAR = r"(?:(biraz|az|hafif|çok|iyice)\s+)?(?:daha\s+)?"
_HIZ = re.compile(_MIKTAR + r"\b(hızl|yavaş)\w*")
_TON = re.compile(_MIKTAR + r"\b(kalın|pes\b|ince|tiz)\w*")
_RITIM = re.compile(r"ritm|ritim|beat|altyap|müzi\w* .*değiş|arka\w* .*değiş|baştan")
_CIKAR = re.compile(r"azalt|\bkıs\b|çıkar|kaldır|olmasın|istemiyorum|yerine|\bsil\b|\bsil\w* ")
_DOLGU = set("""ve ama bir biraz daha çok az hafif iyice olsun yap yapalım et lütfen
şarkı şarkıyı şarkının ses sesi sesini vokal vokali tempo tempoyu tempoyla hız hızı hızını
ton tonu tonunu şunu bunu onu""".split())


def _hiz_ton_ayikla(metin):
    tempo, ton = 1.0, 0
    if m := _HIZ.search(metin):
        oran = {"biraz": .06, "az": .06, "hafif": .06, "çok": .2, "iyice": .2}.get(m[1], .1)
        tempo = 1 + oran if m[2] == "hızl" else 1 - oran
    if m := _TON.search(metin):
        yarim = {"biraz": 1, "az": 1, "hafif": 1, "çok": 3, "iyice": 3}.get(m[1], 2)
        ton = yarim if m[2] in ("ince", "tiz") else -yarim
    if tempo == 1.0 and not ton:
        return tempo, ton, metin
    kalan = _TON.sub(" ", _HIZ.sub(" ", metin))
    anlamli = [k for k in re.findall(r"\w+", kalan) if k not in _DOLGU]
    return tempo, ton, " ".join(kalan.split()) if anlamli else ""


# ---------- tarz isteği ----------
SISTEM = """You edit the English style tags of a song. The request is in Turkish.
- ekle: at most 4 NEW English tags that fulfil the request. Always translate, never
  leave Turkish words. Add only what is asked. Do not add vocal gender.
- cikar: tags copied exactly from the current style that the user wants removed.
Glossary: duygu = emotion; hüzünlü = melancholic; keman = violin; kemençe = kemenche;
bağlama/saz = baglama; ney = ney flute; davul = drums; sert = aggressive, powerful;
sakin = calm; altyapı/arka müzik = instrumental backing; koro = choir;
hareketli = energetic; ritim = groove; şiir gibi = spoken word poetry; doğal = natural, live."""
ORNEKLER = [
    ("Current style: Turkish pop, grand piano\nRequest: duygu kat",
     {"ekle": ["deeply emotional sung melody", "swelling strings"], "cikar": []}),
    ("Current style: Turkish pop, grand piano\nRequest: gitar ekle piyanoyu çıkar",
     {"ekle": ["acoustic guitar"], "cikar": ["grand piano"]}),
    ("Current style: Turkish rock, live drums\nRequest: arkada koro olsun",
     {"ekle": ["choir backing vocals"], "cikar": []}),
]
SEMA = {
    "type": "object",
    "properties": {
        "ekle": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
        "cikar": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["ekle", "cikar"],
}
_VOKAL_ETIKETI = re.compile(
    r"vocal|singer|legato|sung|\bmale\b|\bfemale\b|duet|phrasing|vibrato|close-mic|belting|harmonies")


def _vokal_istegi(metin):
    kadin, erkek = "kadın" in metin, "erkek" in metin
    if "düet" in metin or (kadin and erkek):
        return "Düet"
    if not (kadin or erkek):
        return None
    guclu = re.search(r"güçlü|bağır", metin)
    if kadin:
        return "Kadın, güçlü" if guclu else "Kadın, içten ve nefesli"
    if re.search(r"buğulu|kalın|boğuk", metin):
        return "Erkek, buğulu"
    return "Erkek, güçlü" if guclu else "Erkek, yumuşak"


def _tarz_adi(metin):
    """'arabesk rap yap' gibi istekte hazır tarzın adını bulur (uzun ad önce)."""
    if not re.search(r"\byap|çevir|tarz|olsun", metin):
        return None
    for ad in sorted(TARZLAR, key=len, reverse=True):
        if re.search(rf"\b{re.escape(kucult(ad))}\b", metin):
            return ad
    return None


def istegi_yorumla(istek, mevcut, bellekte_tut=0):
    """-> tarz, tempo, ton, bastan (yeniden üret), duet"""
    metin = kucult(istek)
    vokal = _vokal_istegi(metin)
    tempo, ton, kalan = _hiz_ton_ayikla(metin)
    if vokal:
        ton = 0  # 'kalın erkek' vokal seçimidir, ayrıca ton kaydırılmaz
    tarz = _tarz_adi(kalan)
    etiketler = [e.strip() for e in mevcut.split(",") if e.strip()]
    if tarz:
        etiketler = [e for e in etiketler if _VOKAL_ETIKETI.search(e.lower())]
        etiketler = TARZLAR[tarz].split(", ") + etiketler
    elif re.sub(r"\b(kadın|erkek|söyle\w*|düet|ses\w*|vokal\w*|ve|olsun|bir)\b|\W", "", kalan):
        mesajlar = [{"role": "system", "content": SISTEM}]
        for soru, cevap in ORNEKLER:
            mesajlar += [{"role": "user", "content": soru},
                         {"role": "assistant", "content": json.dumps(cevap)}]
        mesajlar.append({"role": "user", "content":
                         f"Current style: {mevcut}\nRequest: {kalan}"})
        p = _sor(mesajlar, SEMA, bellekte_tut)
        if _CIKAR.search(kalan):  # kullanıcı istemedikçe hiçbir şey silinmez
            atilan = {str(c).strip().lower() for c in p["cikar"]}
            etiketler = [e for e in etiketler if e.lower() not in atilan]
        var = {e.lower() for e in etiketler}
        yeni = [str(e).strip() for e in p["ekle"]]
        etiketler = [e for e in yeni if e and e.isascii() and e.lower() not in var
                     and not re.search(r"\b(fe)?male\b|duet", e.lower())] + etiketler
    if vokal:
        etiketler = [e for e in etiketler if not _VOKAL_ETIKETI.search(e.lower())]
        etiketler += VOKALLER[vokal].split(", ")
    return {"tarz": ", ".join(etiketler), "tempo": tempo, "ton": ton,
            "bastan": bool(tarz or vokal or _RITIM.search(metin)),
            "duet": vokal == "Düet"}
