"""Crop a square around the face in each photo (<photos dir>/<shirt number>.jpeg) and write 240x240 JPEGs as base64.

Usage:
  python3 generator/crop_faces.py PHOTOS_DIR fotos.json figuras/contact_sheet.jpg HAAR_CASCADE_XML

  PHOTOS_DIR          folder with one photo per player, named <shirt number>.jpg, .jpeg or .png
  fotos.json          output: {shirt number: "data:image/jpeg;base64,..."}, read by generate_site.py --fotos
  contact_sheet.jpg   output: contact sheet to check the crops by eye (keep it in the ignored figuras/ folder)
  HAAR_CASCADE_XML    OpenCV frontal-face cascade, e.g. haarcascade_frontalface_default.xml
                      (cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
"""
import base64, glob, io, json, re, sys
import cv2
from PIL import Image, ImageOps

src, out_json, out_sheet = sys.argv[1:4]
casc = cv2.CascadeClassifier(sys.argv[4])
res, report, crops = {}, [], []
for f in sorted(glob.glob(f"{src}/*")):
    name = f.split("/")[-1]
    m = re.fullmatch(r"(\d+)\.(jpe?g|png)", name, re.I)
    if not m:
        report.append(f"{name}: not a shirt number; skipped"); continue
    d = int(m.group(1))
    im = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
    W, H = im.size
    g = cv2.cvtColor(cv2.imread(f), cv2.COLOR_BGR2GRAY)
    faces = casc.detectMultiScale(g, scaleFactor=1.08, minNeighbors=6, minSize=(int(W * 0.04),) * 2)
    if len(faces) == 0:
        report.append(f"{name}: no face detected; the page uses a plain node"); continue
    x, y, w, h = max(faces, key=lambda r: r[2] * r[3])     # largest face
    if len(faces) > 1:
        report.append(f"{name}: {len(faces)} detections, using the largest")
    cx, cy = x + w / 2, y + h * 0.55                          # a bit below the centre so the chin is included
    side = min(w * 2.0, W, H)                                  # face plus some hair and neck
    l = max(0, min(W - side, cx - side / 2)); t = max(0, min(H - side, cy - side / 2))
    crop = im.crop((int(l), int(t), int(l + side), int(t + side))).resize((240, 240), Image.LANCZOS)
    buf = io.BytesIO(); crop.save(buf, "JPEG", quality=82)
    res[d] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    crops.append((d, crop)); report.append(f"{name}: shirt {d}, face {w}x{h} px")
json.dump(res, open(out_json, "w"))
sheet = Image.new("RGB", (240 * 8, 240 * ((len(crops) + 7) // 8)), "white")
for i, (d, c) in enumerate(sorted(crops)):
    sheet.paste(c, ((i % 8) * 240, (i // 8) * 240))
sheet.save(out_sheet, quality=80)
print("\n".join(report)); print(len(res), "photos;", sum(len(v) for v in res.values()) // 1024, "KB in base64")
