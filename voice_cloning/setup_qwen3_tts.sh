#!/usr/bin/env bash
set -e

PROJECT_DIR="$HOME/qwen3_tts_local"
VENV_DIR="$PROJECT_DIR/.venv"
MODEL_SIZE="${1:-0.6B}"   # use 0.6B default, or run: ./setup_qwen3_tts.sh 1.7B

echo "======================================"
echo " Qwen3-TTS Offline Voice Clone Setup"
echo " Project: $PROJECT_DIR"
echo " Model size: $MODEL_SIZE"
echo "======================================"

mkdir -p "$PROJECT_DIR"
cd "$PROJECT_DIR"

if [ "${SKIP_INSTALL:-0}" = "1" ]; then
  echo ""
  echo "[1-6/8] Skipping package install because SKIP_INSTALL=1."
  if [ ! -x "$VENV_DIR/bin/huggingface-cli" ]; then
    echo "Missing venv or huggingface-cli at:"
    echo "  $VENV_DIR"
    echo "Run without SKIP_INSTALL=1 first."
    exit 1
  fi
  source "$VENV_DIR/bin/activate"
else

echo ""
echo "[1/8] Checking system packages..."

if ! command -v python3.12 >/dev/null 2>&1; then
  echo "python3.12 not found."
  echo "Install it first with:"
  echo "sudo apt update && sudo apt install -y python3.12 python3.12-venv python3.12-dev ffmpeg git"
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg not found."
  echo "Install it with:"
  echo "sudo apt update && sudo apt install -y ffmpeg"
  exit 1
fi

echo ""
echo "[2/8] Creating Python venv..."
python3.12 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

echo ""
echo "[3/8] Upgrading pip..."
python -m pip install --upgrade pip setuptools wheel

echo ""
echo "[4/8] Installing PyTorch CUDA 12.8 build for RTX 50-series..."
pip install --upgrade torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128

echo ""
echo "[5/8] Installing Qwen3-TTS and tools..."
pip install --upgrade qwen-tts "huggingface_hub[cli]" soundfile accelerate transformers safetensors

echo ""
echo "[6/8] Optional FlashAttention install..."
if [ "${SKIP_FLASH_ATTN:-0}" = "1" ]; then
  echo "Skipping FlashAttention because SKIP_FLASH_ATTN=1."
else
  echo "This can fail depending on your compiler/CUDA setup. If it fails, setup will continue."
  set +e
  MAX_JOBS="${MAX_JOBS:-4}" pip install --upgrade flash-attn --no-build-isolation
  FLASH_STATUS=$?
  set -e

  if [ "$FLASH_STATUS" -eq 0 ]; then
    echo "FlashAttention installed."
  else
    echo "FlashAttention install failed/skipped. Qwen3-TTS can still run with default attention."
  fi
fi

fi

echo ""
echo "[7/8] Creating folders..."
mkdir -p models refs outputs scripts

if [ "$MODEL_SIZE" = "1.7B" ]; then
  MODEL_ID="Qwen/Qwen3-TTS-12Hz-1.7B-Base"
  LOCAL_MODEL_DIR="$PROJECT_DIR/models/Qwen3-TTS-12Hz-1.7B-Base"
else
  MODEL_ID="Qwen/Qwen3-TTS-12Hz-0.6B-Base"
  LOCAL_MODEL_DIR="$PROJECT_DIR/models/Qwen3-TTS-12Hz-0.6B-Base"
fi

TOKENIZER_ID="Qwen/Qwen3-TTS-Tokenizer-12Hz"
LOCAL_TOKENIZER_DIR="$PROJECT_DIR/models/Qwen3-TTS-Tokenizer-12Hz"

echo ""
echo "[8/8] Downloading model for offline use..."
echo "Tokenizer: $TOKENIZER_ID"
huggingface-cli download "$TOKENIZER_ID" --local-dir "$LOCAL_TOKENIZER_DIR"

echo "Model: $MODEL_ID"
huggingface-cli download "$MODEL_ID" --local-dir "$LOCAL_MODEL_DIR"

echo ""
echo "Creating test script..."

cat > "$PROJECT_DIR/test_clone.py" <<PY
import os
import sys
import torch
import soundfile as sf
from qwen_tts import Qwen3TTSModel

PROJECT_DIR = os.path.expanduser("~/qwen3_tts_local")
MODEL_PATH = r"$LOCAL_MODEL_DIR"

REF_AUDIO = os.path.join(PROJECT_DIR, "refs", "my_voice.wav")
REF_TEXT_PATH = os.path.join(PROJECT_DIR, "refs", "my_voice.txt")
OUTPUT_PATH = os.path.join(PROJECT_DIR, "outputs", "qwen3_my_voice_test.wav")

if not os.path.exists(REF_AUDIO):
    print("\\nMissing reference audio:")
    print("  " + REF_AUDIO)
    print("\\nPut your clean 10-30 second voice sample here:")
    print("  ~/qwen3_tts_local/refs/my_voice.wav")
    print("\\nConvert any mp3/m4a/wav to correct format with:")
    print("  ffmpeg -i input.mp3 -t 20 -ac 1 -ar 24000 ~/qwen3_tts_local/refs/my_voice.wav")
    sys.exit(1)

if not os.path.exists(REF_TEXT_PATH):
    print("\\nMissing reference transcript:")
    print("  " + REF_TEXT_PATH)
    print("\\nCreate this file and write the exact words spoken in my_voice.wav")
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

print("\\nLoading model:")
print(MODEL_PATH)

model = Qwen3TTSModel.from_pretrained(
    MODEL_PATH,
    **kwargs,
)

text = """
Welcome to Robotism. In this lesson, we will understand how a mobile robot uses sensors,
mapping, localization, and path planning to move safely in the real world.
"""

print("\\nGenerating cloned voice...")

wavs, sr = model.generate_voice_clone(
    text=text,
    language="English",
    ref_audio=REF_AUDIO,
    ref_text=ref_text,
)

sf.write(OUTPUT_PATH, wavs[0], sr)

print("\\nSaved output:")
print(OUTPUT_PATH)
print("Sample rate:", sr)
print("\\nPlay it with:")
print("ffplay " + OUTPUT_PATH)
PY

cat > "$PROJECT_DIR/run_test.sh" <<'SH'
#!/usr/bin/env bash
set -e
cd "$HOME/qwen3_tts_local"
source .venv/bin/activate

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

python test_clone.py
SH

chmod +x "$PROJECT_DIR/run_test.sh"

cat > "$PROJECT_DIR/convert_voice.sh" <<'SH'
#!/usr/bin/env bash
set -e

if [ -z "$1" ]; then
  echo "Usage:"
  echo "  ./convert_voice.sh input_audio.mp3"
  echo ""
  echo "This creates:"
  echo "  refs/my_voice.wav"
  exit 1
fi

mkdir -p refs

ffmpeg -y -i "$1" -t 20 -ac 1 -ar 24000 refs/my_voice.wav

echo ""
echo "Created refs/my_voice.wav"
echo "Now create transcript:"
echo "  nano refs/my_voice.txt"
echo ""
echo "Write the exact words spoken in the 20-second reference audio."
SH

chmod +x "$PROJECT_DIR/convert_voice.sh"

echo ""
echo "======================================"
echo " Setup complete"
echo "======================================"
echo ""
echo "Next steps:"
echo ""
echo "1. Go to project:"
echo "   cd $PROJECT_DIR"
echo ""
echo "2. Add your voice sample:"
echo "   ./convert_voice.sh /path/to/your_voice.mp3"
echo ""
echo "3. Add exact transcript:"
echo "   nano refs/my_voice.txt"
echo ""
echo "4. Run offline test:"
echo "   ./run_test.sh"
echo ""
echo "5. Play output:"
echo "   ffplay outputs/qwen3_my_voice_test.wav"
echo ""
echo "To install 1.7B later:"
echo "   ./setup_qwen3_tts.sh 1.7B"
echo ""
