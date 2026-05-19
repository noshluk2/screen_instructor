from __future__ import annotations

import argparse
import os
import re
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel


ROOT = Path(__file__).resolve().parents[2]
VOICE_DIR = Path(__file__).resolve().parent

DEFAULT_MODEL_PATH = VOICE_DIR / "models" / "Qwen3-TTS-12Hz-0.6B-Base"
DEFAULT_REF_AUDIO = VOICE_DIR / "refs" / "luqman_dataset_20s.wav"
DEFAULT_REF_TEXT = VOICE_DIR / "refs" / "luqman_dataset_20s.txt"
DEFAULT_SCRIPT_PATH = ROOT / "workspace" / "runs" / "sample_video_a" / "script" / "lecture_ready_transcript.md"
DEFAULT_OUTPUT_DIR = ROOT / "workspace" / "runs" / "sample_video_a" / "audio"
DEFAULT_CHUNKS_DIR = DEFAULT_OUTPUT_DIR / "lecture_ready_voice_chunks"
DEFAULT_FINAL_WAV = DEFAULT_OUTPUT_DIR / "lecture_ready_voice_clone.wav"
DEFAULT_LANGUAGE = os.environ.get("QWEN_TTS_LANGUAGE", "Auto")


def clean_for_speech(text: str) -> str:
    text = text.replace("`", "")
    text = text.replace("## ", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def load_sections(path: Path) -> list[str]:
    sections: list[str] = []
    current: list[str] = []

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            if current:
                sections.append(clean_for_speech(" ".join(current)))
                current = []
            continue
        current.append(line)

    if current:
        sections.append(clean_for_speech(" ".join(current)))

    return [section for section in sections if section]


def load_model(model_path: Path) -> Qwen3TTSModel:
    if torch.cuda.is_available():
        device_map = "cuda:0"
        dtype = torch.bfloat16
    else:
        device_map = "cpu"
        dtype = torch.float32

    kwargs = {
        "device_map": device_map,
        "dtype": dtype,
    }

    try:
        import flash_attn  # noqa: F401

        if torch.cuda.is_available():
            kwargs["attn_implementation"] = "flash_attention_2"
            print("Using FlashAttention 2")
    except Exception:
        print("FlashAttention not available. Using default attention.")

    print(f"Loading model from {model_path}")
    return Qwen3TTSModel.from_pretrained(str(model_path), **kwargs)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate lecture narration with local Qwen3 TTS voice cloning.")
    parser.add_argument("--script", default=str(DEFAULT_SCRIPT_PATH), help="Voice-ready transcript Markdown.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Directory for final audio outputs.")
    parser.add_argument("--chunks-dir", default=str(DEFAULT_CHUNKS_DIR), help="Directory for per-section WAV chunks.")
    parser.add_argument("--final-wav", default=str(DEFAULT_FINAL_WAV), help="Final stitched WAV path.")
    parser.add_argument("--ref-audio", default=str(DEFAULT_REF_AUDIO), help="Reference voice WAV.")
    parser.add_argument("--ref-text", default=str(DEFAULT_REF_TEXT), help="Exact transcript for reference voice WAV.")
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_PATH), help="Local Qwen3 TTS model directory.")
    parser.add_argument("--language", default=DEFAULT_LANGUAGE, help="Generation language, usually Auto or English.")
    parser.add_argument("--temperature", type=float, default=0.85)
    parser.add_argument("--top-p", type=float, default=0.95)
    parser.add_argument("--top-k", type=int, default=50)
    parser.add_argument("--max-new-tokens", type=int, default=2048)
    parser.add_argument("--silence-sec", type=float, default=0.35)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    model_path = Path(args.model_dir)
    ref_audio = Path(args.ref_audio)
    ref_text = Path(args.ref_text) if args.ref_text else None
    script_path = Path(args.script)
    output_dir = Path(args.output_dir)
    chunks_dir = Path(args.chunks_dir)
    final_wav = Path(args.final_wav)

    if not ref_audio.exists():
        raise FileNotFoundError(f"Missing reference audio: {ref_audio}")
    if not script_path.exists():
        raise FileNotFoundError(f"Missing lecture script: {script_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    chunks_dir.mkdir(parents=True, exist_ok=True)
    final_wav.parent.mkdir(parents=True, exist_ok=True)

    sections = load_sections(script_path)
    if not sections:
        raise ValueError(f"No speakable text found in {script_path}")

    print("======================================")
    print(" Lecture Voice Clone Generation")
    print("======================================")
    print("Torch:", torch.__version__)
    print("CUDA available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        print("GPU:", torch.cuda.get_device_name(0))
    print("Sections:", len(sections))
    print("Reference:", ref_audio)
    print("Reference text:", ref_text if ref_text and ref_text.exists() else "not found; using speaker embedding only")
    print("Language:", args.language)
    print("Output:", final_wav)

    model = load_model(model_path)
    if ref_text and ref_text.exists() and ref_text.read_text(encoding="utf-8").strip():
        ref_text_value = ref_text.read_text(encoding="utf-8").strip()
        print("Clone mode: ICL reference audio + exact reference text")
        prompt_items = model.create_voice_clone_prompt(
            ref_audio=str(ref_audio),
            ref_text=ref_text_value,
            x_vector_only_mode=False,
        )
    else:
        print("Clone mode: speaker embedding only")
        prompt_items = model.create_voice_clone_prompt(
            ref_audio=str(ref_audio),
            x_vector_only_mode=True,
        )

    all_wavs: list[np.ndarray] = []
    sample_rate = None
    silence = None

    for index, section in enumerate(sections, start=1):
        print(f"\nGenerating section {index:02d}/{len(sections)}")
        print(section[:160] + ("..." if len(section) > 160 else ""))

        wavs, sr = model.generate_voice_clone(
            text=section,
            language=args.language,
            voice_clone_prompt=prompt_items,
            max_new_tokens=args.max_new_tokens,
            temperature=args.temperature,
            top_p=args.top_p,
            top_k=args.top_k,
        )

        if sample_rate is None:
            sample_rate = sr
            silence = np.zeros(int(sr * args.silence_sec), dtype=np.float32)
        elif sr != sample_rate:
            raise ValueError(f"Sample rate changed from {sample_rate} to {sr}")

        wav = np.asarray(wavs[0], dtype=np.float32)
        chunk_path = chunks_dir / f"section_{index:02d}.wav"
        sf.write(chunk_path, wav, sr)
        all_wavs.append(wav)
        all_wavs.append(silence)
        print(f"Saved chunk: {chunk_path}")

    final = np.concatenate(all_wavs[:-1]) if all_wavs else np.array([], dtype=np.float32)
    peak = float(np.max(np.abs(final))) if final.size else 0.0
    if peak > 0.98:
        final = final / peak * 0.98

    sf.write(final_wav, final, sample_rate)
    duration = final.shape[0] / float(sample_rate)
    print("\nSaved final output:")
    print(final_wav)
    print(f"Sample rate: {sample_rate}")
    print(f"Duration: {duration:.2f} seconds")


if __name__ == "__main__":
    main()
