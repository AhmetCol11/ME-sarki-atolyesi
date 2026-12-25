"""Şarkı Atölyesi: sözden şarkı üretme ve istekle düzenleme arayüzü."""
import tempfile
from pathlib import Path

import streamlit as st

import asistan
import gitar_sayfasi
import kontrol
import motor
import sohbet
import soz as sozler
from tarzlar import CALGILAR, TARZLAR, VOKALLER, tarif

st.set_page_config(page_title="Şarkı Atölyesi", page_icon="🎵", layout="wide")

# ad: (eklenecek tarz, tempo, melodiye sadakat); tarz boşsa yalnızca hız değişir
HAZIR = {
    "💔 Duygu kat": ("deeply emotional sung melody, soaring chorus, swelling strings", 1.0, 0.6),
    "🎙️ Daha doğal": ("live studio band, real instruments, organic, warm", 1.0, 0.6),
    "🔥 Daha sert": ("powerful, intense, driving live drums, distorted guitar", 1.0, 0.5),
    "🌙 Daha sakin": ("calm, soft, intimate, sparse arrangement", 1.0, 0.5),
    "⏩ Hızlandır": ("", 1.08, None),
    "⏪ Yavaşlat": ("", 0.92, None),
}


def calistir(yazi, islev, *args, **kw):
    """İşi yürütür, yeni versiyonu öne alıp sayfayı tazeler."""
    try:
        with st.spinner(yazi, show_time=True):
            kayitlar = islev(*args, **kw)
    except Exception as e:  # arayüzde okunur hata göster
        st.error(f"Olmadı: {e}")
        return
    st.session_state.yeni_secili = kayitlar[0]["id"]
    st.session_state.mesaj = "Hazır: " + ", ".join(f"V{k['no']}" for k in kayitlar)
    st.rerun()


def etiket(k):
    ust = f" ← V{k['ust']}" if k.get("ust") else ""
    puan = f" · söz %{k['puan'] * 100:.0f}" if k.get("puan") is not None else ""
    ad = k["islem"] if len(k["islem"]) <= 45 else k["islem"][:42] + "..."
    return f"V{k['no']} · {ad}{puan}{ust}"


def fon_alani(ham, calgi):
    """Vokalsiz fon müziği: söz varsa ona göre uzunluk, yoksa elle süre."""
    hazir = sozler.hazirla(ham) if ham.strip() else ""
    tarz = st.selectbox("Tarz", list(TARZLAR), key="fon_tarz")
    sure = st.slider("Uzunluk (saniye)", 30, 240, min(240, sozler.sure(hazir)) if hazir else 90, 5,
                     key=f"fon_sure{hash(ham)}")
    st.caption("Gitar akorları da çıkarılır, sonra istersen bu müziğe vokal söyletebilirsin.")
    if st.button("🎹 Fon müziğini yap", type="primary", width="stretch"):
        calistir("Fon müziği besteleniyor, 1-3 dakika sürebilir...", motor.fon_muzigi, hazir,
                 tarif(tarz, "", calgi), sure, sozler.ton_bul(ham) if hazir else "")


def yeni_sarki_alani():
    calgi = st.pills("Ne ağırlıklı olsun?", list(CALGILAR), default="Fark etmez", key="calgi",
                     required=True, wrap=True)
    fon = st.toggle("Yalnızca fon müziği (vokalsiz)", key="fon",
                    help="Şarkıcı olmaz; sen söylersin. Söz yazman zorunlu değil.")
    ham = st.text_area(
        "Şarkı sözü", height=260, key="soz",
        placeholder="Sözünü yapıştır. Akorlar (Am, G...) otomatik ayıklanır, "
                    "kıta ve nakarat kendiliğinden bulunur.")
    if fon:
        fon_alani(ham, calgi)
        return
    if not ham.strip():
        st.caption("Sözünü yazınca sana uygun tarz ve vokaller önereceğim.")
        return
    hazir = sozler.hazirla(ham)
    ton = sozler.ton_bul(ham)
    with st.expander("Modele gidecek söz (düzeltebilirsin)"):
        hazir = st.text_area("Düzenlenmiş söz", hazir, height=260,
                             key=f"hazir{hash(ham)}", label_visibility="collapsed")
        st.caption(f"Tahmini süre {sozler.sure(hazir)} sn"
                   + (f" · akordan bulunan ton: {ton}" if ton else ""))
    if not hazir.strip():
        return

    dosya = st.file_uploader(
        "Örnek şarkı (isteğe bağlı)", type=["mp3", "wav", "flac", "m4a", "ogg"],
        help="Bilgisayarındaki bir şarkının genel havası, çalgı ve miks karakteri "
             "örnek alınır. Melodisi kopyalanmaz.")

    if st.button("✨ Söze uygun 3 öneri bul", width="stretch"):
        try:
            with st.spinner("Söz okunuyor..."):
                st.session_state.oneri = (hash(ham), *asistan.oner(hazir))
        except asistan.OllamaHatasi as e:
            st.error(str(e))
    oneri = st.session_state.get("oneri")
    if oneri and oneri[0] == hash(ham):
        st.caption(f"Sözün duygusu: **{oneri[1]}**. Beğenmediğini değiştirebilirsin.")
        varsayilan = oneri[2]
    else:
        varsayilan = [("Akustik balad", "Kadın, içten ve nefesli"),
                      ("Duygusal pop", "Erkek, yumuşak"),
                      ("Alternatif rock", "Erkek, buğulu")]
    secenekler, anahtar = [], hash(tuple(varsayilan))
    for i, (t, v) in enumerate(varsayilan):
        a, b = st.columns(2)
        gizle = "visible" if i == 0 else "collapsed"
        t = a.selectbox("Tarz", list(TARZLAR), list(TARZLAR).index(t),
                        key=f"t{i}{anahtar}", label_visibility=gizle)
        v = b.selectbox("Vokal", list(VOKALLER), list(VOKALLER).index(v),
                        key=f"v{i}{anahtar}", label_visibility=gizle)
        ad = f"{t} · {v}" + (f" · {calgi}" if CALGILAR[calgi] else "")
        secenekler.append((ad, tarif(t, v, calgi), v == "Düet"))

    if st.button("🎧 3 yorum dinlet", type="primary", width="stretch"):
        with tempfile.TemporaryDirectory() as k:
            yol = None
            if dosya:
                yol = Path(k) / f"ornek{Path(dosya.name).suffix}"
                yol.write_bytes(dosya.getvalue())
            calistir("Üç farklı yorum hazırlanıyor...", motor.ornekler,
                     hazir, secenekler, ton, yol)


def soz_durumu(k):
    """Hangi satır söylenmiş, hangisi yutulmuş?"""
    if motor.sozu_eksik(k):
        st.warning("Bu kısa örnek sözün yalnızca başını söylüyor. Tamamı için aşağıdaki düğmeye bas.")
        if st.button("🎵 Sözün tamamıyla şarkı yap", type="primary", width="stretch"):
            calistir("Şarkının tamamı üretiliyor, birkaç dakika sürebilir...",
                     motor.eksikleri_tamamla, k)
    elif k.get("ornek"):
        st.info("Bu hızlı bir yorum. Beğendiysen kaliteli modelle son hâlini üret.")
        if st.button("🎵 Kaliteli hâlini üret", type="primary", width="stretch"):
            calistir("Kaliteli hâli üretiliyor, birkaç dakika sürebilir...",
                     motor.tam_sarki, k["soz"], k["tarz"], k.get("anahtar", ""),
                     motor.ses_yolu(k), ust=k["no"])
    rapor = k.get("rapor")
    if not rapor:
        return
    kotu = set(kontrol.eksikler(rapor))
    if kotu and not motor.sozu_eksik(k):
        st.warning(f"{len(kotu)} satır anlaşılmıyor veya yutulmuş.")
        if st.button("🩹 Eksik satırları tamamla", width="stretch"):
            calistir("Eksik satırlar yeniden söyletiliyor...", motor.eksikleri_tamamla, k)
    with st.expander(f"Söz kontrolü: {len(rapor['satirlar']) - len(kotu)}"
                     f"/{len(rapor['satirlar'])} satır duyuluyor"):
        for i, s in enumerate(rapor["satirlar"]):
            zaman = f"`{int(s['bas']) // 60}:{int(s['bas']) % 60:02d}` " if s["bas"] is not None else ""
            st.markdown(f"{'❌' if i in kotu else '✅'} {zaman}{s['soz']}")


VOKAL = ("warm soulful lead singer, fully sung melody, sustained legato notes, "
         "in tune, emotional")


def oneriyi_uygula(k, o):
    """Sohbette seçilen işlemi çalıştırır; yeni kayıtları döndürür."""
    e, ozet, soz = o["eylem"], o["ozet"], o["soz"]
    if e == "vokal_yenile":
        return motor.vokal_yenile(k, soz or k["soz"], o["vokal"] or VOKAL, ozet)
    if e == "yeniden_uret":
        return motor.tam_sarki(soz or k.get("tam_soz") or k["soz"], o["tarz"],
                               k.get("anahtar", ""), ust=k["no"], islem=ozet)
    if e == "yorumla":
        return motor.yorumla(k, o["tarz"], ozet, 0.6)
    if e == "satir_degistir":
        return motor.satir_degistir(k, o["satir_no"] - 1, o["yeni_satir"].strip())
    if e == "hiz_ton":
        return motor.hiz_ton(k, 1 + o["tempo_yuzde"] / 100, o["ton"], ozet)
    return motor.eksikleri_tamamla(k)


def sonuc_yazisi(kayitlar):
    k = kayitlar[0]
    yazi = f"Hazır, **V{k['no']}** yukarıda çalıyor."
    if rapor := k.get("rapor"):
        kotu = kontrol.eksikler(rapor)
        toplam = len(rapor["satirlar"])
        yazi += f" Sözün {toplam - len(kotu)}/{toplam} satırı duyuluyor."
        if kotu:
            yazi += " “Eksik satırları tamamla” dersen kalanını da düzeltirim."
    if len(kayitlar) > 1:
        yazi += f" İkinci bir seçenek de var: V{kayitlar[1]['no']}."
    return yazi


def sohbet_alani(k):
    st.markdown("**💬 Yapımcınla konuş**")
    dinlesin = sohbet.gemini_var() and st.toggle(
        "Şarkıyı dinlesin (Gemini)", value=True, key="gemini",
        help="Açıkken mesajın, sözün ve şarkının ses kaydı Google Gemini'ye gider. "
             "Kapatırsan bilgisayarındaki küçük model cevaplar; o şarkıyı duyamaz.")
    sohbetler = st.session_state.setdefault("sohbetler", {})
    gecmis = sohbetler.setdefault(k["id"], [])
    bekleyen = st.session_state.pop("bekleyen", None)
    with st.container(height=380 if gecmis else 100):
        if not gecmis:
            st.caption("Aklından geçeni yaz, gerisini o yapsın. Örneğin: müzik çok güzel ama "
                       "şiir gibi olmuş, şarkı gibi söylesin.")
        for i, m in enumerate(gecmis):
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
                o = m.get("oneri")
                if o and o["soz"]:
                    st.code(o["soz"], language=None)
                    if o["eylem"] == "yok" and i == len(gecmis) - 1 and st.button(
                            "✅ Bu sözle söylet", type="primary", key=f"soz{k['id']}{i}"):
                        sigar = len(kontrol.satirlar(o["soz"])) <= sohbet.azami_satir(k)
                        bekleyen = (k["id"], {**o, "eylem": "vokal_yenile" if sigar else "yeniden_uret",
                                              "tarz": o["tarz"] or k["tarz"], "ozet": "Yeni sözle"})
        if bekleyen and bekleyen[0] == k["id"]:
            o = bekleyen[1]
            try:
                with st.spinner(f"{o['ozet']} hazırlanıyor, 1-6 dakika sürebilir...", show_time=True):
                    kayitlar = oneriyi_uygula(k, o)
            except Exception as e:  # sohbette okunur hata göster
                gecmis.append({"role": "assistant", "content": f"Olmadı: {e}"})
            else:
                yeni = kayitlar[0]["id"]  # sohbet yeni versiyonda sürsün
                sohbetler[yeni] = [*gecmis, {"role": "assistant", "content": sonuc_yazisi(kayitlar)}]
                st.session_state.yeni_secili = yeni
            st.rerun()
    if yazi := st.chat_input("Ne değişsin?", key="yaz"):
        gecmis.append({"role": "user", "content": yazi})
        try:
            with st.spinner("Şarkını dinliyor..." if dinlesin else "Düşünüyor..."):
                o = sohbet.konus(k, gecmis, (motor.CIKTI / k["dosya"]).read_bytes()
                                 if dinlesin else None)
        except asistan.OllamaHatasi as e:
            gecmis.append({"role": "assistant", "content": f"Şu an cevap veremedim: {e}"})
        else:
            gecmis.append({"role": "assistant", "content": o["cevap"], "oneri": o})
            if o["eylem"] != "yok":
                st.session_state.bekleyen = (k["id"], o)
        st.rerun()


def vokal_ekle(k):
    """Vokalsiz fon müziği için: üstüne vokal söylet ya da hızını değiştir."""
    st.markdown("**🎤 Bu müziğe vokal söylet**")
    soz = st.text_area("Söz", k["soz"], height=200, key=f"vsoz{k['id']}")
    vokal = st.selectbox("Vokal", [v for v in VOKALLER if v != "Düet"], key=f"vvok{k['id']}")
    if st.button("Vokal söylet", type="primary", width="stretch", disabled=not soz.strip()):
        calistir("Vokal söyletiliyor, 2-6 dakika sürebilir...", motor.vokal_yenile, k,
                 sozler.hazirla(soz), f"{VOKALLER[vokal]}, fully sung melody, in tune",
                 f"V{k['no']} üstüne vokal")
    a, b = st.columns(2)
    for kutu, ad in ((a, "⏩ Hızlandır"), (b, "⏪ Yavaşlat")):
        if kutu.button(ad, width="stretch", key=f"fon{ad}"):
            calistir("Hız ayarlanıyor...", motor.hiz_ton, k, HAZIR[ad][1], 0, ad)


def duzenle(k):
    if k.get("vokalsiz"):
        vokal_ekle(k)
        return
    sohbet_alani(k)
    st.markdown("**Hazır düzenlemeler**")
    sutunlar = st.columns(3)
    for i, (ad, (ekle, tempo, sadakat)) in enumerate(HAZIR.items()):
        if sutunlar[i % 3].button(ad, width="stretch", key=f"hazir_dugme{i}"):
            if ekle:
                calistir("Şarkı yeniden yorumlanıyor, birkaç dakika sürebilir...",
                         motor.yorumla, k, f"{ekle}, {k['tarz']}", ad, sadakat)
            else:
                calistir("Hız ayarlanıyor...", motor.hiz_ton, k, tempo, 0, ad)

    if st.button("🧼 Vokali cilala, çatlakları temizle", width="stretch", key="puruz",
                 help="Şarkıyı bozmadan sesi yeniden işler. Daha iyi olmazsa değiştirmez."):
        calistir("Vokal cilalanıyor, 1-3 dakika sürebilir...",
                 motor.guzellestir, k)

    with st.expander("Sadece bir bölümü yeniden üret"):
        st.caption("Beğenmediğin yeri seç, yalnızca orası yenilensin.")
        bas, son = st.slider("Bölüm (saniye)", 0.0, float(k["sure"]),
                             (0.0, min(15.0, float(k["sure"]))), 0.5, key=f"aralik{k['id']}")
        soz = st.text_area("Söz", k["soz"], height=200, key=f"bsoz{k['id']}")
        if st.button("Bölümü yenile", disabled=son - bas < 3):
            calistir("Bölüm yeniden üretiliyor...", motor.bolum_yenile, k, bas, son, soz)


def oynatici(k):
    yol = motor.CIKTI / k["dosya"]
    st.audio(str(yol))
    a, b = st.columns([3, 1])
    a.caption(f"{k['sure']:.0f} sn · {k['tarz']}")
    b.download_button("MP3 indir", yol.read_bytes(), f"sarki-v{k['no']}.mp3",
                      "audio/mpeg", key=f"indir{k['id']}", width="stretch")


def versiyon_alani():
    kayitlar = motor.gecmis()
    if not kayitlar:
        st.info("Henüz şarkı yok. Soldan sözünü yazıp başla.")
        return
    harita = {k["id"]: k for k in kayitlar}
    if "yeni_secili" in st.session_state:  # seçim kutusu çizilmeden önce ayarlanmalı
        st.session_state.secili = st.session_state.pop("yeni_secili")
    if st.session_state.get("secili") not in harita:
        st.session_state.secili = kayitlar[0]["id"]
    st.selectbox("Versiyon", list(harita), format_func=lambda i: etiket(harita[i]),
                 key="secili", help="'Söz %' değeri, sözlerin ne kadarının anlaşılır söylendiğidir.")
    k = harita[st.session_state.secili]
    oynatici(k)
    if not k.get("vokalsiz"):
        soz_durumu(k)
    gitar_sayfasi.sarki_akorlari(k)
    digerleri = [i for i in harita if i != k["id"]]
    if digerleri:
        diger = st.selectbox("Karşılaştır", [None, *digerleri],
                             format_func=lambda i: etiket(harita[i]) if i else "Seçilmedi")
        if diger:
            oynatici(harita[diger])
    st.divider()
    duzenle(k)


st.title("🎵 Şarkı Atölyesi")
if mesaj := st.session_state.pop("mesaj", None):
    st.success(mesaj)
sarki, gitar = st.tabs(["🎵 Şarkı", "🎸 Gitar ve söz atölyesi"])
with sarki:
    sol, sag = st.columns(2, gap="large")
    with sol:
        st.subheader("Yeni şarkı")
        yeni_sarki_alani()
    with sag:
        st.subheader("Versiyonlar")
        versiyon_alani()
with gitar:
    gitar_sayfasi.sayfa()
