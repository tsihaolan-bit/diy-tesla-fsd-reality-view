"""Masks of things that move (vehicles, people, bikes) with YOLO instance segmentation. Static world goes into the
fused memory; masked pixels are drawn only live (no memory), so moving cars never smear or leave ghosts."""
import numpy as np

# COCO ids: person, bicycle, car, motorcycle, bus, train, truck
DYNAMIC = [0, 1, 2, 3, 5, 6, 7]


class Segmenter:
    def __init__(self, weights="yolo11x-seg.pt", device="cuda", conf=0.25):
        from ultralytics import YOLO
        self.model = YOLO(weights)
        self.device, self.conf = device, conf

    def masks(self, images, out_hw, batch=16, dilate=5):
        """images: list of RGB uint8. Returns uint8 masks (N, h, w) at out_hw, 1 = dynamic object."""
        import cv2
        h, w = out_hw
        out = np.zeros((len(images), h, w), np.uint8)
        k = np.ones((dilate, dilate), np.uint8) if dilate else None
        for s in range(0, len(images), batch):
            chunk = [im[..., ::-1] for im in images[s:s + batch]]          # ultralytics expects BGR arrays
            res = self.model.predict(chunk, imgsz=1024, conf=self.conf, classes=DYNAMIC, device=self.device,
                                     verbose=False, retina_masks=True)   # masks at the original image size
            for j, r in enumerate(res):
                if r.masks is None:
                    continue
                m = r.masks.data.any(0).float().cpu().numpy()             # (H, W) of the input image
                m = cv2.resize(m, (w, h), interpolation=cv2.INTER_LINEAR) > 0.5
                if k is not None:
                    m = cv2.dilate(m.astype(np.uint8), k) > 0
                out[s + j] = m
        return out
