import sys, json, soundfile as sf
from kokoro_onnx import Kokoro
k = Kokoro("/home/claude/tts/kokoro.onnx", "/home/claude/tts/voices.bin")
voice, lang, out = sys.argv[1], sys.argv[2], sys.argv[3]
lines = json.loads(sys.argv[4])
for i, line in enumerate(lines):
    s, sr = k.create(line, voice=voice, speed=1.1, lang=lang)
    sf.write(f"{out}_{i}.wav", s, sr)
    print(i, round(len(s)/sr, 2))
