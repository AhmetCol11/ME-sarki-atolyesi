"""Şarkı üretimi, düzenleme ve versiyon geçmişi."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import asistan
import ezgi
import kontrol
import soz as sozler

KOK = Path(__file__).resolve().parent
REPO = KOK / "ACE-Step-1.5"
CIKTI = KOK / "ciktilar"
CIKTI.mkdir(exist_ok=True)

_kilit = threading.Lock()  # ekran kartında aynı anda tek üretim


# ---------- geçmiş ----------
def gecmis():
    """Kayıtlı versiyonlar, en yeni başta."""
    kayitlar = []
    for yol in CIKTI.glob("*.json"):
        try:
            k = json.loads(yol.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (CIKTI / k.get("dosya", "")).is_file():
            kayitlar.append(k)
    return sorted(kayitlar, key=lambda k: (k["tarih"], k["no"]), reverse=True)


def _kaydet(kaynak_ses, bilgi):
    """Sesi FLAC (düzenleme için) ve MP3 (dinleme için) olarak geçmişe ekler."""
    kimlik = uuid.uuid4().hex[:10]
    flac, mp3 = CIKTI / f"{kimlik}.flac", CIKTI / f"{kimlik}.mp3"
    _ffmpeg("-i", kaynak_ses, flac)
    _ffmpeg("-i", kaynak_ses, "-b:a", "256k", mp3)
    kayit = {
        **bilgi,
        "id": kimlik,
        "no": max((k["no"] for k in gecmis()), default=0) + 1,
        "tarih": datetime.now().isoformat(timespec="seconds"),
        "dosya": mp3.name,
        "ana_dosya": flac.name,
        "sure": round(_sure(flac), 1),
    }
    (CIKTI / f"{kimlik}.json").write_text(
        json.dumps(kayit, ensure_ascii=False, indent=2), encoding="utf-8")
    return kayit


# ---------- ffmpeg ----------
def _ffmpeg(*args):
    s = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if s.returncode:
        raise RuntimeError(f"ffmpeg hatası: {s.stderr.strip()[-400:]}")


def _sure(yol):
    s = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(yol)], capture_output=True, text=True, check=True)
    return float(s.stdout)


# ---------- model ----------
KALITELI, HIZLI = "acestep-v15-sft", "acestep-v15-turbo"
TEKLI_SINIR = 95  # sn; 8 GB ekran kartında bundan uzunu ikişer üretilemez
KISA_SINIR = 150  # sn; daha kısa şarkılarda örnekler sözün tamamını söyler
KATMAN = "acestep-v15-base"  # hazır müziğin üstüne vokal ekleyebilen model
ADIM = {KALITELI: 50, HIZLI: 8, KATMAN: 50}
YIRTIK_ESIK = 1  # şarkıda bundan çok çatlama varsa yeni aday denenir
EZGI_ESIK = 0.65  # altı şarkıdan çok konuşma gibi duyuluyor
_yuklu = {"ad": None, "dit": None, "lm": None}


def _model(ad):
    """İstenen müzik modelini hazırlar; bellekte aynı anda tek model tutar."""
    if _yuklu["ad"] == ad:
        return _yuklu["dit"], _yuklu["lm"]
    import gc

    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    os.chdir(REPO)
    import torch
    from acestep import model_downloader

    # Dil modeli elle kuruldu; eksik diye ana model yeniden inmesin.
    model_downloader.MAIN_MODEL_COMPONENTS[:] = [
        c for c in model_downloader.MAIN_MODEL_COMPONENTS if "5Hz-lm" not in c]
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler

    _yuklu.update(ad=None, dit=None)
    gc.collect()
    torch.cuda.empty_cache()
    dit = AceStepHandler()
    mesaj, ok = dit.initialize_service(
        project_root=str(REPO), config_path=ad, device="cuda", offload_to_cpu=True)
    if not ok:
        raise RuntimeError(f"Müzik modeli yüklenemedi: {mesaj}")
    if _yuklu["lm"] is None:
        lm = LLMHandler()
        mesaj, ok = lm.initialize(
            checkpoint_dir=str(REPO / "checkpoints"),
            lm_model_path="acestep-5Hz-lm-0.6B",
            backend="pt", device="cuda", offload_to_cpu=True)
        if not ok:
            raise RuntimeError(f"Dil modeli yüklenemedi: {mesaj}")
        _yuklu["lm"] = lm
    _yuklu.update(ad=ad, dit=dit)
    return dit, _yuklu["lm"]


def _uret(model_adi, parametreler, adet, klasor):
    """`adet` aday üretir; uzun şarkıda bellek taşmasın diye teker teker."""
    sure = parametreler.get("duration") or _sure(parametreler["src_audio"])
    if adet > 1 and sure > TEKLI_SINIR:
        return [y for _ in range(adet) for y in _uret(model_adi, parametreler, 1, klasor)]
    import gc

    import torch
    dit, lm = _model(model_adi)
    from acestep.inference import (GenerationConfig, GenerationParams,
                                   generate_music)
    try:
        sonuc = generate_music(
            dit, lm,
            GenerationParams(inference_steps=ADIM[model_adi], shift=3.0,
                             vocal_language="tr", use_cot_caption=False,
                             **parametreler),
            GenerationConfig(batch_size=adet, audio_format="flac"),
            save_dir=str(klasor))
        if not sonuc.success:
            raise RuntimeError(sonuc.error or "Üretim başarısız oldu.")
        return [Path(a["path"]) for a in sonuc.audios]
    finally:
        sonuc = None
        gc.collect()
        torch.cuda.empty_cache()


def _denetle(yollar, sozler_):
    """Söz kontrolüne 'şarkı gibi mi' ve 'ses nerede yırtılıyor' ölçülerini ekler."""
    raporlar = kontrol.denetle(yollar, sozler_)
    for rapor, (e, yirtik) in zip(raporlar, ezgi.olc(yollar)):
        rapor["ezgi"], rapor["yirtik"] = e, yirtik
    return raporlar


def _sirala(adaylar):
    """Az eksik satır, az yırtılma, çok ezgi; yutulan satır 0,1, yırtılma 0,04 ezgi eder."""
    return sorted(adaylar, key=lambda a: (
        len(kontrol.eksikler(a[0])) * 0.1 + len(a[0].get("yirtik", [])) * 0.04 - min(a[0].get("ezgi", 0), 0.8), -a[0]["puan"]))


def _yeterli(rapor):
    return (not kontrol.eksikler(rapor) and rapor.get("ezgi", 0) >= EZGI_ESIK
            and len(rapor.get("yirtik", [])) <= YIRTIK_ESIK)


def _en_iyiler(model_adi, parametreler, klasor, tur=3):
    """Bütün satırlar duyulana kadar (en çok `tur` kez) aday üretir; en iyisi başta."""
    soz, adaylar = parametreler["lyrics"], []
    sure = parametreler.get("duration") or _sure(parametreler["src_audio"])
    adet = 1 if sure > TEKLI_SINIR else 2
    for _ in range(tur):
        yollar = _uret(model_adi, parametreler, adet, klasor)
        adaylar = _sirala(adaylar + list(zip(
            _denetle(yollar, [soz] * len(yollar)), yollar)))
        if _yeterli(adaylar[0][0]):
            break
    return adaylar


def _aralik(rapor, ilk, son, sure):
    """ilk..son satırlarının şarkıdaki yeri: komşu duyulan satırların arası."""
    satirlar, kotu = rapor["satirlar"], set(kontrol.eksikler(rapor))
    once = [s["son"] for i, s in enumerate(satirlar[:ilk]) if i not in kotu]
    sonra = [s["bas"] for i, s in enumerate(satirlar) if i > son and i not in kotu]
    bas = once[-1] if once else 0.0
    bit = sonra[0] if sonra else sure
    return max(0.0, bas - 0.2), min(sure, bit + 0.2)


def _cilala(aday, tarz, soz, klasor, sadakatler=(.75, .6)):
    """Bitmiş sesi kaliteli modelden hafifçe yeniden geçirir: vokal pürüzü azalır.

    Sadakat 1'e yaklaştıkça sese daha az dokunur. Satır kaybettiren ya da daha
    çok yırtılan sonuç kabul edilmez.
    """
    eski = aday[0]
    for sadakat in sadakatler:
        yollar = _uret(KALITELI, dict(
            task_type="cover", src_audio=str(aday[1]), caption=tarz, lyrics=soz,
            audio_cover_strength=1.0, cover_noise_strength=sadakat), 1, klasor)
        yeni = (_denetle(yollar, [soz])[0], yollar[0])
        if (len(kontrol.eksikler(yeni[0])) <= len(kontrol.eksikler(eski))
                and yeni[0]["ezgi"] >= eski["ezgi"] - .06
                and len(yeni[0]["yirtik"]) <= len(eski["yirtik"])):
            if aday[0] is eski or _sirala([aday, yeni])[0] is yeni:
                aday = yeni
        if not aday[0]["yirtik"] and aday[0] is not eski:
            break
    return aday


def guzellestir(kaynak):
    """Kayıtlı bir versiyonun vokalini cilalar."""
    with _is() as klasor:
        yol, soz = ses_yolu(kaynak), kaynak["soz"]
        rapor = _denetle([yol], [soz])[0]
        yeni = _cilala((rapor, yol), kaynak["tarz"], soz, klasor, (.75, .6, .5))
        if yeni[1] == yol:
            raise RuntimeError("Bu kaydı bozmadan daha iyi bir hâlini çıkaramadım. "
                               "Vokali yeniden söyletmek daha iyi sonuç verir.")
        return [_kaydet(yeni[1], _miras(
            kaynak, **_olcum(yeni[0]),
            islem=f"🧼 Cila, çatlak {len(rapor['yirtik'])} → {len(yeni[0]['yirtik'])}"))]


def _bolge_yenile(yol, bas, son, tarz, soz, klasor):
    yollar = _uret(KALITELI, dict(
        task_type="repaint", src_audio=str(yol), caption=tarz, lyrics=soz,
        repainting_start=bas, repainting_end=son, chunk_mask_mode="explicit"),
        2, klasor)
    return _sirala(list(zip(_denetle(yollar, [soz] * 2), yollar)))


def _onar(aday, tarz, soz, klasor, deneme=2):
    """Yutulan satırların olduğu aralığı yeniden söyletir; iyileşmezse eskisini korur."""
    for _ in range(deneme):
        rapor, yol = aday
        kotu = kontrol.eksikler(rapor)
        if not kotu:
            break
        ilk = son = kotu[0]
        while son + 1 in kotu:
            son += 1
        bas, bit = _aralik(rapor, ilk, son, _sure(yol))
        if bit - bas < max(3.0, 2.0 * (son - ilk + 1)):  # araya sığmaz: komşu satırları da kat
            bas, bit = _aralik(rapor, max(0, ilk - 1),
                               min(len(rapor["satirlar"]) - 1, son + 1), _sure(yol))
        if bit - bas < 3:
            break
        aday = _sirala([aday, *_bolge_yenile(yol, bas, bit, tarz, soz, klasor)])[0]
    return aday


@contextmanager
def _is():
    """Ekran kartını kilitler ve iş bitince silinen geçici klasör verir."""
    klasor = Path(tempfile.mkdtemp(prefix="sarki_"))
    try:
        with _kilit:
            asistan.bellegi_bosalt(asistan.MODEL, "gemma3:4b")
            yield klasor
    finally:
        shutil.rmtree(klasor, ignore_errors=True)


def _referans_hazirla(yol, klasor):
    hedef = klasor / "referans.wav"
    _ffmpeg("-i", yol, "-vn", "-ac", "2", "-ar", "48000", "-t", "360", hedef)
    return str(hedef)


# ---------- işlemler ----------
def ornekler(soz, secenekler, ton="", referans=None):
    """Her (ad, tarz, düet) için hızlı bir yorum. Uzun sözde yalnızca başı söylenir."""
    with _is() as klasor:
        ref = _referans_hazirla(referans, klasor) if referans else None
        uretilen = []
        for ad, tarz, duet in secenekler:
            tam = sozler.vokal_uygula(soz, duet)
            soylenen = tam if sozler.sure(tam) <= KISA_SINIR else sozler.kisa(tam)
            yollar = _uret(HIZLI, dict(
                task_type="text2music", caption=tarz, lyrics=soylenen, keyscale=ton,
                duration=float(sozler.sure(soylenen)), reference_audio=ref,
                thinking=True), 1, klasor)
            uretilen += [(ad, tarz, tam, soylenen, y) for y in yollar]
        raporlar = _denetle([u[4] for u in uretilen], [u[3] for u in uretilen])
        kayitlar = []
        for rapor, (ad, tarz, tam, soylenen, yol) in zip(raporlar, uretilen):
            kayitlar.append(_kaydet(yol, dict(
                islem=f"Örnek: {ad}", soz=soylenen, tam_soz=tam, tarz=tarz,
                anahtar=ton, ornek=True, ust=None, **_olcum(rapor))))
        return kayitlar


def tam_sarki(soz, tarz, ton="", referans=None, ust=None, islem="Tam şarkı",
              tempo=1.0, ton_kaydir=0):
    """Sözün tamamını kaliteli modelle söyletir, yutulan satırları onarır."""
    with _is() as klasor:
        ref = _referans_hazirla(referans, klasor) if referans else None
        adaylar = _en_iyiler(KALITELI, dict(
            task_type="text2music", caption=tarz, lyrics=soz, keyscale=ton,
            duration=float(sozler.sure(soz)), reference_audio=ref,
            thinking=True), klasor)
        return _bitir(adaylar, klasor, tempo, ton_kaydir, dict(
            islem=islem, soz=soz, tarz=tarz, anahtar=ton, ust=ust))


def yorumla(kaynak, tarz, istek, sadakat=0.6, tempo=1.0, ton_kaydir=0):
    """Melodiyi koruyarak yeniden söyletir. Kısa örnekte sözün tamamına geçer."""
    if sozu_eksik(kaynak):
        return tam_sarki(kaynak["tam_soz"], tarz, kaynak.get("anahtar", ""),
                         ses_yolu(kaynak), kaynak["no"], istek, tempo, ton_kaydir)
    with _is() as klasor:
        adaylar = _en_iyiler(KALITELI, dict(
            task_type="cover", src_audio=str(ses_yolu(kaynak)), caption=tarz,
            lyrics=kaynak["soz"], audio_cover_strength=sadakat), klasor, tur=2)
        if len(kontrol.eksikler(adaylar[0][0])) > 2:
            # yeniden yorum söz yutuyorsa: aynı ses karakteriyle baştan söylet
            adaylar = _sirala(adaylar + _en_iyiler(KALITELI, dict(
                task_type="text2music", caption=tarz, lyrics=kaynak["soz"],
                keyscale=kaynak.get("anahtar", ""),
                duration=float(sozler.sure(kaynak["soz"])),
                reference_audio=_referans_hazirla(ses_yolu(kaynak), klasor),
                thinking=True), klasor, tur=2))
        return _bitir(adaylar, klasor, tempo, ton_kaydir, _miras(
            kaynak, islem=istek, tarz=tarz))


def eksikleri_tamamla(kaynak):
    """Yutulan satırları yeniden söyletir; kısa örnekte sözün tamamını üretir."""
    if sozu_eksik(kaynak):
        return tam_sarki(kaynak["tam_soz"], kaynak["tarz"], kaynak.get("anahtar", ""),
                         ses_yolu(kaynak), kaynak["no"], "Sözün tamamı")
    with _is() as klasor:
        yol = ses_yolu(kaynak)
        rapor = kontrol.denetle([yol], [kaynak["soz"]])[0]
        if not kontrol.eksikler(rapor):
            raise RuntimeError("Kontrolde bütün satırlar duyuluyor. Sorunlu yeri aşağıdaki "
                               "bölüm yenilemeden saniyesiyle seçebilirsin.")
        yeni = _onar((rapor, yol), kaynak["tarz"], kaynak["soz"], klasor, deneme=3)
        if yeni[1] != yol:
            return _bitir([yeni], klasor, 1.0, 0, _miras(kaynak, islem="Eksik satırlar tamamlandı"),
                          onar=False)
    return tam_sarki(kaynak["soz"], kaynak["tarz"], kaynak.get("anahtar", ""),
                     ses_yolu(kaynak), kaynak["no"], "Baştan, eksiksiz söz")


def satir_degistir(kaynak, sira, yeni_satir):
    """Bir söz satırını değiştirir ve yalnızca o satırın yerini yeniden söyletir."""
    eski = kontrol.satirlar(kaynak["soz"])[sira]
    soz = _satir_yaz(kaynak["soz"], sira, yeni_satir)
    islem = f"Söz: {eski} → {yeni_satir}"
    if sozu_eksik(kaynak):
        tam = kaynak["tam_soz"].replace(eski, yeni_satir, 1)
        return tam_sarki(tam, kaynak["tarz"], kaynak.get("anahtar", ""),
                         ses_yolu(kaynak), kaynak["no"], islem)
    with _is() as klasor:
        yol = ses_yolu(kaynak)
        rapor = kontrol.denetle([yol], [kaynak["soz"]])[0]
        bas, son = _aralik(rapor, sira, sira, _sure(yol))
        if son - bas < 3:
            bas, son = max(0.0, bas - 1), min(_sure(yol), son + 1)
        adaylar = _bolge_yenile(yol, bas, son, kaynak["tarz"], soz, klasor)
        return _bitir(adaylar, klasor, 1.0, 0, _miras(
            kaynak, islem=islem, soz=soz, tam_soz=soz))


def _satir_yaz(soz, sira, yeni):
    satirlar, n = soz.splitlines(), -1
    for i, s in enumerate(satirlar):
        if s.strip() and not s.strip().startswith("["):
            n += 1
            if n == sira:
                satirlar[i] = yeni
    return "\n".join(satirlar)


def bolum_yenile(kaynak, bas, son, soz):
    """Yalnızca bas-son saniyeleri arasını yeniden üretir."""
    with _is() as klasor:
        adaylar = _bolge_yenile(ses_yolu(kaynak), float(bas), float(son),
                                kaynak["tarz"], soz, klasor)
        return _bitir(adaylar, klasor, 1.0, 0, _miras(
            kaynak, islem=f"Bölüm yenileme ({bas:.0f}-{son:.0f} sn)", soz=soz), onar=False)


def _girisli(muzik, sarki, sure):
    """Şarkının başına, müziğin vokalsiz girişini vuruşa denk gelecek yerden ekler."""
    import librosa
    import numpy as np

    mono = librosa.resample(muzik.mean(1), orig_sr=48000, target_sr=22050)
    vurus = librosa.beat.beat_track(y=mono, sr=22050, units="time")[1]
    olcu = vurus[::4]  # ilk vuruştan başlayıp dörder vuruş
    uygun = [t - vurus[0] for t in olcu if 4 <= t - vurus[0] <= sure + 1]
    kes = int((uygun[-1] if uygun else sure) * 48000)
    if kes < 4 * 48000:
        return sarki, 0.0
    g = 2400  # 50 ms yumuşak geçiş
    egri = np.linspace(0, 1, g)[:, None]
    ek = muzik[kes:kes + g] * (1 - egri) + sarki[:g] * egri
    return np.concatenate([muzik[:kes], ek, sarki[g:]]), kes / 48000


def _katman(muzik_yolu, iz, tarif, soz, klasor):
    """Hazır müziğin üstüne tek bir iz (vokal, bas, davul...) ürettirir."""
    return _uret(KATMAN, dict(
        task_type="lego", src_audio=str(muzik_yolu),
        instruction=f"Generate the {iz} track based on the audio context:",
        caption=tarif, lyrics=soz, repainting_start=0.0, repainting_end=-1.0,
        thinking=False, guidance_scale=7.0), 1, klasor)[0]


def _vokal_soylet(muzik, soz, vokal, hedef, klasor, tur=4, giris=0.0):
    """Verilen müziğin üstüne vokal adayları söyletir; en iyisi başta."""
    import numpy as np
    import soundfile as sf

    muzik_yolu = klasor / "muzik.flac"
    sf.write(muzik_yolu, np.clip(muzik, -1, 1), 48000)
    adaylar = []
    for i in range(tur):
        ham = _katman(muzik_yolu, "VOCALS", vokal, soz, klasor)
        yeni = ezgi.ayir([ham])[0][0]  # modelin sızdırdığı çalgıları at
        n = min(len(yeni), len(muzik))
        yeni = yeni[:n]
        guc = float(np.sqrt((yeni ** 2).mean()))
        if guc < 1e-3:
            continue
        karisim = muzik[:n] + yeni * (hedef / guc)
        if giris >= 5 and ezgi.giris_suresi(yeni) < giris / 2:
            karisim, _ = _girisli(muzik, karisim, giris)
        karisim = karisim * min(1.0, 0.95 / float(np.abs(karisim).max()))
        yol = klasor / f"karisim{i}.flac"
        sf.write(yol, karisim, 48000)
        adaylar = _sirala(adaylar + [(_denetle([yol], [soz])[0], yol)])
        if _yeterli(adaylar[0][0]):
            break
    return adaylar


# Akorları birebir çalan ana çalgılar -> cila tarifi
ANA_CALGI = {
    "Gitar": "acoustic guitar, steel strings",
    "Piyano": "expressive grand piano",
    "Keman": "solo violin and warm string ensemble",
}
# Sonradan üretilen ritim çalgıları: iz adı, tarif, ana çalgıya göre ses düzeyi
KATMANLAR = {
    "Bas": ("BASS", "warm electric bass, following the chords", .6),
    "Davul": ("DRUMS", "soft live drums, steady ballad groove", .55),
}


def _esit(ses, duzey=.1):
    import numpy as np
    return ses * (duzey / max(1e-6, float(np.sqrt((ses ** 2).mean()))))


def _altyapi(defter, plan, calgi, yanina, klasor):
    """Akorları ana çalgıyla birebir çalar, gerçekçi hâle getirir, ritim çalgılarını ekler."""
    import akor
    import numpy as np
    import soundfile as sf

    def cal(ad):
        if ad == "Gitar":
            return akor.gitar(plan, defter["bpm"], defter.get("kapo", 0))
        return akor.klavye(plan, defter["bpm"], defter.get("kapo", 0), ad)

    ek = [a for a in yanina if a in ANA_CALGI and a != calgi]
    ses = _esit(cal(calgi)) + sum(_esit(cal(a), .04) for a in ek)
    ham = klasor / "ham.flac"
    sf.write(ham, ses * min(1.0, .9 / float(np.abs(ses).max())), 48000)
    tarif = ", ".join([f"{ANA_CALGI[calgi]} leading", *(ANA_CALGI[a] for a in ek)])
    yol = _uret(KALITELI, dict(
        task_type="cover", src_audio=str(ham), lyrics="[Instrumental]",
        caption=f"{tarif}, emotional ballad, warm studio recording, instrumental",
        audio_cover_strength=1.0, cover_noise_strength=.4), 1, klasor)[0]
    muzik, _ = sf.read(str(yol), dtype="float32", always_2d=True)
    muzik = _esit(muzik)
    for ad in (a for a in yanina if a in KATMANLAR):
        iz, t, duzey = KATMANLAR[ad]
        # model bu izlere arada insan sesi karıştırıyor; yalnızca çalgı kısmı alınır
        ses = ezgi.ayir([_katman(yol, iz, t, "[Instrumental]", klasor)])[0][1]
        n = min(len(ses), len(muzik))
        if float(np.sqrt((ses ** 2).mean())) > 1e-3:
            muzik[:n] += _esit(ses[:n], .1 * duzey)
        tarif += ", " + t
    return muzik.astype(np.float32), tarif


def akorla_sarki(defter, vokal, yanina=(), calgi="Gitar"):
    """Defterdeki akorlarla şarkı yapar; `vokal` boşsa yalnızca fon müziği."""
    import akor
    import numpy as np
    import soundfile as sf

    plan, soz = akor.cizelge(defter), akor.soz_metni(defter)
    ad = (defter.get("ad") or "Akorlarım")[:40]
    with _is() as klasor:
        muzik, tarif = _altyapi(defter, plan, calgi, yanina, klasor)
        if not vokal:
            yol = klasor / "fon.flac"
            sf.write(yol, muzik * min(1.6, .95 / float(np.abs(muzik).max())), 48000)
            k = _kaydet(yol, dict(islem=f"🎹 {ad}, fon müziği ({calgi})", soz=soz,
                                  tarz=tarif + ", instrumental", anahtar="", ust=None,
                                  vokalsiz=True))
            _akor_yaz(k, defter, plan)
            return [k]
        adaylar = _vokal_soylet(muzik, soz, vokal, .11, klasor)
        if not adaylar:
            raise RuntimeError("Vokal üretilemedi, tekrar dener misin?")
        # Satır onarımı müziği de yeniden çizip akoru bozabilir; bu yüzden yalnızca cila.
        kayitlar = _bitir(adaylar, klasor, 1.0, 0, dict(
            islem=f"🎸 {ad} ({calgi})", soz=soz, tarz=f"{tarif}, {vokal}",
            anahtar="", ust=None), onar=False)
        for k in kayitlar:
            _akor_yaz(k, *_soze_yerlestir(k, defter, plan), muzik, klasor)
        return kayitlar


def fon_muzigi(soz, tarz, sure, ton="", referans=None):
    """Vokalsiz fon müziği besteler, gitar akorlarını ve sözün yerini de çıkarır."""
    import akor

    with _is() as klasor:
        ref = _referans_hazirla(referans, klasor) if referans else None
        yollar = _uret(KALITELI, dict(
            task_type="text2music", caption=tarz, lyrics="[Instrumental]", keyscale=ton,
            duration=float(sure), reference_audio=ref, thinking=True), 2, klasor)
        ayrik = ezgi.ayir(yollar)  # içine ses kaçmayanı seç
        i = min(range(len(yollar)), key=lambda i: float((ayrik[i][0] ** 2).mean())
                / (float((ayrik[i][1] ** 2).mean()) + 1e-9))
        oran = (float((ayrik[i][0] ** 2).mean())
                / (float((ayrik[i][1] ** 2).mean()) + 1e-9))
        if oran > .01:  # duyulur bir insan sesi kalmışsa çıkar
            import numpy as np
            import soundfile as sf
            sf.write(yollar[i], np.clip(ayrik[i][1], -1, 1), 48000)
        k = _kaydet(yollar[i], dict(islem="🎹 Fon müziği", soz=soz, tarz=tarz, anahtar=ton,
                                    ust=None, vokalsiz=True))
        _akor_yaz(k, *akor.fondan_defter(k, *akor.bul(sum(ayrik[i]))))
        return [k]


def _soze_yerlestir(kayit, defter, plan):
    """Çizelgedeki satır zamanlarını vokalin gerçekte girdiği anlarla değiştirir."""
    satirlar = [dict(s) for s in plan["satirlar"]]
    for s, r in zip(satirlar, kayit["rapor"]["satirlar"]):
        if r["bas"] is not None:
            s["bas"], s["son"] = r["bas"], r["son"]
    return defter, {**plan, "satirlar": satirlar}


def _akor_yaz(kayit, defter, plan, muzik=None, klasor=None):
    """Akor defterini ve (vokalliyse) vokalsiz altyapıyı kayda ekler."""
    import numpy as np
    import soundfile as sf

    altyapi = kayit["dosya"]
    if muzik is not None:
        ham = klasor / f"alt{kayit['id']}.flac"
        sf.write(ham, muzik * min(1.0, .95 / float(np.abs(muzik).max())), 48000)
        altyapi = f"{kayit['id']}_altyapi.mp3"
        _ffmpeg("-i", ham, "-b:a", "192k", CIKTI / altyapi)
    kayit["akor"] = {"defter": defter, "plan": plan, "altyapi": altyapi}
    (CIKTI / f"{kayit['id']}.json").write_text(
        json.dumps(kayit, ensure_ascii=False, indent=2), encoding="utf-8")


def akor_cikar(kaynak):
    """Bitmiş şarkının akorlarını, ritmini ve vokalsiz altyapısını çıkarır."""
    import akor

    with _is() as klasor:
        yol = ses_yolu(kaynak)
        if not kaynak.get("rapor"):
            kaynak.update(_olcum(_denetle([yol], [kaynak["soz"]])[0]))
        _, muzik = ezgi.ayir([yol])[0]
        _akor_yaz(kaynak, *akor.sarkidan_defter(kaynak, *akor.bul(muzik)), muzik, klasor)
    return kaynak


def vokal_yenile(kaynak, soz, vokal, islem, tur=4):
    """Müziği aynen korur; üstüne yeni bir vokal söyletir (söz de değişebilir)."""
    import numpy as np

    with _is() as klasor:
        eski_vokal, muzik = ezgi.ayir([ses_yolu(kaynak)])[0]
        if kaynak.get("vokalsiz"):  # fon müziğine ilk kez vokal ekleniyor
            muzik = muzik + eski_vokal
            hedef, giris = 1.1 * float(np.sqrt((muzik ** 2).mean())), 0.0
        else:
            hedef = float(np.sqrt((eski_vokal ** 2).mean())) or 0.08
            giris = ezgi.giris_suresi(eski_vokal)
        adaylar = _vokal_soylet(muzik, soz, vokal, hedef, klasor, tur, giris)
        if not adaylar:
            raise RuntimeError("Vokal üretilemedi, tekrar dener misin?")
        return _bitir(adaylar, klasor, 1.0, 0, _miras(
            kaynak, islem=islem, soz=soz, tam_soz=soz, vokalsiz=False,
            tarz=_vokalsiz_tarz(kaynak["tarz"]) + ", " + vokal))


def _vokalsiz_tarz(tarz):
    """Tariften vokal ve söyleyiş etiketlerini çıkarır."""
    return ", ".join(e.strip() for e in tarz.split(",") if not re.search(
        r"instrumental|vocal|singer|sung|legato|male|phrasing|close-mic|delivery|tender|in tune",
        e, re.IGNORECASE))


def sozu_eksik(kayit):
    """Kayıt, sözün yalnızca başını söyleyen kısa bir örnek mi?"""
    return bool(kayit.get("tam_soz")) and (
        len(kontrol.satirlar(kayit["tam_soz"])) > len(kontrol.satirlar(kayit["soz"])))


def ses_yolu(kayit):
    return CIKTI / kayit["ana_dosya"]


def _olcum(rapor):
    return {"puan": rapor["puan"], "rapor": rapor}


def _miras(kaynak, **yeni):
    alanlar = ("soz", "tam_soz", "tarz", "anahtar", "puan", "rapor", "vokalsiz")
    return {**{a: kaynak[a] for a in alanlar if a in kaynak},
            "ust": kaynak["no"], **yeni}


def _bitir(adaylar, klasor, tempo, ton_kaydir, bilgi, onar=True, cila=True):
    """En iyi adayı (gerekirse onararak) kaydeder; ikinciyi ancak o da sağlamsa ekler."""
    ilk = adaylar[0]
    if onar:
        ilk = _onar(ilk, bilgi["tarz"], bilgi["soz"], klasor)
        ilk = _cilala(ilk, bilgi["tarz"], bilgi["soz"], klasor)
    elif cila:
        ilk = _cilala(ilk, bilgi["tarz"], bilgi["soz"], klasor)
    secilen = [ilk] + [a for a in adaylar[1:2] if not kontrol.eksikler(a[0])]
    kayitlar = []
    for rapor, yol in secilen:
        if tempo != 1.0 or ton_kaydir:
            yol = _tempo_ton(yol, klasor / f"{yol.stem}_t.flac", tempo, ton_kaydir)
            rapor = _zamani_kaydir(rapor, tempo)
        kayitlar.append(_kaydet(yol, {**bilgi, **_olcum(rapor)}))
    return kayitlar


def _zamani_kaydir(rapor, tempo):
    return {**rapor, "satirlar": [
        {**s, **{a: round(s[a] / tempo, 1) for a in ("bas", "son") if s[a] is not None}}
        for s in rapor["satirlar"]],
        "yirtik": [(round(a / tempo, 2), round(b / tempo, 2))
                   for a, b in rapor.get("yirtik", [])]}


def _tempo_ton(girdi, cikti, tempo, ton):
    _ffmpeg("-i", girdi, "-af",
            f"rubberband=tempo={tempo:.4f}:pitch={2 ** (ton / 12):.6f}", cikti)
    return cikti


def hiz_ton(kaynak, tempo, ton_kaydir, istek):
    """Modeli çalıştırmadan hızı/tonu değiştirir."""
    klasor = Path(tempfile.mkdtemp(prefix="sarki_"))
    try:
        yol = _tempo_ton(ses_yolu(kaynak), klasor / "t.flac", tempo, ton_kaydir)
        return [_kaydet(yol, _miras(kaynak, islem=istek, **(
            _olcum(_zamani_kaydir(kaynak["rapor"], tempo)) if kaynak.get("rapor") else {})))]
    finally:
        shutil.rmtree(klasor, ignore_errors=True)
