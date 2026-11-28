# usage: fastrender.sh  (env passes STYLE/DEF/CAM) args...
export DQ=FAST PREF=FAST BOUNCES=2 LTREE=0 DOF=0
export SAMPLES=${SAMPLES:-3}
if [ "$CAM" = "C" ]; then export HALF=1; fi
python3 /home/claude/b3d/scene3.py -- "$@"
