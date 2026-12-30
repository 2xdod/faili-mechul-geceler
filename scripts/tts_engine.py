import argparse
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import soundfile as sf
import torch
from mutagen.id3 import APIC, ID3, TALB, TCON, TIT2, TPE1, TRCK
from mutagen.mp3 import MP3
from voxcpm.core import VoxCPM

ROOT = Path(r"f:\Podcast\Faili_Mechul")
DEFAULT_ANCHOR_WAV = ROOT / "voice_samples" / "anchor.wav"
DEFAULT_ANCHOR_TXT = ROOT / "voice_samples" / "anchor.txt"
DEFAULT_COVER = ROOT / "docs" / "cover" / "karanlik-dosya-artwork-3000.jpg"

MAX_CHUNK_CHARS = 420
PARAGRAPH_PAUSE_SEC = 0.55
SENTENCE_PAUSE_SEC = 0.22

ONES = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]


def int_to_turkish(n: int) -> str:
    if n == 0:
        return "sıfır"
    if n < 0:
        return "eksi " + int_to_turkish(-n)

    def under_1000(x: int) -> str:
        parts = []
        h, rem = divmod(x, 100)
        if h == 1:
            parts.append("yüz")
        elif h > 1:
            parts.append(f"{ONES[h]} yüz")
        t, o = divmod(rem, 10)
        if t:
            parts.append(TENS[t])
        if o:
            parts.append(ONES[o])
        return " ".join(parts)

    scales = [(1_000_000_000, "milyar"), (1_000_000, "milyon"), (1_000, "bin")]
    parts = []
    for val, name in scales:
        q, n = divmod(n, val)
        if q:
            if val == 1_000 and q == 1:
                parts.append("bin")
            else:
                parts.append(f"{under_1000(q)} {name}")
    if n:
        parts.append(under_1000(n))
    return " ".join(parts)


def normalize_turkish_numbers(text: str) -> str:
    """Safety net: convert any remaining digits/percentages/times into Turkish words."""
    # Percentages like %40 -> yüzde kırk
    text = re.sub(r"%(\d+)", lambda m: f"yüzde {int_to_turkish(int(m.group(1)))}", text)
    # Times like 23:15 -> yirmi üç on beş
    def _time(m):
        h, mn = int(m.group(1)), int(m.group(2))
        if mn == 0:
            return int_to_turkish(h)
        return f"{int_to_turkish(h)} {int_to_turkish(mn)}"
    text = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", _time, text)
    # Plain integers (including years like 1931)
    text = re.sub(r"\b(\d+)\b", lambda m: int_to_turkish(int(m.group(1))), text)
    return text


def split_into_chunks(script_text: str, max_chars: int = MAX_CHUNK_CHARS):
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", script_text.strip()) if p.strip()]
    chunks = []
    for para in paragraphs:
        para = normalize_turkish_numbers(re.sub(r"\s+", " ", para))
        if len(para) <= max_chars:
            chunks.append((para, PARAGRAPH_PAUSE_SEC))
            continue

        sentences = re.split(r"(?<=[.!?…])\s+", para)
        buf = ""
        for s in sentences:
            s = s.strip()
            if not s:
                continue
            if not buf:
                buf = s
            elif len(buf) + 1 + len(s) <= max_chars:
                buf = f"{buf} {s}"
            else:
                chunks.append((buf, SENTENCE_PAUSE_SEC))
                buf = s
        if buf:
            chunks.append((buf, PARAGRAPH_PAUSE_SEC))
    return chunks


def render_episode(
    script_path: Path,
    output_mp3: Path,
    anchor_wav: Path | None = DEFAULT_ANCHOR_WAV,
    anchor_txt: Path | None = DEFAULT_ANCHOR_TXT,
    cfg_value: float = 2.0,
    inference_timesteps: int = 12,
    title: str = "",
    episode_num: int | None = None,
    cover_path: Path | None = DEFAULT_COVER,
):
    script_text = script_path.read_text(encoding="utf-8")
    chunks = split_into_chunks(script_text)
    print(f"[TTS] Loaded {len(script_text)} chars -> {len(chunks)} chunks")

    prompt_wav = str(anchor_wav) if anchor_wav and anchor_wav.exists() else None
    prompt_text = anchor_txt.read_text(encoding="utf-8").strip() if anchor_txt and anchor_txt.exists() else None
    if prompt_wav and not prompt_text:
        raise ValueError("anchor_wav provided without matching anchor_txt transcript.")

    t0 = time.time()
    print(f"[TTS] CUDA: {torch.cuda.is_available()} | Loading Trendyol/Trendyol-TTS ...")
    model = VoxCPM.from_pretrained(
        hf_model_id="Trendyol/Trendyol-TTS",
        load_denoiser=False,
        optimize=True,
    )
    sr = model.tts_model.sample_rate
    print(f"[TTS] Model loaded in {time.time() - t0:.1f}s (sample_rate={sr})")

    segments = []
    for idx, (chunk_text, pause_sec) in enumerate(chunks, start=1):
        c_start = time.time()
        kwargs = dict(
            text=chunk_text,
            cfg_value=cfg_value,
            inference_timesteps=inference_timesteps,
            max_len=4096,
            normalize=False,
            denoise=False,
        )
        if prompt_wav and prompt_text:
            kwargs["prompt_wav_path"] = prompt_wav
            kwargs["prompt_text"] = prompt_text
            kwargs["reference_wav_path"] = prompt_wav

        audio = model.generate(**kwargs)
        audio = np.asarray(audio, dtype=np.float32).squeeze()
        segments.append(audio)
        if idx < len(chunks):
            segments.append(np.zeros(int(sr * pause_sec), dtype=np.float32))

        dur = len(audio) / sr
        print(f"  [{idx}/{len(chunks)}] {len(chunk_text)} chars -> {dur:.1f}s audio ({time.time() - c_start:.1f}s)")

    full_audio = np.concatenate(segments)
    raw_dur = len(full_audio) / sr
    print(f"[TTS] Raw audio total: {raw_dur / 60:.2f} min ({raw_dur:.1f}s)")

    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with tempfile.TemporaryDirectory() as tmpdir:
        raw_wav = Path(tmpdir) / "raw.wav"
        sf.write(str(raw_wav), full_audio, sr)

        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(raw_wav),
            "-af",
            "highpass=f=75,loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar",
            "44100",
            "-ac",
            "1",
            "-b:a",
            "128k",
            str(output_mp3),
        ]
        print("[TTS] Mastering & encoding MP3 via FFmpeg (-16 LUFS, 128kbps) ...")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    audio_file = MP3(str(output_mp3), ID3=ID3)
    try:
        audio_file.add_tags()
    except Exception:
        pass
    if title:
        audio_file.tags.add(TIT2(encoding=3, text=title))
    audio_file.tags.add(TPE1(encoding=3, text="Podcast Stüdyosu"))
    audio_file.tags.add(TALB(encoding=3, text="Faili Meçhul Geceler"))
    audio_file.tags.add(TCON(encoding=3, text="Podcast"))
    if episode_num is not None:
        audio_file.tags.add(TRCK(encoding=3, text=str(episode_num)))
    if cover_path and cover_path.exists():
        audio_file.tags.add(
            APIC(
                encoding=3,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=cover_path.read_bytes(),
            )
        )
    audio_file.save()

    mp3_info = MP3(str(output_mp3))
    duration_sec = int(round(mp3_info.info.length))
    size_bytes = output_mp3.stat().st_size
    mm, ss = divmod(duration_sec, 60)
    meta = {
        "mp3_path": str(output_mp3),
        "size_bytes": size_bytes,
        "duration_seconds": duration_sec,
        "duration_formatted": f"{mm:02d}:{ss:02d}",
    }
    print(f"[TTS] DONE: {json.dumps(meta, ensure_ascii=False)}")
    return meta


def main():
    parser = argparse.ArgumentParser(description="Faili Meçhul Geceler GPU TTS Engine")
    parser.add_argument("--script", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--anchor-wav", type=Path, default=DEFAULT_ANCHOR_WAV)
    parser.add_argument("--anchor-txt", type=Path, default=DEFAULT_ANCHOR_TXT)
    parser.add_argument("--title", type=str, default="")
    parser.add_argument("--episode", type=int, default=None)
    parser.add_argument("--cover", type=Path, default=DEFAULT_COVER)
    parser.add_argument("--cfg", type=float, default=2.0)
    parser.add_argument("--steps", type=int, default=12)
    args = parser.parse_args()

    render_episode(
        script_path=args.script,
        output_mp3=args.output,
        anchor_wav=args.anchor_wav,
        anchor_txt=args.anchor_txt,
        cfg_value=args.cfg,
        inference_timesteps=args.steps,
        title=args.title,
        episode_num=args.episode,
        cover_path=args.cover,
    )


if __name__ == "__main__":
    main()
