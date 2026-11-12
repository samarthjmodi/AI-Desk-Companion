"""Local face descriptors for temporary, anonymous visitor comparison."""
from __future__ import annotations

import io
import sys
import threading

import numpy as np
from PIL import Image

from companion.config import ROOT

import av

MAX_FRAME_BYTES = 128 * 1024
MAX_FRAME_SIDE = 640


class FacePresence:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None

    def detect(self, image: bytes) -> bool:
        return self.analyze(image)["present"]

    def analyze(self, image: bytes) -> dict:
        if not image or len(image) > MAX_FRAME_BYTES:
            raise ValueError("Send a camera JPEG smaller than 128 KB.")
        # Check dimensions before decoding pixels; reject huge compressed images.
        try:
            with av.open(io.BytesIO(image)) as container:
                video = container.streams.video[0]
                if container.format.name != "jpeg_pipe" or not (
                    1 <= video.width <= MAX_FRAME_SIDE and 1 <= video.height <= MAX_FRAME_SIDE
                ):
                    raise ValueError("Send a JPEG no larger than 640 by 640 pixels.")
        except (av.error.FFmpegError, IndexError) as exc:
            raise ValueError("The camera image is not a valid JPEG.") from exc
        if sys.platform != "darwin":
            raise RuntimeError("Local face detection currently requires the personal Mac.")
        import objc
        import Vision
        from Foundation import NSData

        with self._lock, objc.autorelease_pool():
            data = NSData.dataWithBytes_length_(image, len(image))
            request = Vision.VNDetectFaceLandmarksRequest.alloc().init()
            handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, {})
            success, error = handler.performRequests_error_([request], None)
            if not success:
                raise ValueError("The camera image could not be analyzed.")
            faces = [face for face in request.results() or [] if face.confidence() >= 0.7]
            descriptors = []
            if faces:
                with Image.open(io.BytesIO(image)) as decoded:
                    rgb = decoded.convert("RGB")
                # Keep CPU and response size bounded in a crowded scene.
                for face in sorted(faces, key=lambda f: f.boundingBox().size.width, reverse=True)[:4]:
                    points = face_points(face, rgb.width, rgb.height)
                    if points is not None:
                        descriptors.append(self._embedding(align_face(rgb, points)).tolist())
            return {"present": bool(faces), "faces": descriptors}

    def _embedding(self, aligned: Image.Image) -> np.ndarray:
        if self._model is None:
            import onnxruntime as ort
            model_path = ROOT / "data" / "models" / "sface.onnx"
            if not model_path.is_file():
                raise RuntimeError("Run scripts/setup_face_model.py to install the local comparison model.")
            options = ort.SessionOptions()
            options.log_severity_level = 3
            options.intra_op_num_threads = 1
            self._model = ort.InferenceSession(str(model_path), sess_options=options, providers=["CPUExecutionProvider"])
        # SFace takes RGB pixels in [0,255], NCHW; normalization is in the model.
        tensor = np.asarray(aligned, dtype=np.float32).transpose(2, 0, 1)[None]
        feature = self._model.run(None, {self._model.get_inputs()[0].name: tensor})[0].reshape(-1)
        norm = np.linalg.norm(feature)
        if not np.isfinite(norm) or norm <= 0:
            raise RuntimeError("Invalid face descriptor")
        return feature / norm


def face_points(face, width: int, height: int) -> np.ndarray | None:
    bounds = face.boundingBox()
    landmarks = face.landmarks()
    if not landmarks or min(bounds.size.width * width, bounds.size.height * height) < 40:
        return None
    # Frontal views give steadier comparisons than profiles and tiny faces.
    if face.yaw() is not None and abs(float(face.yaw())) > 0.6:
        return None

    def points(region):
        if region is None or not region.pointCount():
            return None
        return np.array([(region.normalizedPoints()[i].x, region.normalizedPoints()[i].y)
                         for i in range(region.pointCount())])

    left, right = points(landmarks.leftEye()), points(landmarks.rightEye())
    nose, lips = points(landmarks.noseCrest()), points(landmarks.outerLips())
    if any(part is None for part in [left, right, nose, lips]) or len(nose) < 4:
        return None
    eyes = sorted([left.mean(axis=0), right.mean(axis=0)], key=lambda p: p[0])
    normalized = np.array([*eyes, nose[3], lips[np.argmin(lips[:, 0])], lips[np.argmax(lips[:, 0])]])
    return np.column_stack(((bounds.origin.x + normalized[:, 0] * bounds.size.width) * width,
                            (1 - bounds.origin.y - normalized[:, 1] * bounds.size.height) * height))


def align_face(image: Image.Image, points: np.ndarray) -> Image.Image:
    # SFace's canonical five-landmark alignment (OpenCV FaceRecognizerSF).
    target = np.array([[38.2946,51.6963],[73.5318,51.5014],[56.0252,71.7366],
                       [41.5493,92.3655],[70.7299,92.2041]])
    # Solve an inverse similarity transform for Pillow's output-to-input mapping.
    design = []
    for x, y in target:
        design.extend([[x, -y, 1, 0], [y, x, 0, 1]])
    a, b, tx, ty = np.linalg.lstsq(np.asarray(design), points.reshape(-1), rcond=None)[0]
    return image.transform((112,112), Image.Transform.AFFINE, (a,-b,tx,b,a,ty), Image.Resampling.BILINEAR)
