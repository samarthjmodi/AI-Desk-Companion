"""Face presence only: process bounded frames in memory, without identification."""
from __future__ import annotations

import io
import threading

import av
import sys

MAX_FRAME_BYTES = 128 * 1024
MAX_FRAME_SIDE = 640


class FacePresence:
    def __init__(self) -> None:
        self._lock = threading.Lock()

    def detect(self, image: bytes) -> bool:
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
            request = Vision.VNDetectFaceRectanglesRequest.alloc().init()
            handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, {})
            success, error = handler.performRequests_error_([request], None)
            if not success:
                raise ValueError("The camera image could not be analyzed.")
            return any(face.confidence() >= 0.7 for face in request.results() or [])
