# Voice References

Place local reference voice files here. Audio files and exact reference transcripts are ignored by git because they may be large or private.

Expected local pair for the default config:

```text
luqman_dataset_20s.wav
luqman_dataset_20s.txt
```

Use your own explicit pair when generating narration:

```bash
screen-instructor lecture samples/video_b.mp4 \
  --generate-voice \
  --voice-ref-audio voice_cloning/qwen3_tts_local/refs/your_voice.wav \
  --voice-ref-text voice_cloning/qwen3_tts_local/refs/your_voice.txt
```
