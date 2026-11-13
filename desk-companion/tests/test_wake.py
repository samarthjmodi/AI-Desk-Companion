import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
from fastapi.testclient import TestClient

from companion.config import load_settings
from companion.providers import ProviderReply
from companion.stt import SpeechToText
from companion.wake import MAX_WAKE_BYTES, wake_match
from companion.web import create_app


class WakeTests(unittest.TestCase):
    def setUp(self):
        self.settings = replace(load_settings(),vidur_env='dev')
        self.app = create_app(self.settings)
        self.app.state.stt = Mock()
        self.app.state.brain = Mock()
        self.app.state.tts = Mock()
        self.client = TestClient(self.app)

    def test_explicit_wake_phrase_and_command_extraction(self):
        for phrase in ['Hey Shiro', 'HEY, SHIRO!', 'Hey Shero', 'hey she row']:
            self.assertEqual(wake_match(phrase),(True,''))
        self.assertEqual(wake_match('Hey Shiro, tell me a joke.'),(True,'tell me a joke'))
        for phrase in ['Hey Siri','Shiro','hello Shiro','the hero','hey shirograph','what time is it?']:
            self.assertFalse(wake_match(phrase)[0])

    def test_passive_audio_never_reaches_brain_or_voice(self):
        self.app.state.stt.transcribe_wake.return_value = 'Hey Shiro, tell me a joke.'
        response = self.client.post('/api/wake',content=b'\x00\x10'*16000,headers={'Content-Type':'application/octet-stream'})
        self.assertEqual(response.json(),{'detected':True,'has_command':True})
        self.app.state.brain.reply.assert_not_called()
        self.app.state.tts.synthesize_for_browser.assert_not_called()
        self.assertEqual(self.app.state.reply_audio,b'')

    def test_normal_conversation_does_not_activate(self):
        self.app.state.stt.transcribe_wake.return_value = 'How are you today?'
        response = self.client.post('/api/wake',content=b'\x00\x10'*16000,headers={'Content-Type':'application/octet-stream'})
        self.assertEqual(response.json(),{'detected':False,'has_command':False})

    def test_wake_payload_is_bounded_and_validated(self):
        for content,status in [(b'',422),(b'123',422),(b'x'*(MAX_WAKE_BYTES+2),413)]:
            response = self.client.post('/api/wake',content=content,headers={'Content-Type':'application/octet-stream'})
            self.assertEqual(response.status_code,status)
        self.assertEqual(self.client.post('/api/wake',content=b'audio').status_code,415)
        self.app.state.stt.transcribe_wake.assert_not_called()

    def test_failed_detector_does_not_activate(self):
        self.app.state.stt.transcribe_wake.side_effect = RuntimeError()
        response = self.client.post('/api/wake',content=b'\x00\x10'*16000,headers={'Content-Type':'application/octet-stream'})
        self.assertEqual(response.status_code,503)
        self.app.state.brain.reply.assert_not_called()

    def test_command_reaches_brain_without_wake_prefix(self):
        self.app.state.stt.transcribe.return_value = 'Hey Shiro, tell me a joke.'
        self.app.state.brain.reply.return_value = ProviderReply('A short joke.','Mock',mood='happy')
        self.app.state.tts.synthesize_for_browser.return_value = b'mp3'
        response = self.client.post('/api/talk',data={'wake_triggered':'true'},files={'audio':('speech.wav',b'wav','audio/wav')})
        self.assertEqual(response.status_code,200)
        self.app.state.brain.reply.assert_called_once_with('tell me a joke')

    def test_wake_phrase_without_instruction_never_queries_brain(self):
        self.app.state.stt.transcribe.return_value = 'Hey Shiro!'
        response = self.client.post('/api/talk',data={'wake_triggered':'true'},files={'audio':('speech.wav',b'wav','audio/wav')})
        self.assertEqual(response.status_code,422)
        self.app.state.brain.reply.assert_not_called()

    def test_unverified_prefix_never_sends_passive_context_to_brain(self):
        self.app.state.stt.transcribe.return_value = 'Nearby conversation without a wake phrase'
        response = self.client.post('/api/talk',data={'wake_triggered':'true'},files={'audio':('speech.wav',b'wav','audio/wav')})
        self.assertEqual(response.status_code,422)
        self.app.state.brain.reply.assert_not_called()

    def test_silent_pcm_skips_the_model(self):
        stt = SpeechToText(replace(self.settings,vidur_env='prod'))
        stt._get_model = Mock()
        self.assertEqual(stt.transcribe_wake(b'\x00\x00'*16000),'')
        stt._get_model.assert_not_called()

    def test_wake_transcription_uses_memory_vad_and_confidence(self):
        stt = SpeechToText(replace(self.settings,vidur_env='prod'))
        stt._model = Mock()
        stt._model.transcribe.return_value = ([
            SimpleNamespace(text='Hey Shiro',avg_logprob=-.2,no_speech_prob=.1),
            SimpleNamespace(text='noise hallucination',avg_logprob=-2,no_speech_prob=.1),
        ],None)
        self.assertEqual(stt.transcribe_wake(b'\x00\x10'*16000),'Hey Shiro')
        args,kwargs = stt._model.transcribe.call_args
        self.assertIsInstance(args[0],np.ndarray)
        self.assertTrue(kwargs['vad_filter'])
        self.assertFalse(kwargs['condition_on_previous_text'])


if __name__ == '__main__':
    unittest.main()
