#!/usr/bin/env bash
# Builds the 3D pull-up muscles Reel and saves it to videos/
set -uo pipefail
ROOT="$PWD"
mkdir -p logs videos
exec > >(tee logs/render.log) 2>&1
set -ex
sudo apt-get update -qq
sudo apt-get install -y -qq ffmpeg libxrender1 libxi6 libxkbcommon0 libsm6 libgl1 libegl1 libxfixes3 libxxf86vm1
python3 -m pip install -q bpy==5.3.0 numpy pillow soundfile kokoro-onnx
sudo mkdir -p /home/claude /usr/share/fonts/truetype/google-fonts
sudo chown "$USER" /home/claude
for d in reel b3d tts; do ln -sfn "$ROOT/$d" "/home/claude/$d"; done
mkdir -p /home/claude/fonts
G=https://github.com/google/fonts/raw/main/ofl
for w in Bold Medium Light Regular; do sudo curl -sSfL -o "/usr/share/fonts/truetype/google-fonts/Poppins-$w.ttf" "$G/poppins/Poppins-$w.ttf"; done
curl -sSfL -o /home/claude/fonts/GreatVibes.ttf "$G/greatvibes/GreatVibes-Regular.ttf"
K=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
curl -sSfL -o tts/kokoro.onnx "$K/kokoro-v1.0.onnx"
curl -sSfL -o tts/voices.bin "$K/voices-v1.0.bin"
cat > /tmp/dc.json <<'JSON'
["Zero to your first pull-up, in thirty days.", "Week one. Scap pulls.", "Week two. Slow negatives.", "Week three. Top holds.", "Week four. Partial pulls.", "Day thirty.", "First pull-up.", "Starts December first. Comment in, and follow for week one."]
JSON
python3 tts/tts.py bm_george en-gb /home/claude/tts/dc "$(cat /tmp/dc.json)"
cd b3d
mkdir -p frames
export STYLE=gold DEF=atlas
CAM=C bash fastrender.sh pull 1080 1920 0 25 | grep -E "^frame|Error"
python3 mirror.py frames/C_*.jpg
CAM=A bash fastrender.sh pull 1080 1920 0 25 | grep -E "^frame|Error"
ls frames | wc -l
python3 composite_dec.py audio
for k in 0 1 2 3; do python3 composite_dec.py chunk $k 4 & done; wait
ls dpart?.mp4 | sed "s/.*/file '&'/" > dparts.txt
ffmpeg -y -loglevel error -f concat -safe 0 -i dparts.txt -i audiod.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 44100 -shortest -movflags +faststart "$ROOT/videos/sw-december-challenge-01.mp4"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$ROOT/videos/sw-december-challenge-01.mp4"
