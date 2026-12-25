"""Whisper ile satır satır söz kontrolü: hangi satır duyuluyor, kaçıncı saniyede?"""
import re
from difflib import SequenceMatcher
from pathlib import Path

import soz as sozler

WHISPER = Path(__file__).resolve().parent / "whisper"
SATIR_ESIK = 0.55  # satırın harflerinin bu kadarı duyulduysa söylenmiş sayılır
_UYDURMA = re.compile(r"altyazı|abone ol|izlediğiniz için", re.IGNORECASE)


def _duz(metin):
    return re.sub(r"\W+", "", sozler.kucult(metin))


def satirlar(soz):
    return [s.strip() for s in soz.splitlines()
            if s.strip() and not s.strip().startswith("[")]


def karsilastir(soz, parcalar):
    """parcalar: [(bas, son, metin)]. -> {puan, satirlar: [{soz, puan, bas, son}]}"""
    duyulan, zaman = "", []
    for bas, son, metin in parcalar:
        m = _duz(metin)
        zaman += [bas + (son - bas) * i / max(1, len(m)) for i in range(len(m))]
        duyulan += m
    liste = satirlar(soz)
    duz = [_duz(s) for s in liste]
    esleme = {}
    for b in SequenceMatcher(None, "".join(duz), duyulan, autojunk=False).get_matching_blocks():
        if b.size >= 3:
            esleme.update({b.a + i: b.b + i for i in range(b.size)})
    sonuc, konum = [], 0
    for ham, d in zip(liste, duz):
        yer = [esleme[i] for i in range(konum, konum + len(d)) if i in esleme]
        konum += len(d)
        sonuc.append({
            "soz": ham, "puan": round(len(yer) / max(1, len(d)), 2),
            "bas": round(zaman[yer[0]], 1) if yer else None,
            "son": round(zaman[yer[-1]], 1) if yer else None})
    toplam = sum(map(len, duz)) or 1
    return {"puan": round(len(esleme) / toplam, 2), "satirlar": sonuc}


def eksikler(rapor):
    return [i for i, s in enumerate(rapor["satirlar"]) if s["puan"] < SATIR_ESIK]


def dinle(yollar):
    """Her dosya için zaman damgalı parçalar döndürür, sonra ekran kartını boşaltır."""
    import gc

    import soundfile as sf
    import torch
    import torchaudio.functional as F
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    islemci = WhisperProcessor.from_pretrained(str(WHISPER))
    model = WhisperForConditionalGeneration.from_pretrained(
        str(WHISPER), torch_dtype=torch.float16).to("cuda")
    try:
        sonuc = []
        for yol in yollar:
            ses, hiz = sf.read(str(yol), dtype="float32", always_2d=True)
            mono = F.resample(torch.from_numpy(ses.mean(1)), hiz, 16000).numpy()
            girdi = islemci(mono, sampling_rate=16000, return_tensors="pt",
                            truncation=False, padding="longest",
                            return_attention_mask=True)
            ozellik, maske = girdi.input_features, girdi.attention_mask
            if ozellik.shape[-1] < 3000:
                girdi = islemci(mono, sampling_rate=16000, return_tensors="pt",
                                return_attention_mask=True)
                ozellik, maske = girdi.input_features, girdi.attention_mask
            with torch.inference_mode():
                cikti = model.generate(
                    ozellik.to("cuda", torch.float16), attention_mask=maske.to("cuda"),
                    language="tr", task="transcribe", return_timestamps=True,
                    return_segments=True, condition_on_prev_tokens=False)
            parcalar = []
            for p in cikti["segments"][0]:
                metin = islemci.decode(p["tokens"], skip_special_tokens=True).strip()
                if metin and not _UYDURMA.search(metin):
                    parcalar.append((float(p["start"]), float(p["end"]), metin))
            sonuc.append(parcalar)
        return sonuc
    finally:
        del model
        gc.collect()
        torch.cuda.empty_cache()


def denetle(yollar, sozler_):
    return [karsilastir(s, p) for s, p in zip(sozler_, dinle(yollar))]
