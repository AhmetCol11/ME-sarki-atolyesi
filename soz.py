"""Ham sözü modele uygun hâle getirme: akor ayıklama, kıta/nakarat, süre."""
import re
from collections import Counter

BASLIKLAR = {
    "ön nakarat": "Pre-Chorus", "nakarat": "Chorus", "chorus": "Chorus",
    "kıta": "Verse", "verse": "Verse", "köprü": "Bridge", "bridge": "Bridge",
    "giriş": "Intro", "intro": "Intro", "çıkış": "Outro", "outro": "Outro",
}
_BASLIK = re.compile(r"^\W*(?:\d+\W*)?(" + "|".join(BASLIKLAR) + r")\W*\d*\W*$")
_AKOR = r"[A-G](?:#|b)?(?:maj|min|dim|aug|sus|add|m)?\d*(?:/[A-G](?:#|b)?)?"
_AKOR_SATIRI = re.compile(rf"^(?:[\[(]?{_AKOR}[\])]?[\s\-|]*)+$")
_SATIR_ICI_AKOR = re.compile(rf"[\[(]{_AKOR}[\])]")
_SESLI = re.compile(r"[aeıioöuüâîû]")


def _akor_mu(satir):
    """Tek harfli satırda büyük harf aranır; birden çok akorda harf boyu önemsiz."""
    if _AKOR_SATIRI.match(satir):
        return True
    parcalar = satir.split()
    return len(parcalar) > 1 and all(
        re.fullmatch(_AKOR, p, re.IGNORECASE) for p in parcalar)


def kucult(metin):
    return metin.replace("İ", "i").replace("I", "ı").lower()


def hece(satir):
    return len(_SESLI.findall(kucult(satir)))


def _baslik(satir):
    m = _BASLIK.match(kucult(satir)) or _BASLIK.match(satir.lower())
    return BASLIKLAR[m[1]] if m else None


def _sade(satir):
    return " ".join(re.findall(r"\w+", kucult(satir)))


def _uzunu_bol(satir):
    """13 heceden uzun satırı, varsa virgülden, yoksa ortadan böler."""
    if hece(satir) <= 13:
        return [satir]
    kelimeler, toplam = satir.split(), hece(satir)
    if len(kelimeler) < 2:
        return [satir]

    def uzaklik(i):
        sapma = abs(hece(" ".join(kelimeler[:i])) - toplam / 2)
        return sapma - (3 if kelimeler[i - 1][-1] in ",;.!?" else 0)

    i = min(range(1, len(kelimeler)), key=uzaklik)
    return _uzunu_bol(" ".join(kelimeler[:i])) + _uzunu_bol(" ".join(kelimeler[i:]))


def _dortlukler(satirlar):
    gruplar = [satirlar[i:i + 4] for i in range(0, len(satirlar), 4)]
    if len(gruplar) > 1 and len(gruplar[-1]) == 1:  # tek satır yalnız kalmasın
        gruplar[-2:] = [gruplar[-2] + gruplar[-1]]
    return gruplar


def ton_bul(metin):
    """İlk akordan tonu çıkarır (Am -> A minor); akor yoksa boş döner."""
    for s in metin.splitlines():
        s = s.strip()
        if s and (_akor_mu(s) or _SATIR_ICI_AKOR.search(s)):
            m = re.search(r"([A-G](?:#|b)?)(m(?!aj))?", s)
            return f"{m[1]} {'minor' if m[2] else 'major'}"
    return ""


def hazirla(metin):
    """Ham metni [Verse]/[Chorus] etiketli, söylenebilir satırlara çevirir."""
    bloklar, blok = [], []  # blok: (başlık veya None, satırlar)
    baslik = None

    def kapat():
        nonlocal blok, baslik
        if blok:
            bloklar.append((baslik, blok))
            blok, baslik = [], None

    for ham in metin.splitlines():
        s = ham.strip()
        if s and _akor_mu(s):
            continue
        s = " ".join(_SATIR_ICI_AKOR.sub(" ", s).split())
        if not s:
            if not ham.strip():
                kapat()
            continue
        ad = _baslik(s) or (s[1:-1] if re.match(r"^\[.+\]$", s) else None)
        if ad:
            kapat()
            baslik = ad
        elif re.search(r"\w", s):
            blok.append(re.sub(r"(\w)\1{2,}", r"\1", s))
    kapat()
    if not bloklar:
        return ""

    if any(ad for ad, _ in bloklar):  # kullanıcı başlık yazmış: ona uy
        duzenli = []
        for ad, satirlar in bloklar:
            if ad is None and duzenli:
                duzenli[-1][1].extend(satirlar)
            else:
                duzenli.append((ad or "Verse", list(satirlar)))
    else:
        govde = [satirlar for _, satirlar in bloklar]
        if sum(len(b) for b in govde) / len(govde) < 2 or max(map(len, govde)) > 8:
            # her satır arasında boşluk var ya da hiç boşluk yok: yeniden grupla
            govde = _dortlukler([p for b in govde for s in b for p in _uzunu_bol(s)])
        else:  # tek satırlık blokları komşusuna ekle
            birlesik = []
            for b in govde:
                if birlesik and (len(b) == 1 or len(birlesik[-1]) == 1):
                    birlesik[-1] = birlesik[-1] + b
                else:
                    birlesik.append(b)
            govde = birlesik
        sayac = Counter(_sade(s) for b in govde for s in b if hece(s) > 2)
        tekrar = [sum(sayac[_sade(s)] > 1 for s in b) for b in govde]
        nakarat = [t * 2 > len(b) for t, b in zip(tekrar, govde)]
        if not any(nakarat) and len(govde) > 1:
            nakarat[tekrar.index(max(tekrar)) if any(tekrar) else 1] = True
        duzenli = [("Chorus" if n else "Verse", b) for n, b in zip(nakarat, govde)]

    parcalar, kita = [], 0
    for ad, satirlar in duzenli:
        if ad == "Verse":
            kita += 1
            ad = f"Verse {kita}"
        parcalar.append("\n".join([f"[{ad}]", *(p for s in satirlar for p in _uzunu_bol(s))]))
    return "\n\n".join(parcalar)


def duet_yap(soz):
    """Kıtaları erkek/kadın sırayla, nakaratı birlikte söyletir."""
    sira, cikti = 0, []
    for s in soz.splitlines():
        if m := re.match(r"^\[([^\]]+)\]$", s):
            if "chorus" in m[1].lower():
                s = f"[{m[1]} - male and female duet]"
            elif m[1].lower().startswith("verse"):
                s = f"[{m[1]} - {('male', 'female')[sira % 2]} vocal]"
                sira += 1
        cikti.append(s)
    return "\n".join(cikti)


def sure(soz, tempo_carpani=1.0):
    """Hece sayısına göre rahat söylenebilir süre (sn)."""
    toplam = sum(hece(s) for s in soz.splitlines() if not s.startswith("["))
    bolum = sum(s.startswith("[") for s in soz.splitlines())
    satir = sum(bool(s.strip()) and not s.startswith("[") for s in soz.splitlines())
    gereken = max(toplam / 2.3 + bolum * 2.5 + 15, satir * 4.6 + 8)
    return max(40, min(420, round(gereken / tempo_carpani)))


def kisa(soz):
    """Örnek için ilk kıta + ilk nakarat (yoksa ilk iki bölüm)."""
    bolumler = soz.split("\n\n")
    nakarat = next((b for b in bolumler[1:] if b.lower().startswith("[chorus")), None)
    return "\n\n".join([bolumler[0], nakarat] if nakarat else bolumler[:2])


def vokal_uygula(soz, duet):
    """Bölüm başlıklarındaki eski vokal notlarını siler, düet ise yenisini yazar."""
    soz = re.sub(r"^\[([^\]]+?) - [^\]]*\]$", r"[\1]", soz, flags=re.MULTILINE)
    return duet_yap(soz) if duet else soz


def onar(soz):
    """Eski sürümün satır satır böldüğü sözleri yeniden gruplar."""
    satirlar = [s for s in soz.splitlines() if s.strip()]
    baslik = sum(s.startswith("[") for s in satirlar)
    if baslik < 4 or (len(satirlar) - baslik) / baslik >= 2:
        return soz
    return hazirla("\n".join("" if s.startswith("[") else s for s in soz.splitlines()))
