"""Face sampling subprocess: python -m worker.pipeline.facetrack <video> <start> <end> <out.json>

Isolated in its own process because cv2 and av both bundle libavdevice.
Output: {"width","height","samples":[{"t":rel_seconds,"faces":[{"cx","cy","w"}]}]} (normalised).
"""
import json
import sys


def run(video: str, start: float, end: float, out: str, step: float = 0.5):
    import cv2
    cap = cv2.VideoCapture(video)
    W = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    H = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    samples = []
    t = 0.0
    while start + t < end:
        cap.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        scale = 480.0 / frame.shape[1] if frame.shape[1] > 480 else 1.0
        small = cv2.resize(frame, None, fx=scale, fy=scale) if scale != 1.0 else frame
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        found = det.detectMultiScale(gray, 1.1, 5, minSize=(max(20, int(small.shape[1] * 0.04)),) * 2)
        sw, sh = small.shape[1], small.shape[0]
        faces = [{"cx": float((x + w / 2) / sw), "cy": float((y + h / 2) / sh), "w": float(w / sw)}
                 for (x, y, w, h) in found]
        samples.append({"t": round(t, 3), "faces": faces})
        t += step
    cap.release()
    with open(out, "w") as f:
        json.dump({"width": W, "height": H, "samples": samples}, f)


if __name__ == "__main__":
    run(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4])
