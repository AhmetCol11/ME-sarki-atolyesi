"""Söz atölyesi: şiiri şarkı sözüne çevirir, akor ve ritim yazar, isteğe göre değiştirir.

Gemini kullanır (yalnızca metin gider, ses gitmez). Gemini yoksa akor ve ritim
hazır akor yürüyüşlerinden yerleştirilir; sözü değiştirme işlemleri çalışmaz.
"""
import json

import akor
import sohbet
from asistan import OllamaHatasi
from soz import hece, kucult

_DEFTER = {
    "type": "object",
    "properties": {
        "ad": {"type": "string"},
        "aciklama": {"type": "string"},
        "ton": {"type": "string"},
        "bpm": {"type": "integer"},
        "bolumler": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "ad": {"type": "string"},
                "ritim": {"type": "string", "enum": list(akor.RITIMLER)},
                "satirlar": {"type": "array", "items": {"type": "string"}},
            }, "required": ["ad", "ritim", "satirlar"]}},
        "degisen": {"type": "array", "items": {
            "type": "object",
            "properties": {"eski": {"type": "string"}, "yeni": {"type": "string"},
                           "neden": {"type": "string"}},
            "required": ["eski", "yeni", "neden"]}},
    },
    "required": ["ad", "aciklama", "ton", "bpm", "bolumler", "degisen"],
}
_UCLU = {
    "type": "object",
    "properties": {
        "teshis": {"type": "string"},
        "secenekler": {"type": "array", "minItems": 3, "maxItems": 3, "items": _DEFTER},
    },
    "required": ["teshis", "secenekler"],
}
_KURAL = """Deneyimli bir Türkçe söz yazarı ve gitaristsin. Kullanıcı gitarıyla çalıp söyleyecek; teknik terim bilmez. Türkçe, kısa ve sade yaz.

BİÇİM
- "satirlar": her satırda akorlar, değiştiği hecenin/kelimenin hemen önünde köşeli parantezle yazılır: "[Am]Belki bir gece [F]olur ya". Her satır akorla başlar, satır başına 1-2 akor.
- Bölüm adları: Verse 1, Verse 2, Pre-Chorus, Chorus, Bridge, Outro.
- Akorlar gitarda kolay açık akorlar olsun: Am, Em, Dm, E, C, G, D, A, F, Bm, Am7, Cadd9, Fmaj7, A7, D7, G7, B7. Tek tonda kal. Nakaratın yürüyüşü kıtadan farklı ve daha açık olsun.
- "ritim": sakin kıtada arpej veya yavaş kalıp, nakaratta daha dolu kalıp. Bir şarkıda 4/4 ile 3/4 (6/8, Vals) kalıplarını karıştırma.
- "bpm": sözün duygusuna uygun, 60-130.
- "ad": en fazla 5 kelime. "aciklama": en fazla 2 cümle, nasıl hissettirdiği ve nasıl söyleneceği."""
_SOZ_KURALI = """
SÖZ
- Bir bölümün satırları eşit heceli olsun (en fazla 1 fark). Hece = ünlü sayısı, tek tek say.
- Kıta anlatır, nakarat tek bir duyguyu söyler: kısa, vurucu, kolay ezberlenen, tekrar eden bir cümle (kanca) taşır. Nakaratın hece kalıbı kıtadan farklı olsun ki girdiği belli olsun.
- Nakaratta uzatılan satır sonları açık ünlüyle bitsin (-a, -e, -ı, -i) ki ses rahat uzasın.
- Kullanıcının anlamını, imgelerini, kelimelerini koru. Doğal ve devrik olmayan Türkçe; klişe ekleme, zorlama kafiye yapma.
- Bitirmeden önce her satırı yüksek sesle okur gibi denetle: yazım hatası, uydurma ek (süzip, birbirimiziniz gibi) veya anlamsız cümle varsa yeniden yaz.
- "degisen": değiştirdiğin önemli satırlar (en fazla 6), akorsuz; "neden" bir cümle."""


def _sor(gorev, metin, sema, dusunme="low"):
    return sohbet.gemini_cagir(
        gorev, [{"role": "user", "parts": [{"text": metin}]}], sema, 16384, dusunme, 60)


def _temizle(d):
    """Modelin yazdığı defteri çalınabilir hâle getirir."""
    d = {**d, "kapo": 0, "bpm": max(50, min(160, int(d.get("bpm") or 80)))}
    bolumler = []
    for b in d["bolumler"]:
        satirlar = [akor.ICTEN.sub(
            lambda m: f"[{akor.duzelt(m[1])}]" if akor.duzelt(m[1]) else "", s).strip()
            for s in b["satirlar"] if akor.akorsuz(s)]
        if satirlar:
            bolumler.append({"ad": b["ad"].strip("[]") or "Bölüm", "satirlar": satirlar,
                             "ritim": b["ritim"] if b["ritim"] in akor.RITIMLER else "Yavaş balad"})
    d["bolumler"] = bolumler
    if not akor.kullanilan(d):
        raise OllamaHatasi("Akor üretilemedi, tekrar dener misin?")
    return d


def hece_sorunlari(defter):
    """Bölümünün hece kalıbından 1'den fazla sapan satırlar."""
    sorun = []
    for b in defter["bolumler"]:
        n = [hece(akor.akorsuz(s)) for s in b["satirlar"]]
        hedef = max(sorted(set(n)), key=n.count)
        sorun += [f"{b['ad']}: '{akor.akorsuz(s)}' {h} hece, {hedef} olmalı"
                  for s, h in zip(b["satirlar"], n) if abs(h - hedef) > 1]
    return sorun


def sarkilastir(ham, istek=""):
    """Şiirden üç farklı şarkı sözü seçeneği: (teşhis, [defter, defter, defter])."""
    metin = akor.soz_metni({"bolumler": akor.coz(ham)})
    gorev = _KURAL + _SOZ_KURALI + """

GÖREV: Verilen şiiri şarkıya çevir. "teshis": bu hâliyle neden düz aktığını veya nerede takıldığını 2-3 cümleyle, satır göstererek söyle. Sonra BİRBİRİNDEN GERÇEKTEN FARKLI üç seçenek yaz:
1) Az dokunuş: sözü olabildiğince koru, yalnızca ritme uymayan satırları düzelt, en güçlü yeri nakarat yap.
2) Güçlü nakarat: kıtalar şiire yakın kalsın, nakarat akılda kalan yeni bir kancayla baştan yazılsın.
3) Yeni akış: farklı hece kalıbı, farklı ton ve ritim (örneğin 6/8), gerekiyorsa köprü ekle."""
    soru = f"ŞİİR:\n{metin}" + (f"\n\nİSTEĞİM: {istek}" if istek.strip() else "")
    c = _sor(gorev, soru, _UCLU, "medium")
    return c["teshis"], [_duzgun(_temizle(d)) for d in c["secenekler"][:3]]


def _duzgun(d):
    """Hecesi tutmayan satır çoksa bir kez düzelttirir; olmazsa eldekini verir."""
    sorun = hece_sorunlari(d)
    if len(sorun) < 2:
        return d
    try:
        yeni = _temizle(_sor(_KURAL + _SOZ_KURALI + "\n\nGÖREV: Yalnızca listelenen satırların "
                             "hecesini düzelt, gerisini aynen bırak. \"degisen\" listesini koru.",
                             json.dumps(d, ensure_ascii=False) + "\n\nSORUNLAR:\n" + "\n".join(sorun),
                             _DEFTER))
    except OllamaHatasi:
        return d
    return yeni if len(hece_sorunlari(yeni)) < len(sorun) else d


def degistir(defter, istek):
    """'Nakaratı daha umutlu yap' gibi bir isteği deftere uygular."""
    d = _temizle(_sor(
        _KURAL + _SOZ_KURALI + "\n\nGÖREV: Defteri kullanıcının isteğine göre değiştir. İstenmeyen "
        "hiçbir yeri değiştirme. \"aciklama\": ne yaptığını söyle.",
        json.dumps({k: v for k, v in defter.items() if k != "degisen"}, ensure_ascii=False)
        + f"\n\nİSTEĞİM: {istek}", _DEFTER))
    return {**d, "kapo": defter.get("kapo", 0)}


def _sozu_koru(asil, yeni):
    """Modelin akorlarını, kullanıcının sözüne harf değiştirmeden taşır."""
    sonuc = []
    duz = [s for b in yeni["bolumler"] for s in b["satirlar"]]
    n = 0
    for i, b in enumerate(asil):
        satirlar = []
        for s in b["satirlar"]:
            aday = duz[n] if n < len(duz) else ""
            n += 1
            if akor.satir_akorlari(s):  # kullanıcının akoru varsa ona dokunma
                satirlar.append(s)
            elif kucult(akor.akorsuz(aday)) == kucult(s):
                satirlar.append(aday)
            else:
                kelimeler, a = s.split(), akor.satir_akorlari(aday)[:2]
                for j, ad in reversed(list(enumerate(a))):
                    k = j * len(kelimeler) // len(a)
                    kelimeler[k] = f"[{ad}]" + kelimeler[k]
                satirlar.append(" ".join(kelimeler))
        ritim = yeni["bolumler"][min(i, len(yeni["bolumler"]) - 1)]["ritim"]
        sonuc.append({**b, "ritim": ritim, "satirlar": satirlar})
    return sonuc


_YURUYUS = {"Chorus": ["F", "G", "C", "Am"], "Bridge": ["Dm", "Am", "F", "E"]}


def _yerel(bolumler):
    """İnternetsiz yedek: La minör hazır yürüyüşler."""
    var = any(akor.satir_akorlari(s) for b in bolumler for s in b["satirlar"])
    sonuc = []
    for b in bolumler:
        nakarat = "horus" in b["ad"]
        y = _YURUYUS.get("Chorus" if nakarat else b["ad"], ["Am", "F", "C", "G"])
        sonuc.append({**b, "ritim": "Klasik pop" if nakarat else "Balad arpej",
                      "satirlar": b["satirlar"] if var else
                      [f"[{y[i % 4]}]{s}" for i, s in enumerate(b["satirlar"])]})
    d = {"ad": "Şarkım", "ton": "Am", "bpm": 76, "kapo": 0, "bolumler": sonuc, "degisen": [],
         "aciklama": "Hazır akor yürüyüşüyle yerleştirildi (Gemini kapalı)."}
    if var:
        d["ton"] = akor.kullanilan(d)[0]
    return d


def tamamla(ham, istek="", gemini=True):
    """Sözü değiştirmeden eksikleri yazar: akor yoksa akor, ritim ve tempo."""
    bolumler = akor.coz(ham)
    if not bolumler:
        raise OllamaHatasi("Önce sözünü yaz.")
    if not gemini:
        return _yerel(bolumler)
    var = any(akor.satir_akorlari(s) for b in bolumler for s in b["satirlar"])
    gorev = _KURAL + "\n\nGÖREV: Sözün TEK HARFİNİ bile değiştirme, satır ekleme, çıkarma. " + (
        "Akorları kullanıcı yazdı, onları koru; akorsuz satırlara aynı tona uyan akor ekle. "
        "Bu akorlara ve söze uyan ritmi ve hızı bul." if var else
        "Söze uyan akorları, ritmi ve hızı yaz.") + ' "degisen" boş liste olsun.'
    d = _temizle(_sor(gorev, json.dumps(bolumler, ensure_ascii=False)
                      + (f"\n\nİSTEĞİM: {istek}" if istek.strip() else ""), _DEFTER))
    return {**d, "bolumler": _sozu_koru(bolumler, d), "degisen": []}
