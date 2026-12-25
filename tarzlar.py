"""Hazır tarz ve vokal tarifleri. Doğal/canlı kayıt hissi için gerçek çalgı ve oda tarifleri kullanılır."""

TARZLAR = {
    "Akustik balad": "intimate acoustic ballad, fingerpicked acoustic guitar, felt piano, soft cello, live room recording, organic, sparse arrangement",
    "Duygusal pop": "melancholic Turkish pop ballad, grand piano, warm string section, live drums, electric bass, emotional build-up, polished studio mix",
    "90'lar Türkçe pop": "1990s Turkish pop, nostalgic, warm analog synths, clean electric guitar, live bass and drums, memorable chorus",
    "Anadolu rock": "Anatolian rock, 1970s, electric baglama, fuzz guitar, live drums, analog tape warmth",
    "Alternatif rock": "Turkish alternative rock, clean delayed electric guitars, driving bass, live drums, atmospheric, dynamic build",
    "Türkü": "Turkish folk song, baglama, kaval, frame drum, acoustic, rustic live recording, heartfelt",
    "Arabesk": "classic Turkish arabesk, weeping string orchestra, qanun, oud, darbuka, dramatic, live studio orchestra",
    "Arabesk rap": "Turkish arabesk rap, sad string sample, deep 808 bass, sparse trap drums, dark, melancholic",
    "Rap": "Turkish hip hop, boom bap drums, warm bass, dusty piano sample, storytelling",
    "Şiir ve müzik": "spoken word poetry over cinematic music, solo piano, soft cello, ambient pads, intimate, slow",
    "Caz / gece": "smoky late night jazz ballad, upright bass, brushed drums, soft piano, muted trumpet, live club recording",
    "Hareketli pop": "upbeat Turkish pop, danceable, live percussion, rhythmic guitar, punchy bass, catchy chorus",
}
VOKALLER = {
    "Kadın, içten ve nefesli": "warm intimate female singer, clear natural tone, sung melody, sustained legato notes",
    "Kadın, güçlü": "powerful soulful female singer, emotional belting, natural vibrato",
    "Kadın, duru": "clear warm female singer, gentle, sung melody, legato",
    "Erkek, yumuşak": "soft warm male singer, sung melody, sustained legato notes",
    "Erkek, buğulu": "deep warm male singer, slightly husky, emotional, sung melody",
    "Erkek, güçlü": "powerful male singer, passionate, natural vibrato",
    "Düet": "male and female duet singers, alternating verses, sung harmonies",
}


# Şarkıda öne çıkacak çalgı; "Fark etmez" tarzın kendi çalgılarını bırakır
CALGILAR = {
    "Fark etmez": "",
    "Piyano": "grand piano as the lead instrument, piano-driven",
    "Gitar": "acoustic guitar as the lead instrument, guitar-driven",
    "Keman": "solo violin as the lead instrument, warm strings",
    "Elektro gitar": "electric guitar as the lead instrument",
    "Bağlama": "baglama as the lead instrument",
    "Çello": "solo cello as the lead instrument",
}


def tarif(tarz, vokal="", calgi="Fark etmez"):
    """Model için İngilizce tarif; vokal boşsa vokalsiz fon müziği."""
    son = VOKALLER[vokal] if vokal else "instrumental, no vocals"
    return ", ".join(x for x in (CALGILAR[calgi], TARZLAR[tarz], son) if x)


# Sözün duygusu -> birbirinden farklı 3 öneri (en uygunu başta)
DUYGULAR = {
    "hüzün, özlem, ayrılık": [("Akustik balad", "Kadın, içten ve nefesli"), ("Alternatif rock", "Erkek, buğulu"), ("Duygusal pop", "Düet")],
    "aşk, romantik": [("Duygusal pop", "Erkek, yumuşak"), ("Akustik balad", "Kadın, duru"), ("Caz / gece", "Kadın, içten ve nefesli")],
    "öfke, isyan": [("Alternatif rock", "Erkek, güçlü"), ("Arabesk rap", "Erkek, buğulu"), ("Anadolu rock", "Kadın, güçlü")],
    "neşe, eğlence": [("Hareketli pop", "Kadın, duru"), ("90'lar Türkçe pop", "Erkek, güçlü"), ("Anadolu rock", "Düet")],
    "nostalji, anılar": [("90'lar Türkçe pop", "Kadın, duru"), ("Türkü", "Erkek, buğulu"), ("Caz / gece", "Erkek, yumuşak")],
    "umut, güç": [("Alternatif rock", "Kadın, güçlü"), ("Hareketli pop", "Erkek, güçlü"), ("Duygusal pop", "Düet")],
    "memleket, gurbet, dert": [("Türkü", "Erkek, buğulu"), ("Arabesk", "Kadın, güçlü"), ("Anadolu rock", "Erkek, güçlü")],
}
