"""Gitar ve söz atölyesi sekmesi: akor yaz, şiiri şarkılaştır, çalıp söyle, şarkıyı ürettir."""
import base64
import json
import tempfile
from pathlib import Path

import streamlit as st

import akor
import atolye
import motor
import sohbet
from asistan import OllamaHatasi
from tarzlar import VOKALLER

VOKALSIZ = "Vokalsiz, yalnızca fon müziği"
ORNEK = "Am            F\nBelki bir gece olur ya\nC           G\nRüyana girerim senin"


@st.cache_data(show_spinner="Gitar kaydı hazırlanıyor...", max_entries=8)
def gitar_mp3(defter_json, metronom):
    import soundfile as sf
    d = json.loads(defter_json)
    ses = akor.gitar(akor.cizelge(d), d["bpm"], d.get("kapo", 0), metronom)
    with tempfile.TemporaryDirectory() as k:
        ham, mp3 = Path(k) / "g.flac", Path(k) / "g.mp3"
        sf.write(ham, ses, akor.HIZ)
        motor._ffmpeg("-i", ham, "-b:a", "160k", mp3)
        return mp3.read_bytes()


def _kapo_sec(defter, anahtar):
    oneri = akor.kapo_oner(defter)
    kapo = st.selectbox(
        "Kapo", range(8), index=oneri, key=f"kapo{anahtar}",
        format_func=lambda k: ("Yok" if not k else f"{k}. perde") + (" (en kolayı)" if k == oneri else ""),
        help="Kapoyu bu perdeye tak; ses aynı kalır, akorlar kolaylaşır.")
    return kapo


def _akor_kagidi(defter):
    """Akor şemaları ve bölümlerin ritim kalıpları."""
    st.html('<div style="display:flex;flex-wrap:wrap;gap:10px">'
            + "".join(
                f'<img alt="{a} akoru" src="data:image/svg+xml;base64,'
                f'{base64.b64encode(akor.sema_svg(a).encode()).decode()}">'
                for a in akor.kullanilan(defter)) + "</div>")
    for ad in dict.fromkeys(b["ritim"] for b in defter["bolumler"]):
        _, kalip, anlat = akor.RITIMLER[ad]
        yer = ", ".join(dict.fromkeys(
            akor.bolum_adi(b["ad"]) for b in defter["bolumler"] if b["ritim"] == ad))
        oklar = " ".join({"D": "↓", "U": "↑", "-": "·", "B": "Bas"}.get(c, c) for c in kalip)
        st.markdown(f"**{yer}** · {ad}: `{oklar}`  \n{anlat}")


def _cal(defter, plan, mp3):
    st.iframe(akor.oynatici_html(defter, plan, base64.b64encode(mp3).decode()), height=460)


def sarki_akorlari(k):
    """Bitmiş bir versiyonun akorları: şarkıyla ya da vokalsiz altyapıyla çalıp söyle."""
    a = k.get("akor")
    if not a:
        if st.button("🎸 Akorlarını çıkar, ben çalıp söyleyeyim", width="stretch", key=f"cikar{k['id']}"):
            try:
                with st.spinner("Akorlar ve ritim bulunuyor, yarım dakika sürer...", show_time=True):
                    motor.akor_cikar(k)
            except Exception as e:  # arayüzde okunur hata göster
                st.error(f"Olmadı: {e}")
                return
            st.rerun()
        return
    with st.expander("🎸 Akorlar ve ritim", expanded=True):
        d = a["defter"]
        sol, sag = st.columns(2)
        with sol:
            kapo = _kapo_sec(d, k["id"])
        with sag:
            ses = None if k.get("vokalsiz") else st.segmented_control("Çalan", ["Şarkı", "Vokalsiz"], default="Şarkı",
                                       key=f"calan{k['id']}")
        gorunen = akor.kapo_uygula(d, kapo)
        plan = akor.plan_kapo(a["plan"], d.get("kapo", 0) - kapo)
        st.caption(f"Ton {d['ton']} · yaklaşık {d['bpm']} BPM"
                   + (" · Çalgı ne olursa olsun akorlar gitar içindir." if k.get("vokalsiz") else "")
                   + ("" if d.get("aciklama") else " · Akorlar kayıttan kulakla bulundu, birkaçı "
                                                  "yanlış olabilir."))
        dosya = k["dosya"] if ses != "Vokalsiz" else a["altyapi"]
        _cal(gorunen, plan, (motor.CIKTI / dosya).read_bytes())
        _akor_kagidi(gorunen)
        st.download_button("Akorlu sözü indir", akor.metin(gorunen), f"v{k['no']}-akor.txt",
                           key=f"akorindir{k['id']}")


def _calistir(yazi, islev, *args):
    try:
        with st.spinner(yazi, show_time=True):
            return islev(*args)
    except OllamaHatasi as e:
        st.error(str(e))


def _defter_ac(d):
    st.session_state.defter = d
    st.session_state.defter_no = st.session_state.get("defter_no", 0) + 1  # kutular tazelensin


def _yazma_alani():
    ham = st.text_area("Sözün veya şiirin", height=260, key="atolye_soz",
                       placeholder=f"Akorsuz da olur, akorlarını üstüne yazarak da:\n\n{ORNEK}")
    istek = st.text_input("Aklında bir şey var mı? (isteğe bağlı)", key="atolye_istek",
                          placeholder="Örneğin: hüzünlü olsun, kolay akorlar, nakarat patlasın")
    var = sohbet.gemini_var()
    gemini = var and st.toggle(
        "Gemini yazsın", value=True, key="atolye_gemini",
        help="Açıkken sözün ve isteğin Google Gemini'ye gider, ses gitmez. Kapalıyken "
             "bilgisayarındaki hazır akor yürüyüşleri kullanılır.")
    a, b = st.columns(2)
    if a.button("🎸 Akor ve ritim ver", type="primary", width="stretch", disabled=not ham.strip(),
                help="Sözün aynen kalır. Kendi akorlarını yazdıysan onlar da kalır, ritmi bulunur."):
        if d := _calistir("Akor ve ritim yazılıyor...", atolye.tamamla, ham, istek, gemini):
            st.session_state.pop("secenekler", None)
            _defter_ac(d)
    if b.button("✍️ Şiiri şarkılaştır", width="stretch", disabled=not (ham.strip() and gemini),
                help="Nakaratı ve heceleri düzenlenmiş üç farklı seçenek yazar."):
        if s := _calistir("Üç seçenek yazılıyor, 1-2 dakika sürebilir...",
                          atolye.sarkilastir, ham, istek):
            st.session_state.secenekler = s
    if s := st.session_state.get("secenekler"):
        st.info(s[0])
        for i, (sekme, d) in enumerate(zip(st.tabs([d["ad"] for d in s[1]]), s[1])):
            with sekme:
                st.caption(d["aciklama"])
                if st.button("Bununla devam et", type="primary", key=f"sec{i}", width="stretch"):
                    _defter_ac(d)
                st.code(akor.metin(d), language=None)
                if d["degisen"]:
                    st.markdown("\n".join(f"- ~~{x['eski']}~~ → **{x['yeni']}**: {x['neden']}"
                                          for x in d["degisen"]))


def _defter_alani():
    d = st.session_state.get("defter")
    if not d:
        st.info("Solda sözünü yaz. Akorları, ritmi ve gitar eşliği burada çıkacak.")
        return
    no = st.session_state.defter_no
    st.subheader(d["ad"])
    st.caption(d.get("aciklama", ""))
    a, b = st.columns(2)
    bpm = a.slider("Hız (BPM)", 50, 160, d["bpm"], key=f"bpm{no}")
    with b:
        kapo = _kapo_sec(d, no)
    metronom = st.toggle("Metronom", key=f"met{no}")
    calinan = akor.kapo_uygula({**d, "bpm": bpm}, kapo)
    _cal(calinan, akor.cizelge(calinan), gitar_mp3(json.dumps(calinan), metronom))
    st.caption("Gitar çalıyor, söz akıyor: üstüne söyle. Satıra tıklarsan oradan başlar.")
    _akor_kagidi(calinan)
    st.download_button("Akorlu sözü indir", akor.metin(calinan), "akorlu-soz.txt")

    istek = st.text_input("Nasıl değiştirelim?", key=f"degis{no}",
                          placeholder="Örneğin: nakaratı daha umutlu yap, 2. satır ağzıma oturmuyor")
    if istek and st.button("Değiştir", key=f"degisb{no}", disabled=not sohbet.gemini_var()):
        if yeni := _calistir("Söz değiştiriliyor...", atolye.degistir, {**d, "bpm": bpm}, istek):
            _defter_ac(yeni)
            st.rerun()
    if d.get("degisen"):
        with st.expander("Neler değişti?"):
            st.markdown("\n".join(f"- ~~{x['eski']}~~ → **{x['yeni']}**: {x['neden']}"
                                  for x in d["degisen"]))
    with st.expander("Akoru, sözü, ritmi elle düzelt"):
        yazi = st.text_area("Akorlar köşeli parantezde", akor.duz_metin(d), height=280, key=f"duz{no}")
        yeni = akor.duz_oku(yazi, d)
        for i, x in enumerate(yeni["bolumler"]):
            x["ritim"] = st.selectbox(akor.bolum_adi(x["ad"]), list(akor.RITIMLER),
                                      list(akor.RITIMLER).index(x["ritim"]), key=f"rit{no}_{i}")
        if st.button("Uygula", key=f"uygula{no}", disabled=not akor.kullanilan(yeni)):
            _defter_ac({**yeni, "bpm": bpm})
            st.rerun()

    st.markdown("**🎤 Bu akorlarla şarkıyı yap**")
    calgi = st.segmented_control("Ne ağırlıklı olsun?", list(motor.ANA_CALGI), default="Gitar",
                                 key="akor_calgi", required=True)
    yanina = st.pills("Yanına ne gelsin?", [a for a in [*motor.ANA_CALGI, *motor.KATMANLAR] if a != calgi],
                      selection_mode="multi", default=["Bas", "Davul"], key=f"akor_yan{calgi}", wrap=True)
    vokal = st.selectbox("Vokal", [VOKALSIZ, *(v for v in VOKALLER if v != "Düet")], index=1,
                         key="akor_vokal")
    fon = vokal == VOKALSIZ
    if st.button("Fon müziğini yap" if fon else "Şarkıyı yap", type="primary", width="stretch",
                 key="akor_uret"):
        try:
            with st.spinner(f"{calgi} senin akorlarını çalıyor. "
                            + ("1-3" if fon else "3-8") + " dakika sürebilir...", show_time=True):
                kayitlar = motor.akorla_sarki(
                    calinan, "" if fon else f"{VOKALLER[vokal]}, fully sung melody, in tune",
                    yanina, calgi)
        except Exception as e:  # arayüzde okunur hata göster
            st.error(f"Olmadı: {e}")
            return
        st.session_state.yeni_secili = kayitlar[0]["id"]
        st.session_state.mesaj = (f"V{kayitlar[0]['no']} hazır. Dinlemek için "
                                  "“🎵 Şarkı” sekmesine geç.")
        st.rerun()


def sayfa():
    sol, sag = st.columns(2, gap="large")
    with sol:
        _yazma_alani()
    with sag:
        _defter_alani()
