import sys
from PIL import Image, ImageOps
for f in sys.argv[1:]:
    im = Image.open(f); w, h = im.size; left = im.crop((0, 0, w // 2, h))
    out = Image.new("RGB", (w, h)); out.paste(left, (0, 0)); out.paste(ImageOps.mirror(left), (w // 2, 0)); out.save(f, quality=94)
