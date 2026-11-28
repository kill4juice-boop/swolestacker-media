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
python3 tts/tts.py bm_george en-gb /home/claude/tts/v '["You cant do a pull-up because youre using the wrong muscles.", "Beginners yank with their arms. But the real engine is your lats, the biggest muscles on your back.", "Step one. Pull your shoulder blades down first. Thats your lower traps switching on.", "Step two. Drive your elbows down to your hips. Now your lats and teres major do the work.", "Save this for your next session. My full thirty day pull-up plan is in my bio."]'
cd b3d
mkdir -p frames
export STYLE=gold DEF=atlas
CAM=C bash fastrender.sh pull 1080 1920 0 25 | grep -E "^frame|Error"
CAM=C bash fastrender.sh scap 1080 1920 0 17 | grep -E "^frame|Error"
python3 mirror.py frames/C_*.jpg
CAM=A bash fastrender.sh pull 720 1280 0 25 | grep -E "^frame|Error"
CAM=A bash fastrender.sh scap 720 1280 0 17 | grep -E "^frame|Error"
ls frames | wc -l
python3 composite.py audio
for k in 0 1 2 3; do python3 composite.py chunk $k 4 & done; wait
ls part?.mp4 | sed "s/.*/file '&'/" > parts.txt
ffmpeg -y -loglevel error -f concat -safe 0 -i parts.txt -i audio.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 44100 -shortest -movflags +faststart "$ROOT/videos/sw-pullup-muscles-01.mp4"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$ROOT/videos/sw-pullup-muscles-01.mp4"
