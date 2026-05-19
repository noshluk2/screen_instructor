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
