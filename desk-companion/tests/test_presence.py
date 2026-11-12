import io
import sys
import unittest
from unittest.mock import Mock
from PIL import Image

import av
import numpy as np
from fastapi.testclient import TestClient

from companion.config import load_settings
from companion.presence import FacePresence, MAX_FRAME_BYTES, align_face
from companion.web import create_app


def jpeg(width=320, height=240):
    output = io.BytesIO()
    with av.open(output, 'w', format='mjpeg') as container:
        stream = container.add_stream('mjpeg', rate=1)
        stream.width, stream.height, stream.pix_fmt = width, height, 'yuvj420p'
        frame = av.VideoFrame.from_ndarray(np.zeros((height, width, 3), dtype=np.uint8), format='rgb24')
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return output.getvalue()


class PresenceTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(load_settings())
        self.app.state.brain = Mock()
        self.app.state.tts = Mock()
        self.client = TestClient(self.app)

    @unittest.skipUnless(sys.platform == "darwin", "Face detection uses Apple Vision")
    def test_blank_frame_is_not_a_face(self):
        self.assertFalse(FacePresence().detect(jpeg()))

    def test_rejects_invalid_oversized_and_large_dimensions(self):
        detector = FacePresence()
        for image in [b'', b'bad image', b'x'*(MAX_FRAME_BYTES+1), jpeg(800, 800)]:
            with self.assertRaises(ValueError):
                detector.detect(image)

    @unittest.skipUnless(sys.platform == "darwin", "Face detection uses Apple Vision")
    def test_api_presence_without_ai_or_saved_audio(self):
        response = self.client.post('/api/presence', content=jpeg(), headers={'Content-Type':'image/jpeg'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'present':False, 'faces':[]})
        self.app.state.brain.reply.assert_not_called()
        self.app.state.tts.synthesize_for_browser.assert_not_called()
        self.assertEqual(self.app.state.reply_audio, b'')

    def test_face_alignment_maps_landmarks_without_shear(self):
        coordinates = np.array([[38.2946,51.6963],[73.5318,51.5014],[56.0252,71.7366],
                                [41.5493,92.3655],[70.7299,92.2041]])
        array = np.zeros((150,150,3),dtype=np.uint8)
        array[:,:,0] = np.arange(150)[None,:]
        array[:,:,1] = np.arange(150)[:,None]
        aligned = align_face(Image.fromarray(array),coordinates + [10,20])
        self.assertEqual(aligned.size,(112,112))
        np.testing.assert_allclose(aligned.getpixel((50,50)),[60,70,0],atol=1)

    def test_descriptor_rgb_input_and_normalization(self):
        detector = FacePresence()
        detector._model = Mock()
        detector._model.get_inputs.return_value = [Mock()]
        detector._model.get_inputs.return_value[0].name = "data"
        detector._model.run.return_value = [np.ones((1,128),dtype=np.float32)]
        feature = detector._embedding(Image.new('RGB',(112,112),(20,40,60)))
        self.assertAlmostEqual(float(np.linalg.norm(feature)),1,places=6)
        tensor = detector._model.run.call_args.args[1]['data']
        self.assertEqual(tensor.shape,(1,3,112,112))
        np.testing.assert_array_equal(tensor[0,:,0,0],[20,40,60])
        detector._model.run.return_value = [np.full((1,128),np.nan)]
        with self.assertRaises(RuntimeError):
            detector._embedding(Image.new('RGB',(112,112)))

    def test_detected_face_response(self):
        self.app.state.presence = Mock()
        self.app.state.presence.analyze.return_value = {"present":True,"faces":[[0.1]*128]}
        response = self.client.post('/api/presence', content=b'jpeg', headers={'Content-Type':'image/jpeg'})
        self.assertTrue(response.json()['present'])
        self.assertEqual(len(response.json()['faces'][0]),128)

    def test_upload_limit_and_invalid_frame_errors(self):
        for payload, status in [(b'x'*(MAX_FRAME_BYTES+1),413),(b'invalid',422)]:
            response = self.client.post('/api/presence', content=payload, headers={'Content-Type':'image/jpeg'})
            self.assertEqual(response.status_code,status)

    def test_rejects_non_jpeg_upload_type(self):
        self.assertEqual(self.client.post("/api/presence",content=b"invalid").status_code,415)

    def test_detector_failure_is_not_reported_as_absence(self):
        self.app.state.presence = Mock()
        self.app.state.presence.analyze.side_effect = RuntimeError('Unavailable')
        response = self.client.post('/api/presence',content=b'jpeg',headers={'Content-Type':'image/jpeg'})
        self.assertEqual(response.status_code,503)

    def test_greeting_is_cached_and_separate_from_conversation(self):
        self.app.state.reply_audio = b'conversation audio'
        self.app.state.tts.synthesize_for_browser.return_value = b'greeting audio'
        for _ in range(2):
            response = self.client.get('/api/presence/greeting')
            self.assertEqual(response.content,b'greeting audio')
            self.assertEqual(response.headers['content-type'],'audio/mpeg')
        self.app.state.tts.synthesize_for_browser.assert_called_once_with('Hi there! Good to see you.')
        self.app.state.brain.reply.assert_not_called()
        self.assertEqual(self.app.state.reply_audio,b'conversation audio')

    def test_failed_greeting_can_retry(self):
        self.app.state.tts.synthesize_for_browser.side_effect = [RuntimeError(),b'retry audio']
        self.assertEqual(self.client.get('/api/presence/greeting').status_code,502)
        self.assertEqual(self.client.get('/api/presence/greeting').content,b'retry audio')


if __name__ == '__main__':
    unittest.main()
