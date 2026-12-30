import os
import time
import soundfile as sf
import torch
from voxcpm.core import VoxCPM

OUTPUT_DIR = r"f:\Podcast\Faili_Mechul\voice_samples"
os.makedirs(OUTPUT_DIR, exist_ok=True)

TEST_TEXT = (
    "Faili Meçhul Geceler'e hoş geldiniz. "
    "Bazı kapılar kilitli kalır, bazı dosyalar ise yıllar geçse de kapanmaz. "
    "1931 yılının soğuk bir Ocak akşamında, Liverpool'da çalan bir telefon "
    "sıradan bir adamın hayatını sonsuza dek değiştirecekti. "
    "Üstelik arayan kişinin verdiği adres, haritada hiç var olmamıştı."
)

STYLES = [
    (
        "01_trendyol_varsayilan",
        TEST_TEXT,
    ),
    (
        "02_tok_erkek_belgesel",
        "(deep warm male voice, calm late-night true crime documentary narrator, clear articulation, measured mysterious pace) "
        + TEST_TEXT,
    ),
    (
        "03_gizemli_hikayeci",
        "(low-pitched authoritative male storyteller, suspenseful slow cadence, intimate podcast microphone tone) "
        + TEST_TEXT,
    ),
]


def main():
    print(f"CUDA available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)}")

    t0 = time.time()
    print("Loading Trendyol/Trendyol-TTS ...")
    model = VoxCPM.from_pretrained(
        hf_model_id="Trendyol/Trendyol-TTS",
        load_denoiser=False,
        optimize=True,
    )
    print(f"Model loaded in {time.time() - t0:.1f}s (sample_rate={model.tts_model.sample_rate})")

    for name, prompt in STYLES:
        t1 = time.time()
        print(f"Generating {name} ...")
        audio = model.generate(
            text=prompt,
            cfg_value=2.0,
            inference_timesteps=16,
            max_len=4096,
            normalize=True,
            denoise=False,
        )
        out_path = os.path.join(OUTPUT_DIR, f"{name}.wav")
        sf.write(out_path, audio, model.tts_model.sample_rate)
        dur = len(audio) / model.tts_model.sample_rate
        print(f"  -> Saved {out_path} ({dur:.1f}s audio in {time.time() - t1:.1f}s)")


if __name__ == "__main__":
    main()
