"""Face sampling subprocess: python -m worker.pipeline.facetrack <video> <start> <end> <out.json> [step] [--haar]

Isolated in its own process because cv2 and av both bundle libavdevice.
Detector: OpenCV YuNet (worker/models/*.onnx); falls back to Haar frontal + profile (+ mirrored) if the model
is missing or fails. Output (normalised 0..1):
{"width","height","detector","step","samples":[{"t": rel_seconds,
   "faces":[{"cx","cy","w","h","score","motion"}]}]}
`motion` = mean abs frame difference in the lower half of the face box over ~0.1 s (mouth activity proxy).
"""
import json
import os
import sys

MODEL = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "face_detection_yunet_2023mar.onnx")
WORK_W = 640


def _iou(a, b):
    ax0, ay0, ax1, ay1 = a[0], a[1], a[0] + a[2], a[1] + a[3]
    bx0, by0, bx1, by1 = b[0], b[1], b[0] + b[2], b[1] + b[3]
    iw, ih = min(ax1, bx1) - max(ax0, bx0), min(ay1, by1) - max(ay0, by0)
    if iw <= 0 or ih <= 0:
        return 0.0
    i = iw * ih
    return i / (a[2] * a[3] + b[2] * b[3] - i)


def _dedupe(boxes, thr=0.4):
    out = []
    for b in sorted(boxes, key=lambda b: -b[2] * b[3]):
        if all(_iou(b, o) < thr for o in out):
            out.append(b)
    return out


class Detector:
    def __init__(self, force_haar=False):
        import cv2
        self.cv2 = cv2
        self.yunet = None
        self.name = "haar"
        if not force_haar and os.path.exists(MODEL):
            try:
                self.yunet = cv2.FaceDetectorYN.create(MODEL, "", (WORK_W, WORK_W), 0.6, 0.3, 20)
                self.name = "yunet"
            except Exception:
                self.yunet = None
        if self.yunet is None:
            if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5.x dropped the legacy cascades
                self.front = self.prof = None
                return
            h = cv2.data.haarcascades
            self.front = cv2.CascadeClassifier(h + "haarcascade_frontalface_default.xml")
            self.prof = cv2.CascadeClassifier(h + "haarcascade_profileface.xml")

    def detect(self, small):
        """small: BGR image at working size. Returns [(x,y,w,h,score)] in small-image pixels."""
        cv2 = self.cv2
        if self.yunet is not None:
            self.yunet.setInputSize((small.shape[1], small.shape[0]))
            _, f = self.yunet.detect(small)
            return [] if f is None else [(float(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[14])) for r in f]
        if self.front is None:
            return []
        gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        ms = (max(20, int(small.shape[1] * 0.04)),) * 2
        boxes = [tuple(map(float, b)) for b in self.front.detectMultiScale(gray, 1.1, 5, minSize=ms)]
        boxes += [tuple(map(float, b)) for b in self.prof.detectMultiScale(gray, 1.1, 4, minSize=ms)]
        flipped = cv2.flip(gray, 1)
        W = gray.shape[1]
        for (x, y, w, h) in self.prof.detectMultiScale(flipped, 1.1, 4, minSize=ms):
            boxes.append((float(W - x - w), float(y), float(w), float(h)))
        return [(x, y, w, h, 0.5) for (x, y, w, h) in _dedupe(boxes)]


def _mouth_motion(g0, g1, box):
    x, y, w, h = [int(round(v)) for v in box]
    y0 = y + h // 2
    x0, x1 = max(0, x), min(g0.shape[1], x + w)
    y0, y1 = max(0, y0), min(g0.shape[0], y + h)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return 0.0
    import numpy as np
    d = np.abs(g0[y0:y1, x0:x1].astype("float32") - g1[y0:y1, x0:x1].astype("float32"))
    return float(d.mean() / 255.0)


def run(video: str, start: float, end: float, out: str, step: float = 0.25, force_haar: bool = False):
    """Sequential decode of just [start,end]: one seek, then grab() frames in order (a seek per sample would
    re-decode a whole GOP each time). Frames are resized to WORK_W before detection."""
    import cv2
    cap = cv2.VideoCapture(video)
    W = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    H = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    det = Detector(force_haar)
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    cur = 0  # index (relative to clip start) of the next frame cap will deliver

    def small_of(frame):
        scale = WORK_W / frame.shape[1] if frame.shape[1] > WORK_W else 1.0
        return cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale != 1.0 else frame

    samples, k = [], 0
    while start + k * step < end:
        target = int(round(k * step * fps))
        ok = True
        while cur < target:
            ok = cap.grab()
            if not ok:
                break
            cur += 1
        if not ok:
            break
        ok, frame = cap.read()
        cur += 1
        if not ok:
            break
        small = small_of(frame)
        sw, sh = small.shape[1], small.shape[0]
        boxes = det.detect(small)
        g0 = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        g1 = g0
        if boxes:
            for _ in range(2):
                if not cap.grab():
                    break
                cur += 1
            ok2, f2 = cap.read()
            if ok2:
                cur += 1
                g1 = cv2.cvtColor(cv2.resize(f2, (sw, sh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        faces = []
        for (x, y, w, h, sc) in boxes:
            faces.append({"cx": round((x + w / 2) / sw, 4), "cy": round((y + h / 2) / sh, 4),
                          "w": round(w / sw, 4), "h": round(h / sh, 4), "score": round(sc, 3),
                          "motion": round(_mouth_motion(g0, g1, (x, y, w, h)), 4)})
        samples.append({"t": round(k * step, 3), "faces": faces})
        k += 1
    cap.release()
    with open(out, "w") as f:
        json.dump({"width": W, "height": H, "detector": det.name, "step": step, "samples": samples}, f)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    run(args[0], float(args[1]), float(args[2]), args[3], float(args[4]) if len(args) > 4 else 0.25,
        "--haar" in sys.argv)
