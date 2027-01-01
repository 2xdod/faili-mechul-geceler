import argparse
import concurrent.futures
import io
import json
import os
import re
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types
from mutagen.id3 import APIC, ID3, TALB, TCON, TIT2, TPE1, TRCK
from mutagen.mp3 import MP3

ROOT = Path(r"f:\Podcast\Faili_Mechul")
COVER_JPG = ROOT / "docs" / "cover" / "karanlik-dosya-artwork-3000.jpg"
DEFAULT_MODEL = "gemini-3.8-flash-tts"
DEFAULT_NARRATOR_VOICE = "Charon"
DEFAULT_HOST_VOICE = "Kore"

SPEAKER_STYLES = {
    "Anlatıcı": "Sakin, tok, gizemli ve gerilimli gece yarısı belgesel anlatıcısı",
    "Sunucu": "Ciddi, meraklı, sakin ve akıcı true crime podcast sunucusu",
}

SPEAKER_LINE_RE = re.compile(r"^(Sunucu|Anlatıcı|Anlatici)\s*:\s*(.+)$")


def get_client() -> genai.Client:
    load_dotenv(ROOT / ".env")
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY bulunamadi! Lutfen f:\\Podcast\\Faili_Mechul\\.env dosyasina "
            "GEMINI_API_KEY=... seklinde ekleyin."
        )
    return genai.Client(
        api_key=api_key.strip(),
        http_options=types.HttpOptions(api_version="v1beta"),
    )


def parse_dialogue_turns(text: str) -> list[tuple[str, str]]:
    """Parse 'Sunucu: ...' / 'Anlatıcı: ...' dialogue turns. Returns empty list if single-speaker."""
    turns: list[tuple[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = SPEAKER_LINE_RE.match(line)
        if m:
            spk = "Anlatıcı" if m.group(1) in ("Anlatıcı", "Anlatici") else "Sunucu"
            body = re.sub(r"\s+", " ", m.group(2).strip())
            if body:
                turns.append((spk, body))
        elif turns:
            # Continuation paragraph of the current speaker
            spk, prev = turns[-1]
            clean_line = re.sub(r"\s+", " ", line)
            turns[-1] = (spk, f"{prev} {clean_line}")
    speakers = {s for s, _ in turns}
    return turns if len(speakers) >= 2 else []


def split_dialogue_chunks(turns: list[tuple[str, str]], max_chars: int = 1950) -> list[list[tuple[str, str]]]:
    """Group dialogue turns into chunks <= max_chars, preferring to split right before a Sunucu turn."""
    chunks: list[list[tuple[str, str]]] = []
    buf: list[tuple[str, str]] = []
    buf_len = 0

    for spk, body in turns:
        turn_len = len(body) + 12
        # Prefer starting a new chunk on a Sunucu question when buffer is already substantial
        if buf and spk == "Sunucu" and buf_len >= int(max_chars * 0.65):
            chunks.append(buf)
            buf = [(spk, body)]
            buf_len = turn_len
            continue
        if buf and buf_len + turn_len > max_chars:
            chunks.append(buf)
            buf = [(spk, body)]
            buf_len = turn_len
        else:
            buf.append((spk, body))
            buf_len += turn_len
    if buf:
        chunks.append(buf)
    return chunks


def split_single_chunks(text: str, max_chars: int = 1950) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        para = re.sub(r"\s+", " ", para)
        if not buf:
            buf = para
        elif len(buf) + 2 + len(para) <= max_chars:
            buf = f"{buf}\n\n{para}"
        else:
            chunks.append(buf)
            buf = para
    if buf:
        chunks.append(buf)
    return chunks


def synthesize_chunk(
    client: genai.Client,
    chunk: str | list[tuple[str, str]],
    narrator_voice: str,
    host_voice: str,
    model: str,
    idx: int,
    total: int,
    cache_file: Path | None = None,
    max_retries: int = 4,
) -> bytes:
    if cache_file and cache_file.exists() and cache_file.stat().st_size > 1000:
        audio_bytes = cache_file.read_bytes()
        arr, sr = extract_pcm_and_sr(audio_bytes)
        print(f"  [{idx}/{total}] ONBELLEKTEN {len(arr) / sr:.1f}s ses yuklendi")
        return audio_bytes

    if isinstance(chunk, list):
        parts = [
            types.Part(
                text=txt,
                speech_metadata=types.SpeechMetadata(
                    speaker=spk,
                    style=SPEAKER_STYLES.get(spk, SPEAKER_STYLES["Anlatıcı"]),
                ),
            )
            for spk, txt in chunk
        ]
        contents = types.Content(role="user", parts=parts)
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                language_code="tr-TR",
                multi_speaker_voice_config=types.MultiSpeakerVoiceConfig(
                    speaker_voice_configs=[
                        types.SpeakerVoiceConfig(
                            speaker="Anlatıcı",
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=narrator_voice)
                            ),
                        ),
                        types.SpeakerVoiceConfig(
                            speaker="Sunucu",
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=host_voice)
                            ),
                        ),
                    ]
                ),
            ),
        )
    else:
        contents = chunk
        config = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                language_code="tr-TR",
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=narrator_voice)
                ),
            ),
        )

    for attempt in range(1, max_retries + 1):
        t0 = time.time()
        try:
            response = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
            resp_parts = response.candidates[0].content.parts
            audio_bytes = b"".join(
                p.inline_data.data
                for p in resp_parts
                if getattr(p, "inline_data", None) and p.inline_data.data
            )
            if not audio_bytes:
                raise RuntimeError("Bos ses yaniti dondu.")
            if cache_file:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_bytes(audio_bytes)
            arr, sr = extract_pcm_and_sr(audio_bytes)
            print(f"  [{idx}/{total}] {len(arr) / sr:.1f}s ses uretildi ({time.time() - t0:.1f}s)")
            return audio_bytes
        except Exception as exc:
            err_str = str(exc)
            if "INVALID_ARGUMENT" in err_str or "GenerateRequestsPerDay" in err_str:
                print(f"  [{idx}/{total}] Durdurulan hata: {err_str[:260]}")
                raise
            m_delay = re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+)", err_str)
            wait = int(m_delay.group(1)) + 2 if m_delay else min(45, 5 * attempt)
            print(f"  [{idx}/{total}] Hata (deneme {attempt}/{max_retries}): {err_str[:160]} -> {wait}s bekleniyor")
            if attempt == max_retries:
                raise
            time.sleep(wait)
    raise RuntimeError("Unreachable")


def extract_pcm_and_sr(raw: bytes, default_sr: int = 24000) -> tuple[np.ndarray, int]:
    """Decode WAV (stripping RIFF header and trailing C2PA/IPTC metadata chunks) or raw 16-bit PCM."""
    if raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        with wave.open(io.BytesIO(raw), "rb") as wf:
            sr = wf.getframerate()
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            frames = wf.readframes(wf.getnframes())
        if sampwidth != 2:
            raise ValueError(f"Beklenmeyen sample width: {sampwidth}")
        arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            arr = arr.reshape(-1, channels).mean(axis=1)
        return arr, sr

    even_len = len(raw) - (len(raw) % 2)
    arr = np.frombuffer(raw[:even_len], dtype=np.int16).astype(np.float32) / 32768.0
    return arr, default_sr


def apply_smooth_edges(
    arr: np.ndarray,
    sr: int,
    target_rms: float | None = None,
    fade_in_ms: float = 15.0,
    fade_out_ms: float = 25.0,
) -> np.ndarray:
    """Remove DC offset, gently match chunk RMS loudness, and apply short cosine fades."""
    if arr.size == 0:
        return arr
    arr = arr - float(np.mean(arr))
    if target_rms and target_rms > 1e-4:
        rms = float(np.sqrt(np.mean(arr * arr)))
        if rms > 1e-4:
            gain = float(np.clip(target_rms / rms, 0.70, 1.42))  # +/- 3 dB max
            arr = arr * gain
    n_in = min(int(sr * fade_in_ms / 1000.0), arr.size // 4)
    n_out = min(int(sr * fade_out_ms / 1000.0), arr.size // 4)
    if n_in > 1:
        ramp_in = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, n_in, dtype=np.float32)))
        arr[:n_in] *= ramp_in
    if n_out > 1:
        ramp_out = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, n_out, dtype=np.float32)))
        arr[-n_out:] *= ramp_out
    return np.clip(arr, -0.99, 0.99)


def master_pcm_to_mp3(
    pcm_chunks: list[bytes],
    out_mp3: Path,
    title: str,
    episode_num: int,
    pause_sec: float = 0.65,
) -> dict:
    sample_rate = 24000
    raw_arrays: list[np.ndarray] = []
    for raw in pcm_chunks:
        arr, sr = extract_pcm_and_sr(raw, default_sr=sample_rate)
        sample_rate = sr
        raw_arrays.append(arr)

    rms_vals = [float(np.sqrt(np.mean(a * a))) for a in raw_arrays if a.size > 0]
    median_rms = float(np.median(rms_vals)) if rms_vals else None
    decoded_segments = [apply_smooth_edges(a, sample_rate, target_rms=median_rms) for a in raw_arrays]

    silence = np.zeros(int(sample_rate * pause_sec), dtype=np.float32)
    pieces: list[np.ndarray] = []
    for i, seg in enumerate(decoded_segments):
        pieces.append(seg)
        if i < len(decoded_segments) - 1:
            pieces.append(silence)
    full_audio = np.concatenate(pieces) if pieces else np.zeros(1, dtype=np.float32)
    joined_pcm = (np.clip(full_audio, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()

    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    with tempfile.TemporaryDirectory() as tmp:
        raw_wav = Path(tmp) / "raw.wav"
        with wave.open(str(raw_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(joined_pcm)

        subprocess.run(
            [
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
                str(out_mp3),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    mp3 = MP3(str(out_mp3), ID3=ID3)
    try:
        mp3.add_tags()
    except Exception:
        pass
    mp3.tags.add(TIT2(encoding=3, text=title))
    mp3.tags.add(TPE1(encoding=3, text="Podcast Stüdyosu"))
    mp3.tags.add(TALB(encoding=3, text="Faili Meçhul Geceler"))
    mp3.tags.add(TCON(encoding=3, text="Podcast"))
    mp3.tags.add(TRCK(encoding=3, text=str(episode_num)))
    if COVER_JPG.exists():
        mp3.tags.add(
            APIC(
                encoding=3,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=COVER_JPG.read_bytes(),
            )
        )
    mp3.save()

    info = MP3(str(out_mp3))
    dur_s = int(round(info.info.length))
    duration_fmt = f"{dur_s // 60:02d}:{dur_s % 60:02d}"
    size_bytes = out_mp3.stat().st_size
    return {
        "mp3": str(out_mp3),
        "duration": duration_fmt,
        "duration_seconds": dur_s,
        "size_bytes": size_bytes,
    }


def main():
    p = argparse.ArgumentParser(description="Gemini API TTS podcast uretici (tekli ve 2 kisilik diyalog)")
    p.add_argument("--script", required=True, type=Path, help="Senaryo .txt dosyasi")
    p.add_argument("--out", required=True, type=Path, help="Cikti .mp3 dosyasi")
    p.add_argument("--title", default="Faili Meçhul Geceler")
    p.add_argument("--episode", type=int, default=9)
    p.add_argument("--voice", default=DEFAULT_NARRATOR_VOICE, help="Anlatici sesi (varsayilan: Charon)")
    p.add_argument("--host-voice", default=DEFAULT_HOST_VOICE, help="Sunucu sesi (varsayilan: Kore)")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--workers", type=int, default=1, help="Es zamanli istek sayisi (Free Tier icin 1 onerilir)")
    p.add_argument("--max-chars", type=int, default=1950)
    args = p.parse_args()

    client = get_client()
    script_text = args.script.read_text(encoding="utf-8")

    turns = parse_dialogue_turns(script_text)
    if turns:
        chunks: list = split_dialogue_chunks(turns, max_chars=args.max_chars)
        mode_tag = f"duo_{args.voice}_{args.host_voice}"
        print(
            f"[TTS] 2 KISILIK DIYALOG | {len(script_text.split())} kelime | "
            f"{len(turns)} replik -> {len(chunks)} parca | model={args.model} | "
            f"Anlatici={args.voice}, Sunucu={args.host_voice}"
        )
    else:
        chunks = split_single_chunks(script_text, max_chars=args.max_chars)
        mode_tag = f"solo_{args.voice}"
        print(
            f"[TTS] TEK ANLATICI | {len(script_text.split())} kelime -> "
            f"{len(chunks)} parca | model={args.model} | ses={args.voice}"
        )

    safe_model = re.sub(r"[^a-zA-Z0-9_-]+", "_", args.model)
    cache_dir = args.out.parent / ".cache" / f"{args.out.stem}_{safe_model}_{mode_tag}_c{args.max_chars}"

    t_start = time.time()
    results: list[bytes | None] = [None] * len(chunks)

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        future_map = {
            pool.submit(
                synthesize_chunk,
                client,
                ch,
                args.voice,
                args.host_voice,
                args.model,
                i + 1,
                len(chunks),
                cache_dir / f"chunk_{i + 1:02d}.pcm",
            ): i
            for i, ch in enumerate(chunks)
        }
        for fut in concurrent.futures.as_completed(future_map):
            idx = future_map[fut]
            results[idx] = fut.result()

    pcm_chunks = [r for r in results if r is not None]
    meta = master_pcm_to_mp3(pcm_chunks, args.out, args.title, args.episode)
    meta["elapsed_seconds"] = round(time.time() - t_start, 1)
    print("[TTS] TAMAMLANDI:", json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
