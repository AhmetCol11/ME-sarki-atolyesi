# Şarkı Atölyesi 🎵

Türkçe sözden şarkı üreten ve istekle düzenleyen, bilgisayarda çalışan Streamlit arayüzü.

> Müziği üreten model bu projeye ait değildir: [ACE-Step 1.5](https://github.com/ace-step/ACE-Step-1.5) (MIT). Bu depo onun üzerine yazılmış arayüz, Türkçe söz işleme, kalite kontrolü ve düzenleme katmanıdır.

## Neler var
- **Sözden şarkı:** kıta ve nakaratı bulur, sözün duygusuna göre 3 tarz ve vokal önerir, 3 yorum üretir
- **Söz kontrolü:** Whisper ile hangi satırın duyulduğunu ölçer, eksik satırları yeniden söyletir
- **Düzenleme:** sohbetle değişiklik, tek bölümü yenileme, hız ve ton, vokal cilalama, hazır müziğe vokal ekleme
- **Versiyon geçmişi:** her düzenleme ayrı kayıt olur, ikisi yan yana dinlenir
- **Gitar ve söz atölyesi:** akorlu söz, akor şeması, ritim kalıbı, şarkıdan akor çıkarma

## Gereksinimler
Windows, Python 3.12, CUDA destekli NVIDIA ekran kartı (8 GB VRAM ile geliştirildi), PATH içinde FFmpeg, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com).

## Kurulum
Bu klasörün içinde:
```powershell
git clone https://github.com/ace-step/ACE-Step-1.5.git
git -C ACE-Step-1.5 checkout 2e59c9d00d62c86ddb3d3b779203a20663f001f7
uv sync --project ACE-Step-1.5
uv pip install --python ACE-Step-1.5/.venv/Scripts/python.exe -r requirements.txt
ollama pull qwen2.5-coder:7b
ollama pull gemma3:4b
```
Söz kontrolü için `whisper/` klasörüne [whisper-large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) dosyalarını indir. ACE-Step modelleri ilk kullanımda iner.

Çalıştırma: `baslat.bat`

## Gizlilik ve güvenlik
- Sunucu yalnızca `127.0.0.1` adresini dinler, ağdaki başka cihazlar erişemez.
- Üretim ve söz kontrolü bilgisayarda yapılır.
- **Gemini isteğe bağlıdır.** `GEMINI_API_KEY` ortam değişkeni tanımlıysa söz atölyesindeki metinler, "Şarkıyı dinlesin" açıkken de mesaj, söz ve şarkının ses kaydı Google'a gider. Anahtar tanımlı değilse gitmez.
- Anahtarı koda veya depodaki bir dosyaya yazma, yalnızca ortam değişkeni kullan.

## Yapı
| Dosya | Görev |
|---|---|
| `app.py`, `gitar_sayfasi.py` | Arayüz |
| `motor.py` | Üretim, düzenleme, versiyon geçmişi |
| `soz.py`, `tarzlar.py` | Söz bölümleme, tarz ve vokal tanımları |
| `kontrol.py`, `ezgi.py` | Söz ve vokal kalite ölçümü |
| `asistan.py`, `sohbet.py`, `atolye.py` | Yerel Ollama ve isteğe bağlı Gemini |
| `akor.py` | Akor, ritim ve gitar sesi |
| `deneme.py` | Komut satırından deneme üretimi |

## Sorumlu kullanım
Örnek olarak yalnızca kullanma hakkın olan şarkıları yükle.
