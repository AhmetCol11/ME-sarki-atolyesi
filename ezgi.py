"""Vokali müzikten ayırıp ne kadar 'şarkı gibi' (notada duran) söylendiğini ölçer."""
import numpy as np


def ayir(yollar):
    """Her dosya için (vokal, müzik) döndürür: 48 kHz stereo, [örnek, kanal]."""
    import gc

    import soundfile as sf
    import torch
    import torchaudio.functional as F
    from torchaudio.pipelines import HDEMUCS_HIGH_MUSDB_PLUS as PAKET

    hiz, boy, gecis = PAKET.sample_rate, 10 * PAKET.sample_rate, PAKET.sample_rate
    model = PAKET.get_model().to("cuda").eval()
    sira = model.sources.index("vocals")
    try:
        cikti = []
        for yol in yollar:
            ses, kendi = sf.read(str(yol), dtype="float32", always_2d=True)
            if ses.shape[1] == 1:
                ses = ses.repeat(2, axis=1)
            dalga = F.resample(torch.from_numpy(ses.T), kendi, hiz)
            ort, sapma = dalga.mean(), dalga.std() + 1e-8
            dalga = (dalga - ort) / sapma
            n = dalga.shape[1]
            vokal, agirlik = torch.zeros(2, n), torch.zeros(n)
            for bas in range(0, n, boy - gecis):  # örtüşmeli, ek yeri duyulmasın
                parca = dalga[:, bas:bas + boy]
                with torch.inference_mode():
                    v = model(parca[None].to("cuda"))[0, sira].cpu()
                pencere = torch.ones(parca.shape[1])
                r = min(gecis, parca.shape[1])
                if bas:
                    pencere[:r] = torch.linspace(0.001, 1, r)
                if bas + boy < n:
                    pencere[-r:] *= torch.linspace(1, 0.001, r)
                vokal[:, bas:bas + boy] += v * pencere
                agirlik[bas:bas + boy] += pencere
            vokal /= agirlik.clamp(min=1e-6)
            cikti.append(tuple(F.resample(x * sapma, hiz, 48000).T.numpy()
                               for x in (vokal, dalga - vokal)))
        return cikti
    finally:
        del model
        gc.collect()
        torch.cuda.empty_cache()


def giris_suresi(vokal):
    """Vokalin ilk girdiği saniye."""
    mono = vokal.mean(1)
    adim = 9600  # 0,2 sn
    guc = np.array([np.sqrt((mono[i:i + adim] ** 2).mean())
                    for i in range(0, len(mono) - adim, adim)])
    return float(np.argmax(guc > 0.15 * np.percentile(guc, 95))) * 0.2


def ezgi_orani(vokal):
    """Sesli anların ne kadarında perde en az 0,2 sn sabit kalıyor (0-1)."""
    import librosa

    f0, sesli, _ = librosa.pyin(vokal, fmin=70, fmax=700, sr=16000,
                                frame_length=1024, hop_length=320)  # 20 ms
    guc = librosa.feature.rms(y=vokal, frame_length=1024, hop_length=320)[0][:len(f0)]
    acik = sesli & (guc > 0.1 * np.percentile(guc, 95))
    perde = np.where(acik, 12 * np.log2(np.where(acik, f0, 440) / 440), np.nan)
    sabit = np.zeros(len(perde), bool)
    for i in range(len(perde) - 10):
        p = perde[i:i + 10]
        if not np.isnan(p).any() and np.ptp(p) < 0.8:
            sabit[i:i + 10] = True
    return round(float(sabit.sum() / max(1, acik.sum())), 2)


def yirtilmalar(vokal):
    """Sesin anlık çatladığı yerler: [(bas, son)] saniye.

    Sesli karelerde harmonik/gürültü oranı şarkının ortancasından 9 dB düşerse
    ve bu en az 60 ms sürerse yırtılma sayılır.
    """
    import librosa

    f0, sesli, _ = librosa.pyin(vokal, fmin=70, fmax=700, sr=16000,
                                frame_length=1024, hop_length=320)
    guc = np.abs(librosa.stft(vokal, n_fft=1024, hop_length=320)) ** 2
    frek = librosa.fft_frequencies(sr=16000, n_fft=1024)
    bant = (frek > 100) & (frek < 5000)
    n = min(len(f0), guc.shape[1])
    toplam = guc[:, :n].sum(0)
    acik = sesli[:n] & (toplam > 0.03 * np.percentile(toplam, 95))
    oran = np.full(n, np.inf)
    for i in np.where(acik)[0]:
        harmonik = np.arange(1, int(5000 / f0[i]) + 1) * f0[i]
        yakin = np.abs(frek[:, None] - harmonik[None]).min(1) < max(18, f0[i] * .16)
        oran[i] = 10 * np.log10(guc[bant & yakin, i].sum()
                                / (guc[bant & ~yakin, i].sum() + 1e-12) + 1e-12)
    if not acik.any():
        return []
    kotu = acik & (oran < np.median(oran[acik]) - 9) & (oran < 3)
    yerler, bas = [], None
    for i in range(n + 1):
        if i < n and kotu[i]:
            bas = i if bas is None else bas
        elif bas is not None:
            if i - bas >= 3:
                yerler.append((round(bas * .02, 2), round(i * .02, 2)))
            bas = None
    return yerler


def olc(yollar):
    """Her dosya için (ezgi oranı, yırtılma yerleri)."""
    import librosa
    from concurrent.futures import ThreadPoolExecutor

    def tek(cift):
        mono = librosa.resample(cift[0].mean(1), orig_sr=48000, target_sr=16000)
        return ezgi_orani(mono), yirtilmalar(mono)

    with ThreadPoolExecutor(4) as havuz:
        return list(havuz.map(tek, ayir(yollar)))
