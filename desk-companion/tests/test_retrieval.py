from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as Block
from unittest.mock import Mock

from companion.config import load_settings
from companion.llm import Brain
from companion.memory import Memory
from companion.profile import ProfileStore
from companion.providers import ClaudeProvider, ProviderReply, ProviderRouter, Source
from companion.retrieval import date_context, lookup_question, needs_retrieval, safe_source_url


def response(*blocks, reason="end_turn"):
    return Block(content=list(blocks), stop_reason=reason)


class RetrievalTests(unittest.TestCase):
    def settings(self, **kwargs):
        values = dict(vidur_env="prod", anthropic_api_key="test-key", llm_provider="hybrid")
        return replace(load_settings(), **(values | kwargs))

    def provider(self):
        provider = ClaudeProvider(self.settings())
        provider.client = Mock()
        provider.client.with_options.return_value = provider.client
        return provider

    def call(self, provider, lookup=True):
        return provider.reply(system_prompt="Test", messages=[{"role":"user","content":"Google stock yesterday"}], llm_settings={"requires_retrieval":lookup,"max_tokens":200})

    def test_fresh_questions_and_personal_conversation(self):
        for query in ["Google stock yesterday", "What's the weather tomorrow?", "Look up the latest news", "Who is the CEO of Google?"]:
            self.assertTrue(needs_retrieval(query), query)
        for text in ["I feel sad today", "I got great news!", "Remember my name is Mira", "Hello", "Explain gravity", "How are you today?"]:
            self.assertFalse(needs_retrieval(text), text)
        self.assertTrue(needs_retrieval("What about Microsoft?", True))
        self.assertFalse(needs_retrieval("What is my name?", True))

    def test_dates_use_local_calendar_and_explain_closed_market(self):
        context = date_context("America/Los_Angeles", datetime(2026,11,12,1,tzinfo=timezone.utc))
        self.assertIn("2026-11-11", context)
        self.assertIn("Yesterday means 2026-11-10", context)
        self.assertIn("on or before", context)
        self.assertIn("GOOGL", context)

    def test_google_share_class_is_explicit_and_not_substituted(self):
        self.assertIn("only GOOGL", lookup_question("Google stock yesterday"))
        self.assertIn("only GOOG ", lookup_question("Google Class C stock yesterday"))

    def test_citations_are_attached_not_spoken_and_preamble_is_discarded(self):
        provider = self.provider()
        citation = Block(url="https://example.com/history",title="Price history")
        provider.client.messages.create.return_value = response(
            Block(type="text",text="I'll look that up.",citations=[]),
            Block(type="web_search_tool_result"),
            Block(type="text",text="[curious] The verified close was 123 dollars.",citations=[citation,citation]),
        )
        result = self.call(provider)
        self.assertNotIn("look that up",result.text)
        self.assertEqual(result.sources,(Source("Price history","https://example.com/history"),))
        request=provider.client.messages.create.call_args.kwargs
        self.assertEqual(request["tools"][0]["max_uses"],2)
        self.assertEqual(request["tool_choice"]["name"],"web_search")
        self.assertIn("finance.yahoo.com", request["tools"][0]["allowed_domains"])
        self.assertTrue(result.searched)

    def test_search_without_cited_evidence_never_returns_a_price(self):
        provider=self.provider()
        provider.client.messages.create.return_value=response(Block(type="text",text="The price is 123 dollars",citations=[]))
        result=self.call(provider)
        self.assertEqual(result.provider,"Offline")
        self.assertNotIn("123",result.text)

    def test_normal_chat_does_not_use_paid_search_tools(self):
        provider=self.provider()
        provider.client.messages.create.return_value=response(Block(type="text",text="[happy] Hello!",citations=[]))
        self.assertEqual(self.call(provider,False).provider,"Claude")
        self.assertNotIn("tools",provider.client.messages.create.call_args.kwargs)

    def test_disabled_search_makes_no_request(self):
        provider=self.provider()
        provider.settings=replace(provider.settings,web_search_enabled=False)
        self.assertEqual(self.call(provider).provider,"Offline")
        provider.client.messages.create.assert_not_called()

    def test_paused_search_continues_once_with_tool_content(self):
        provider=self.provider()
        paused=Mock(type="server_tool_use")
        paused.model_dump.return_value={"type":"server_tool_use","name":"web_search","id":"search1","input":{"query":"test"}}
        provider.client.messages.create.side_effect=[
            response(paused,reason="pause_turn"),
            response(Block(type="text",text="[curious] Verified reply.",citations=[Block(url="https://example.com",title="Source")])),
        ]
        self.assertTrue(self.call(provider).searched)
        self.assertEqual(provider.client.messages.create.call_count,2)
        self.assertEqual(provider.client.messages.create.call_args.kwargs["messages"][-1]["role"],"assistant")

    def test_lookup_failure_never_asks_ollama_to_guess(self):
        router=ProviderRouter(self.settings())
        router.claude=Mock();router.claude.reply.side_effect=TimeoutError()
        router.ollama=Mock()
        result=router.reply(system_prompt="Test",messages=[],llm_settings={"requires_retrieval":True})
        self.assertEqual(result.provider,"Offline")
        router.ollama.reply.assert_not_called()

    def test_local_only_mode_declines_live_facts(self):
        router=ProviderRouter(self.settings(llm_provider="ollama"))
        router.ollama=Mock()
        result=router.reply(system_prompt="Test",messages=[],llm_settings={"requires_retrieval":True})
        self.assertEqual(result.provider,"Offline")
        router.ollama.reply.assert_not_called()

    def test_sources_survive_brain_and_retrieved_facts_are_not_remembered(self):
        with tempfile.TemporaryDirectory() as directory:
            profile=ProfileStore(Path(directory)/"profile.json")
            brain=Brain(self.settings(vidur_env="dev"),Memory(),profile)
            brain.router=Mock()
            source=Source("History","https://example.com/history")
            brain.router.reply.return_value=ProviderReply("[curious] Verified close. [remember: stock is 123 dollars]","Claude",sources=(source,),searched=True)
            result=brain.reply("Google stock yesterday")
            self.assertEqual(result.sources,(source,))
            self.assertEqual(result.text,"Verified close.")
            self.assertFalse(profile.path.exists())

    def test_phone_api_delivers_sources_separately_from_speech(self):
        from fastapi.testclient import TestClient
        from companion.web import create_app
        app=create_app(self.settings(vidur_env="dev"))
        app.state.stt=Mock()
        app.state.stt.transcribe.return_value="Google stock yesterday"
        app.state.brain=Mock()
        app.state.brain.reply.return_value=ProviderReply("Verified close.","Claude",mood="curious",sources=(Source("History","https://example.com/history"),),searched=True)
        app.state.tts=Mock()
        app.state.tts.synthesize_for_browser.return_value=b"audio"
        with TestClient(app) as client:
            response=client.post("/api/talk",files={"audio":("speech.wav",b"test","audio/wav")})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["sources"],[{"title":"History","url":"https://example.com/history"}])
        self.assertTrue(response.json()["searched"])
        app.state.tts.synthesize_for_browser.assert_called_once_with("Verified close.")

    def test_only_safe_source_links_are_allowed(self):
        self.assertTrue(safe_source_url("https://example.com/history"))
        for url in ["javascript:alert(1)","file:///etc/passwd","https://user:password@example.com","https://[broken"]:
            self.assertFalse(safe_source_url(url))


if __name__ == "__main__":
    unittest.main()
