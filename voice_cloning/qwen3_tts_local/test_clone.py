import os
import sys
import torch
import soundfile as sf
from qwen_tts import Qwen3TTSModel

PROJECT_DIR = os.path.expanduser("~/qwen3_tts_local")
MODEL_PATH = r"/home/luqman/qwen3_tts_local/models/Qwen3-TTS-12Hz-0.6B-Base"

REF_AUDIO = os.path.join(PROJECT_DIR, "refs", "my_voice.wav")
REF_TEXT_PATH = os.path.join(PROJECT_DIR, "refs", "my_voice.txt")
OUTPUT_PATH = os.path.join(PROJECT_DIR, "outputs", "qwen3_my_voice_test.wav")

if not os.path.exists(REF_AUDIO):
    print("\nMissing reference audio:")
    print("  " + REF_AUDIO)
    print("\nPut your clean 10-30 second voice sample here:")
    print("  ~/qwen3_tts_local/refs/my_voice.wav")
    print("\nConvert any mp3/m4a/wav to correct format with:")
    print("  ffmpeg -i input.mp3 -t 20 -ac 1 -ar 24000 ~/qwen3_tts_local/refs/my_voice.wav")
    sys.exit(1)

if not os.path.exists(REF_TEXT_PATH):
    print("\nMissing reference transcript:")
    print("  " + REF_TEXT_PATH)
    print("\nCreate this file and write the exact words spoken in my_voice.wav")
    print("Example:")
    print("  nano ~/qwen3_tts_local/refs/my_voice.txt")
    sys.exit(1)

with open(REF_TEXT_PATH, "r", encoding="utf-8") as f:
    ref_text = f.read().strip()

if not ref_text:
    raise ValueError("refs/my_voice.txt is empty. Add the exact transcript of your reference audio.")

print("======================================")
print(" Qwen3-TTS Voice Clone Test")
print("======================================")
print("Torch:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())

if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
    print("CUDA capability:", torch.cuda.get_device_capability(0))
    device_map = "cuda:0"
    dtype = torch.bfloat16
else:
    print("WARNING: CUDA not available. CPU will be very slow.")
    device_map = "cpu"
    dtype = torch.float32

kwargs = {
    "device_map": device_map,
    "dtype": dtype,
}

try:
    import flash_attn  # noqa
    if torch.cuda.is_available():
        kwargs["attn_implementation"] = "flash_attention_2"
        print("Using FlashAttention 2")
except Exception:
    print("FlashAttention not available. Using default attention.")

print("\nLoading model:")
print(MODEL_PATH)

model = Qwen3TTSModel.from_pretrained(
    MODEL_PATH,
    **kwargs,
)

text = """
Welcome to Robotism. In this lesson, we will understand how a mobile robot uses sensors,
mapping, localization, and path planning to move safely in the real world.
"""

print("\nGenerating cloned voice...")

wavs, sr = model.generate_voice_clone(
    text=text,
    language="English",
    ref_audio=REF_AUDIO,
    ref_text=ref_text,
)

sf.write(OUTPUT_PATH, wavs[0], sr)

print("\nSaved output:")
print(OUTPUT_PATH)
print("Sample rate:", sr)
print("\nPlay it with:")
print("ffplay " + OUTPUT_PATH)
