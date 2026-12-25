"""Akorlu söz: okuma, şema, ritim kalıbı, gitar sesi üretme ve şarkıdan akor bulma.

Defter (sayfa) biçimi:
{ad, ton, bpm, kapo, bolumler: [{ad, ritim, satirlar: ["[Am]Belki bir [F]gece"]}]}
"""
import html
import math
import re

import numpy as np

import soz as sozler

NOTA = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_BEMOL = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}
_AD = re.compile(r"^([A-Ga-g])(#|b)?(maj7|maj|min7|min|m7|m|M|7|sus2|sus4|sus|add9|dim|aug|6|9)?"
                 r"(?:/([A-Ga-g](?:#|b)?))?$")
ICTEN = re.compile(r"\[([^\]\s]{1,8})\]")

# Kalın Mi'den ince mi'ye perdeler; -1 çalınmaz.
PARMAK = {
    "C": "x32010", "D": "xx0232", "E": "022100", "F": "133211", "G": "320003",
    "A": "x02220", "B": "x24442", "Am": "x02210", "Bm": "x24432", "Dm": "xx0231",
    "Em": "022000", "A7": "x02020", "B7": "x21202", "C7": "x32310", "D7": "xx0212",
    "E7": "020100", "G7": "320001", "Am7": "x02010", "Dm7": "xx0211", "Em7": "022030",
    "Cmaj7": "x32000", "Fmaj7": "xx3210", "Gmaj7": "320002", "Dsus4": "xx0233",
    "Asus4": "x02230", "Esus4": "022200", "Dsus2": "xx0230", "Asus2": "x02200",
    "Cadd9": "x32030", "Gsus4": "320013",
}
_KALIP = {  # taşınabilir bare şekilleri: (Mi telinden, La telinden)
    "": ([0, 2, 2, 1, 0, 0], [-1, 0, 2, 2, 2, 0]),
    "m": ([0, 2, 2, 0, 0, 0], [-1, 0, 2, 2, 1, 0]),
    "7": ([0, 2, 0, 1, 0, 0], [-1, 0, 2, 0, 2, 0]),
    "m7": ([0, 2, 0, 0, 0, 0], [-1, 0, 2, 0, 1, 0]),
}
_TEL = [40, 45, 50, 55, 59, 64]  # boş tellerin MIDI notaları

# Harf başına bir sekizlik. D aşağı, U yukarı, - boş, B bas teli, 3/2/1 ince teller.
RITIMLER = {
    "Sakin tek vuruş": (4, "D-------", "Ölçü başında bir kez aşağı vur, çınlasın."),
    "Yavaş balad": (4, "D---D-DU", "Aşağı, aşağı, aşağı-yukarı. Acele etme."),
    "Klasik pop": (4, "D-DU-UDU", "Aşağı, aşağı-yukarı, yukarı-aşağı-yukarı. En yaygın kalıp."),
    "Hareketli": (4, "DUDUDUDU", "Bileğini durdurmadan aşağı-yukarı."),
    "Balad arpej": (4, "B3212321", "Vurma, tek tek çek: bas, sonra ince teller."),
    "6/8 arpej": (3, "B32123", "Altılı sallanan arpej: bas-3-2-1-2-3."),
    "6/8 vuruş": (3, "D--D-U", "Sallanan ritim: AŞAĞI, aşağı-yukarı."),
    "Vals": (3, "B-D-D-", "Bas, vur, vur (3/4)."),
}


# ---------- adlar ----------
def duzelt(ad):
    """'f' -> F, 'EM' -> Em, 'Bb' -> A#; akor değilse None."""
    m = _AD.match(ad.strip())
    if not m:
        return None
    kok = m[1].upper() + (m[2] or "")
    tur = {"M": "m", "min": "m", "min7": "m7", "maj": "", "sus": "sus4"}.get(m[3] or "", m[3] or "")
    return _BEMOL.get(kok, kok) + tur


def _ayir(ad):
    kok = ad[:2] if ad[1:2] == "#" else ad[:1]
    return NOTA.index(kok), ad[len(kok):]


def kaydir(ad, yarim):
    kok, tur = _ayir(ad)
    return NOTA[(kok + yarim) % 12] + tur


def parmaklar(ad):
    if ad in PARMAK:
        return [-1 if c == "x" else int(c) for c in PARMAK[ad]]
    kok, tur = _ayir(ad)
    if tur not in _KALIP:
        tur = "m" if tur.startswith("m") and not tur.startswith("maj") or tur == "dim" else ""
    mi, la = _KALIP[tur]
    f_mi, f_la = (kok - 4) % 12, (kok - 9) % 12
    sekil, f = (mi, f_mi) if f_mi <= f_la else (la, f_la)
    return [-1 if p < 0 else p + f for p in sekil]


def sema_svg(ad):
    """Akorun gitar klavyesindeki basılışı."""
    p = parmaklar(ad)
    basili = [x for x in p if x > 0]
    ilk = 1 if not basili or max(basili) <= 4 else min(basili)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 84 108" width="84" height="108" font-family="sans-serif">'
         f'<text x="42" y="13" text-anchor="middle" font-size="14" font-weight="700" fill="#999">{ad}</text>']
    for i in range(6):
        s.append(f'<line x1="{17 + i * 10}" y1="30" x2="{17 + i * 10}" y2="95" stroke="#999" opacity=".55"/>')
    for j in range(5):
        kalin = 3 if j == 0 and ilk == 1 else 1
        s.append(f'<line x1="17" y1="{30 + j * 16.2:.1f}" x2="67" y2="{30 + j * 16.2:.1f}" stroke="#999" stroke-width="{kalin}" opacity=".55"/>')
    if ilk > 1:
        s.append(f'<text x="1" y="42" font-size="10" fill="#999">{ilk}</text>')
    for i, x in enumerate(p):
        cx = 17 + i * 10
        if x == 0:
            s.append(f'<circle cx="{cx}" cy="23" r="3" fill="none" stroke="#999"/>')
        elif x < 0:
            s.append(f'<text x="{cx}" y="26" text-anchor="middle" font-size="9" fill="#999">×</text>')
        else:
            s.append(f'<circle cx="{cx}" cy="{30 + (x - ilk + .5) * 16.2:.1f}" r="4.4" fill="#e4572e"/>')
    return "".join(s) + "</svg>"


# ---------- okuma ----------
def satir_akorlari(satir):
    return [a for a in map(duzelt, ICTEN.findall(satir)) if a]


def akorsuz(satir):
    return " ".join(ICTEN.sub("", satir).split())


def _akor_satiri(satir):
    if not satir.strip() or not sozler._akor_mu(satir.strip()):
        return None
    bulunan = [(m.start(), duzelt(m[0].strip("[]()"))) for m in re.finditer(r"[^\s|\-]+", satir)]
    return [(yer, a) for yer, a in bulunan if a]


def coz(ham):
    """Akorları sözün üstünde ya da [Am] diye içinde yazılmış metni bölümlere çevirir."""
    adlar, cikti, bekleyen = [], [], []

    def im(ad):
        adlar.append(ad)
        return chr(0xE000 + len(adlar) - 1)  # söz temizliğinden bozulmadan geçer

    for satir in ham.splitlines():
        bulunan = _akor_satiri(satir)
        if bulunan is not None:
            bekleyen += bulunan
            continue
        satir = ICTEN.sub(lambda m: im(duzelt(m[1])) if duzelt(m[1]) else m[0], satir)
        if bekleyen and re.search(r"\w", satir) and not sozler._baslik(satir):
            kelimeler = list(re.finditer(r"\S+", satir))
            aralikli = len(bekleyen) > 1 and bekleyen[-1][0] > 3 * len(bekleyen) + 2
            for i, (yer, ad) in reversed(list(enumerate(bekleyen))):
                if aralikli:
                    k = min(kelimeler, key=lambda m: abs(m.start() - yer))
                else:
                    k = kelimeler[i * len(kelimeler) // len(bekleyen)]
                satir = satir[:k.start()] + im(ad) + satir[k.start():]
            bekleyen = []
        cikti.append(satir)
    if bekleyen and cikti:
        cikti[-1] += "".join(im(a) for _, a in bekleyen)
    duzenli = sozler.hazirla("\n".join(cikti))
    duzenli = re.sub("[\ue000-\uf8ff]", lambda m: f"[{adlar[ord(m[0]) - 0xE000]}]", duzenli)
    bolumler = []
    for blok in duzenli.split("\n\n"):
        satirlar = blok.splitlines()
        if satirlar:
            bolumler.append({"ad": satirlar[0].strip("[]"), "ritim": "Yavaş balad",
                             "satirlar": satirlar[1:]})
    return bolumler


def bolum_adi(ad):
    """'Verse 2' -> '2. kıta'; ekranda ve çıktıda Türkçe görünsün."""
    m = re.match(r"(Verse|Pre-Chorus|Chorus|Bridge|Intro|Outro)\b\s*(\d*)", ad)
    if not m:
        return ad
    tr = {"Verse": "Kıta", "Pre-Chorus": "Nakarata geçiş", "Chorus": "Nakarat",
          "Bridge": "Köprü", "Intro": "Giriş", "Outro": "Bitiş"}[m[1]]
    return f"{m[2]}. {tr.lower()}" if m[2] else tr


def soz_metni(defter):
    """Modele gidecek akorsuz, etiketli söz."""
    return "\n\n".join("\n".join([f"[{b['ad']}]", *map(akorsuz, b["satirlar"])])
                       for b in defter["bolumler"])


def kullanilan(defter):
    return list(dict.fromkeys(a for b in defter["bolumler"] for s in b["satirlar"]
                              for a in satir_akorlari(s)))


def kapo_uygula(defter, kapo):
    """Aynı tınıyı daha kolay basışlarla verir: akorları kapo kadar aşağı yazar."""
    fark = defter.get("kapo", 0) - kapo
    return {**defter, "kapo": kapo, "bolumler": [
        {**b, "satirlar": [ICTEN.sub(
            lambda m: f"[{kaydir(duzelt(m[1]), fark)}]" if duzelt(m[1]) else m[0], s)
            for s in b["satirlar"]]} for b in defter["bolumler"]]}


def plan_kapo(plan, fark):
    """Çalınan akorların adını yeni kapoya göre yazar; ses değişmez."""
    return {**plan, "olaylar": [{**o, "akor": kaydir(o["akor"], fark)} for o in plan["olaylar"]],
            "satirlar": [{**s, "satir": ICTEN.sub(
                lambda m: f"[{kaydir(duzelt(m[1]), fark)}]" if duzelt(m[1]) else m[0], s["satir"])}
                for s in plan["satirlar"]]}


def kapo_oner(defter):
    """En çok açık (kolay) akor veren kapo; fark yoksa kapo istemez."""
    def zorluk(kapo):
        return sum(a not in PARMAK or a in ("F", "Bm", "B")
                   for a in kullanilan(kapo_uygula(defter, kapo)))
    simdiki = zorluk(0)
    en = min(range(8), key=lambda k: (zorluk(k), k))
    return en if zorluk(en) < simdiki - 1 else 0


def duz_metin(defter):
    """Elle düzeltmek için: başlıklar ve akoru içinde satırlar."""
    return "\n\n".join("\n".join([f"[{b['ad']}]", *b["satirlar"]]) for b in defter["bolumler"])


def duz_oku(yazi, defter):
    """duz_metin çıktısının düzeltilmiş hâlini deftere geri yazar."""
    bolumler, eski = [], defter["bolumler"]
    for satir in yazi.splitlines():
        satir = satir.strip()
        m = re.fullmatch(r"\[([^\]]+)\]", satir)
        if m and not duzelt(m[1]):
            i = min(len(bolumler), len(eski) - 1)
            bolumler.append({"ad": m[1], "ritim": eski[i]["ritim"], "satirlar": []})
        elif satir:
            if not bolumler:
                bolumler.append({"ad": "Verse 1", "ritim": eski[0]["ritim"], "satirlar": []})
            bolumler[-1]["satirlar"].append(ICTEN.sub(
                lambda m: f"[{duzelt(m[1])}]" if duzelt(m[1]) else "", satir))
    return {**defter, "bolumler": [b for b in bolumler if b["satirlar"]]}


def _iki_satir(satir):
    """'[Am]Belki [F]gece' -> akor satırı ve altındaki söz satırı."""
    ust, alt, son = "", "", 0
    for m in ICTEN.finditer(satir):
        alt += satir[son:m.start()]
        son = m.end()
        if len(ust) > len(alt):
            alt += " " * (len(ust) - len(alt))
        ust = ust.ljust(len(alt)) + (duzelt(m[1]) or m[1]) + " "
    return ust.rstrip(), (alt + satir[son:]).rstrip()


def metin(defter):
    """Yazdırılabilir düz metin."""
    bas = [defter.get("ad") or "Şarkı", f"Ton: {defter.get('ton') or '-'}   Tempo: {defter['bpm']} BPM"
           + (f"   Kapo: {defter['kapo']}. perde" if defter.get("kapo") else ""), ""]
    for b in defter["bolumler"]:
        _, kalip, _ = RITIMLER[b["ritim"]]
        bas.append(f"[{bolum_adi(b['ad'])}]  ritim: {b['ritim']}  {' '.join(kalip)}")
        for s in b["satirlar"]:
            bas += [x for x in _iki_satir(s) if x]
        bas.append("")
    return "\n".join(bas)


# ---------- zaman çizelgesi ----------
def cizelge(defter, giris_olcu=2):
    """Her satırın ve akorun saniyesini hesaplar."""
    sekizlik = 30 / defter["bpm"]
    ilk = kullanilan(defter)[:1] or ["Am"]
    t, akor, olaylar, satirlar = 0.0, ilk[0], [], []

    def olcu_ekle(ad, ritim):
        nonlocal t
        boy = RITIMLER[ritim][0] * 2 * sekizlik
        olaylar.append({"bas": t, "son": t + boy, "akor": ad, "ritim": ritim})
        t += boy

    ilk_ritim = defter["bolumler"][0]["ritim"]
    giris = [a for s in defter["bolumler"][0]["satirlar"] for a in satir_akorlari(s)] or ilk
    for i in range(giris_olcu):
        olcu_ekle(giris[i % len(giris)], ilk_ritim)
    for b in defter["bolumler"]:
        for s in b["satirlar"]:
            akorlar = satir_akorlari(s)
            if not akorlar:
                akorlar = [akor]
            elif not s.lstrip().startswith("[") and olaylar:
                akorlar = [akor, *akorlar]
            olcu = max(len(akorlar), math.ceil(sozler.hece(akorsuz(s)) / 5.5), 1)
            bas = t
            for i in range(olcu):
                olcu_ekle(akorlar[i * len(akorlar) // olcu], b["ritim"])
            akor = akorlar[-1]
            satirlar.append({"bolum": b["ad"], "satir": s, "bas": bas, "son": t})
    olaylar.append({"bas": t, "son": t + 4 * sekizlik, "akor": ilk[0], "ritim": "Sakin tek vuruş"})
    return {"olaylar": olaylar, "satirlar": satirlar, "sure": t + 4 * sekizlik}


# ---------- gitar sesi ----------
HIZ = 48000
_tel_bellek = {}


def _tel(midi, saniye=3.0):
    """Karplus-Strong ile çekilmiş çelik tel."""
    if midi not in _tel_bellek:
        from scipy.signal import lfilter
        n = round(HIZ / (440 * 2 ** ((midi - 69) / 12)) - 0.5)
        r = np.random.default_rng(midi)
        x = np.zeros(int(HIZ * saniye))
        x[:n] = lfilter([0.45, 0.35, 0.2], [1], r.uniform(-1, 1, n))
        sonum = 0.5 * 0.9965
        a = np.zeros(n + 2)
        a[0], a[n], a[n + 1] = 1, -sonum, -sonum
        y = lfilter([1], a, x)
        y[-4800:] *= np.linspace(1, 0, 4800)
        _tel_bellek[midi] = (y / np.abs(y).max()).astype(np.float32)
    return _tel_bellek[midi]


def gitar(plan, bpm, kapo=0, metronom=False):
    """Çizelgeyi gitar kaydına çevirir: [örnek, 2] float32."""
    ses = np.zeros((int((plan["sure"] + 2.5) * HIZ), 2), np.float32)
    sekizlik = 30 / bpm
    r = np.random.default_rng(7)
    kesim = [o["son"] for o in plan["olaylar"]]

    def cal(midi, t, guc, tel, bitis):
        i, y = int(t * HIZ), _tel(midi)
        n = min(len(y), len(ses) - i, int((bitis - t) * HIZ) + 1200)
        if n <= 0:
            return
        y = y[:n] * guc
        k = min(1200, n)
        y[-k:] *= np.linspace(1, 0, k)
        sag = 0.4 + 0.04 * tel
        ses[i:i + n, 0] += y * (1 - sag)
        ses[i:i + n, 1] += y * sag

    for o, bitis in zip(plan["olaylar"], kesim):
        p = [(i, _TEL[i] + kapo + x) for i, x in enumerate(parmaklar(o["akor"])) if x >= 0]
        for j, c in enumerate(RITIMLER[o["ritim"]][1]):
            t = o["bas"] + j * sekizlik + r.uniform(0, .008)
            if c in "DU":
                dizi = p if c == "D" else p[::-1][:4]
                for s, (tel, midi) in enumerate(dizi):
                    cal(midi, t + s * .011, (.34 if j == 0 else .27 if c == "D" else .19)
                        * r.uniform(.9, 1.05), tel, bitis)
            elif c in "B321":
                tel, midi = p[0] if c == "B" else next(q for q in p[::-1] if q[0] <= 6 - int(c))
                cal(midi, t, .5 if c == "B" else .38, tel, bitis)
        if metronom:
            for j in range(0, len(RITIMLER[o["ritim"]][1]), 2):
                i = int((o["bas"] + j * sekizlik) * HIZ)
                z = np.arange(1400) / HIZ
                tik = np.sin(2 * np.pi * (1600 if j == 0 else 1100) * z) * np.exp(-z * 160) * .3
                ses[i:i + 1400] += tik[:len(ses[i:i + 1400]), None]
    return (ses / max(1.0, float(np.abs(ses).max()) / .85)).astype(np.float32)


# ---------- piyano ve yaylı ----------
def _piyano_notasi(midi, n):
    f = 440 * 2 ** ((midi - 69) / 12)
    t = np.arange(n) / HIZ
    y = np.zeros(n)
    for k in range(1, 13):
        fk = k * f * math.sqrt(1 + 4e-4 * k * k)  # tellerin hafif uyumsuzluğu
        if fk > 9000:
            break
        y += np.sin(2 * np.pi * fk * t + k) * np.exp(-t * (.7 + .35 * k + f / 500)) / k ** 1.35
    return y * np.minimum(1, t / .004)


def _yayli_notasi(midi, n):
    f = 440 * 2 ** ((midi - 69) / 12)
    t = np.arange(n) / HIZ
    y = np.zeros(n)
    titre = .004 * np.sin(2 * np.pi * 5.3 * t) * np.minimum(1, t / .6)
    for kay in (-.0025, 0, .003):
        faz = 2 * np.pi * f * (1 + kay) * (t + np.cumsum(titre) / HIZ)
        for k in range(1, 9):
            if k * f < 7000:
                y += np.sin(k * faz + kay * 900 * k) / k ** 1.5
    return y * np.minimum(1, t / .22)


def _sesler(ad):
    """Akoru orta bölgede sıkı basar: (bas notası, [üç/dört ses])."""
    kok, tur = _ayir(ad)
    bas = 36 + kok if kok >= 4 else 48 + kok
    ucuncu = 5 if "sus4" in tur else 2 if "sus2" in tur else (
        3 if tur.startswith("m") and not tur.startswith("maj") or tur == "dim" else 4)
    aralik = [0, ucuncu, 6 if tur == "dim" else 8 if tur == "aug" else 7]
    if "7" in tur:
        aralik.append(11 if "maj" in tur else 10)
    return bas, sorted(57 + (kok + a - 57) % 12 for a in aralik)


def klavye(plan, bpm, kapo=0, tur="Piyano"):
    """Çizelgeyi piyano ya da yaylı kaydına çevirir."""
    ses = np.zeros((int((plan["sure"] + 2.5) * HIZ), 2), np.float32)
    nota = _yayli_notasi if tur == "Keman" else _piyano_notasi
    sekizlik = 30 / bpm

    def cal(midi, t, uzunluk, guc, yer):
        i, n = int(t * HIZ), int((uzunluk + .25) * HIZ)
        n = min(n, len(ses) - i)
        if n <= 0:
            return
        y = nota(midi + kapo, n) * guc
        k = min(int(.25 * HIZ), n)
        y[-k:] *= np.linspace(1, 0, k)
        ses[i:i + n, 0] += y * (1 - yer)
        ses[i:i + n, 1] += y * yer

    for o in plan["olaylar"]:
        bas, sesler = _sesler(o["akor"])
        boy, kalip = o["son"] - o["bas"], RITIMLER[o["ritim"]][1]
        cal(bas, o["bas"], boy, .5, .45)
        if tur == "Keman":
            for j, m in enumerate(sesler):
                cal(m + (12 if j == len(sesler) - 1 else 0), o["bas"], boy, .3, .35 + .12 * j)
        elif "B" in kalip or kalip.count("-") > 5:  # sakin bölüm: kırık akor
            sira = [*sesler, *sesler[-2:0:-1]]
            for j in range(1, len(kalip)):
                cal(sira[(j - 1) % len(sira)], o["bas"] + j * sekizlik, boy - j * sekizlik, .27, .55)
        else:  # dolu bölüm: vuruşlarda akor
            for j in range(0, len(kalip), 2):
                for m in sesler:
                    cal(m, o["bas"] + j * sekizlik, 2 * sekizlik, .3 if j == 0 else .23, .55)
    return (ses / max(1e-6, float(np.abs(ses).max()) / .85)).astype(np.float32)


# ---------- şarkıdan akor bulma ----------
def bul(muzik):
    """[örnek, kanal] 48 kHz müzikten (bpm, ton, [{bas, son, akor}]) çıkarır."""
    import librosa

    y = librosa.resample(muzik.mean(1), orig_sr=HIZ, target_sr=22050)
    tempo, vurus = librosa.beat.beat_track(y=y, sr=22050, hop_length=512)
    tempo = float(np.atleast_1d(tempo)[0])
    renk = librosa.feature.chroma_cens(y=librosa.effects.harmonic(y), sr=22050, hop_length=512)
    sinir = np.unique(np.concatenate([[0], vurus, [renk.shape[1]]]))
    blok = np.stack([renk[:, a:b].mean(1) for a, b in zip(sinir[:-1], sinir[1:])], 1)
    blok /= np.linalg.norm(blok, axis=0) + 1e-9
    sablon = []
    for kok in range(12):
        for aralik in ((0, 4, 7), (0, 3, 7)):
            v = np.zeros(12)
            v[[(kok + a) % 12 for a in aralik]] = (1, .85, .9)
            sablon.append(v / np.linalg.norm(v))
    benzer = np.array(sablon) @ blok
    # Tonu bul: gam içi akorların toplam benzerliği en yüksek olan majör gam
    gamlar = [[2 * k, 2 * ((k + 5) % 12), 2 * ((k + 7) % 12), 2 * ((k + 2) % 12) + 1,
               2 * ((k + 4) % 12) + 1, 2 * ((k + 9) % 12) + 1] for k in range(12)]
    gam = max(range(12), key=lambda k: np.max(benzer[gamlar[k]], 0).sum())
    odul = np.full(24, -.06)
    odul[gamlar[gam]] = 0
    puan = (benzer + odul[:, None]) * 12
    n, yol = puan.shape[1], np.zeros(puan.shape, int)
    top = puan[:, 0].copy()
    for i in range(1, n):  # sık akor değişimini cezalandıran Viterbi
        en = int(np.argmax(top))
        kal = top >= top[en] - 2.2
        yol[:, i] = np.where(kal, np.arange(24), en)
        top = np.where(kal, top, top[en] - 2.2) + puan[:, i]
    d = [int(np.argmax(top))]
    for i in range(n - 1, 0, -1):
        d.append(yol[d[-1], i])
    d.reverse()
    zaman = librosa.frames_to_time(sinir, sr=22050, hop_length=512)
    ad = [NOTA[x // 2] + ("m" if x % 2 else "") for x in d]
    olaylar = []
    for i, a in enumerate(ad):
        if olaylar and olaylar[-1]["akor"] == a:
            olaylar[-1]["son"] = float(zaman[i + 1])
        else:
            olaylar.append({"bas": float(zaman[i]), "son": float(zaman[i + 1]), "akor": a})
    sayim = {a: ad.count(a) for a in set(ad)}
    major, minor = NOTA[gam], NOTA[(gam + 9) % 12] + "m"
    ton = minor if sayim.get(minor, 0) >= sayim.get(major, 0) else major
    while tempo > 115:  # yavaş şarkıda sekizlikler vuruş sanılabiliyor
        tempo /= 2
    return round(tempo), ton, olaylar


def sarkidan_defter(kayit, bpm, ton, olaylar):
    """Bulunan akorları, söz kontrolündeki zamanlarla satırlara yerleştirir."""
    satirlar = kayit["rapor"]["satirlar"]
    baslar = [s["bas"] for s in satirlar]
    for i in range(len(baslar)):  # duyulmayan satırın zamanını komşudan tahmin et
        if baslar[i] is None:
            baslar[i] = (baslar[i - 1] + 4) if i else 0.0
    baslar.append(kayit["sure"])
    yeni = []
    for i, s in enumerate(satirlar):
        a, b = baslar[i], max(baslar[i + 1], baslar[i] + .5)
        icinde = [o for o in olaylar if o["son"] > a + .4 and o["bas"] < b - .4]
        kelimeler = s["soz"].split()
        yerler = {}  # aynı kelimeye düşenlerden uzun süreni kalır
        for o in icinde:
            yer = max(0.0, (o["bas"] - a) / (b - a))
            j = min(len(kelimeler) - 1, int(yer * len(kelimeler)))
            sure = min(o["son"], b) - max(o["bas"], a)
            if j not in yerler or sure > yerler[j][0]:
                yerler[j] = (sure, o["akor"])
        for j, (_, ad) in yerler.items():
            kelimeler[j] = f"[{ad}]" + kelimeler[j]
        yeni.append(" ".join(kelimeler))
    bolumler, n = [], 0
    for blok in kayit["soz"].split("\n\n"):
        b = [x for x in blok.splitlines() if x.strip()]
        if not b:
            continue
        govde = b[1:] if b[0].startswith("[") else b
        bolumler.append({"ad": b[0].strip("[]") if b[0].startswith("[") else "Bölüm",
                         "ritim": "Klasik pop" if "horus" in b[0] else "Balad arpej",
                         "satirlar": yeni[n:n + len(govde)]})
        n += len(govde)
    plan = {"olaylar": olaylar, "sure": kayit["sure"], "satirlar": []}
    n = 0
    for b in bolumler:
        for s in b["satirlar"]:
            plan["satirlar"].append({"bolum": b["ad"], "satir": s, "bas": baslar[n],
                                     "son": baslar[n + 1]})
            n += 1
    return {"ad": f"V{kayit['no']}", "ton": ton, "bpm": bpm, "kapo": 0, "bolumler": bolumler}, plan


def fondan_defter(kayit, bpm, ton, olaylar):
    """Vokalsiz müziğe sözü ölçü başlarından eşit aralıkla dağıtır; söz yoksa akor dizisi."""
    satirlar = [s.strip() for s in kayit["soz"].splitlines()
                if s.strip() and not s.strip().startswith("[")]
    if satirlar:
        olcu, sure = 240 / bpm, kayit["sure"]
        her = max(1, int((sure - 4 * olcu) / olcu / len(satirlar)))
        while her > 1 and (2 + her * len(satirlar)) * olcu > sure:
            her -= 1
        adim = min(her * olcu, (sure - 2 * olcu) / len(satirlar))
        rapor = {"satirlar": [{"soz": s, "bas": 2 * olcu + i * adim} for i, s in enumerate(satirlar)]}
        return sarkidan_defter({**kayit, "rapor": rapor}, bpm, ton, olaylar)
    gruplar = [olaylar[i:i + 4] for i in range(0, len(olaylar), 4)]
    yazi = [" ".join(f"[{o['akor']}]·····" for o in g) for g in gruplar]
    defter = {"ad": f"V{kayit['no']}", "ton": ton, "bpm": bpm, "kapo": 0, "bolumler": [
        {"ad": "Akorlar", "ritim": "Klasik pop", "satirlar": yazi}]}
    return defter, {"olaylar": olaylar, "sure": kayit["sure"], "satirlar": [
        {"bolum": "Akorlar", "satir": y, "bas": g[0]["bas"], "son": g[-1]["son"]}
        for y, g in zip(yazi, gruplar)]}


# ---------- eşlik oynatıcısı ----------
def oynatici_html(defter, plan, mp3_b64):
    """Çalarken satırı ve akoru vurgulayan sayfa."""
    import json
    satirlar, onceki = [], None
    for i, s in enumerate(plan["satirlar"]):
        if s["bolum"] != onceki or (i and s["bas"] - plan["satirlar"][i - 1]["son"] > 8):
            satirlar.append(f'<h4>{html.escape(bolum_adi(s["bolum"]))}</h4>')
            onceki = s["bolum"]
        ust, alt = _iki_satir(s["satir"])
        satirlar.append(f'<div class="s" data-i="{i}"><pre class="a">{html.escape(ust) or " "}</pre>'
                        f'<pre>{html.escape(alt)}</pre></div>')
    veri = json.dumps({"s": [[x["bas"], x["son"]] for x in plan["satirlar"]],
                       "a": [[o["bas"], o["son"], o["akor"]] for o in plan["olaylar"]]})
    return f"""<style>
body{{margin:0;font-family:system-ui,sans-serif;color:#eee;background:#1d1c1a}}
#ust{{position:sticky;top:0;background:#1d1c1a;padding:8px 10px;border-bottom:1px solid #444;display:flex;gap:12px;align-items:center;flex-wrap:wrap}}
#akor{{font-size:34px;font-weight:700;color:#ff8a65;min-width:80px}}#sonra{{opacity:.7;min-width:90px}}
audio{{height:36px;flex:1;min-width:220px}}select{{background:#333;color:#eee;border:1px solid #555;border-radius:6px;padding:5px}}
#liste{{padding:4px 12px 60px}}h4{{margin:14px 0 2px;opacity:.65;font-weight:600}}
.s{{padding:3px 8px;border-radius:6px;cursor:pointer;border-left:3px solid transparent}}
.s.on{{background:#38322c;border-left-color:#ff8a65}}
pre{{margin:0;font:16px/1.3 Consolas,monospace;white-space:pre-wrap}}pre.a{{color:#ff8a65;font-weight:700}}
</style><div id="ust"><span id="akor">–</span><span id="sonra"></span>
<audio id="ses" controls src="data:audio/mp3;base64,{mp3_b64}"></audio>
<label>Hız <select id="hiz"><option value=".6">%60</option><option value=".75">%75</option>
<option value=".9">%90</option><option value="1" selected>%100</option></select></label></div>
<div id="liste">{''.join(satirlar)}</div><script>
const V={veri},ses=document.getElementById('ses'),D=[...document.querySelectorAll('.s')];let son=-1;
document.getElementById('hiz').onchange=e=>ses.playbackRate=+e.target.value;
D.forEach((d,i)=>d.onclick=()=>{{ses.currentTime=V.s[i][0];ses.play()}});
function ciz(){{const t=ses.currentTime,k=V.a.findIndex(a=>t>=a[0]&&t<a[1]);
if(k>=0){{document.getElementById('akor').textContent=V.a[k][2];
const n=V.a.slice(k+1).find(a=>a[2]!==V.a[k][2]);document.getElementById('sonra').textContent=n?'sonra '+n[2]:'';}}
let i=-1;V.s.forEach((s,j)=>{{if(t>=s[0]-.15)i=j}});
if(i!==son){{D.forEach((d,j)=>d.classList.toggle('on',j===i));if(i>=0)window.scrollTo({{top:D[i].offsetTop-150,behavior:'smooth'}});son=i}}
requestAnimationFrame(ciz)}}ciz();</script>"""
