"""Türkçe deneme şarkısı: aynı sözden 2 versiyon üretir."""
import os
import sys
import time
from pathlib import Path

KOK = Path(__file__).resolve().parent
REPO = KOK / "ACE-Step-1.5"
CKPT = REPO / "checkpoints"
CIKTI = KOK / "ciktilar"
CIKTI.mkdir(exist_ok=True)
sys.path.insert(0, str(REPO))
os.chdir(REPO)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 1.7B dil modelini kullanmıyoruz (8 GB VRAM); eksik diye 10 GB'ı yeniden indirmesin.
from acestep import model_downloader

model_downloader.MAIN_MODEL_COMPONENTS[:] = [
    c for c in model_downloader.MAIN_MODEL_COMPONENTS if "5Hz-lm" not in c
]

import torch
from acestep.handler import AceStepHandler
from acestep.inference import GenerationConfig, GenerationParams, generate_music
from acestep.llm_inference import LLMHandler

SOZ = """[Verse 1]
Gece indi şehrin üstüne
Işıklar söndü birer birer
Adını yazdım buğulu cama
Yağmur geldi, sildi gider

[Chorus]
Dön bana, geç olmadan
Bu şarkı bitmeden dön
Kalbim hâlâ aynı yerde
Yolunu bulursan dön

[Verse 2]
Eski bir sokak, eski bir ses
İçimde yarım kalan heves

[Chorus]
Dön bana, geç olmadan
Bu şarkı bitmeden dön
"""


def main():
    t = time.time()
    dit = AceStepHandler()
    mesaj, ok = dit.initialize_service(
        project_root=str(REPO), config_path="acestep-v15-turbo",
        device="cuda", offload_to_cpu=True,
    )
    print("DiT:", ok, mesaj)
    if not ok:
        sys.exit(1)
    lm = LLMHandler()
    mesaj, ok = lm.initialize(
        checkpoint_dir=str(CKPT), lm_model_path="acestep-5Hz-lm-0.6B",
        backend="pt", device="cuda", offload_to_cpu=True,
    )
    print("LM:", ok, mesaj)
    if not ok:
        sys.exit(1)
    print(f"yukleme: {time.time() - t:.0f} sn")

    t = time.time()
    sonuc = generate_music(
        dit, lm,
        GenerationParams(
            caption="emotional Turkish pop ballad, warm female vocal, piano, "
                    "soft strings, modern drums, heartfelt chorus",
            lyrics=SOZ, vocal_language="tr", bpm=84, duration=75,
            inference_steps=8, shift=3.0, thinking=True,
        ),
        GenerationConfig(batch_size=2, audio_format="mp3"),
        save_dir=str(CIKTI),
    )
    print(f"uretim: {time.time() - t:.0f} sn, "
          f"VRAM zirve: {torch.cuda.max_memory_allocated() / 1e9:.1f} GB")
    if not sonuc.success:
        print("HATA:", sonuc.error)
        sys.exit(1)
    for a in sonuc.audios:
        print("DOSYA:", a["path"])


if __name__ == "__main__":
    main()
