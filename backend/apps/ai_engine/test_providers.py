from unittest.mock import MagicMock, patch
import pytest
from django.test import SimpleTestCase

from apps.ai_engine.providers.exceptions import (
    ModelNotFoundError,
    PolicyViolationError,
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from apps.ai_engine.providers.registry import ProviderRegistry
from apps.ai_engine.providers.router import LLMRouter, ProviderRouteConfig
from apps.ai_engine.providers.schemas import LLMRequest


class ProviderAdapterTests(SimpleTestCase):
    def test_registry_supports_all_six_providers(self):
        self.assertEqual(
            set(ProviderRegistry.supported_types()),
            {'openai', 'azure_openai', 'gemini', 'claude', 'ollama', 'custom'},
        )

    @patch('apps.ai_engine.providers.azure_openai_provider.requests.Session')
    def test_azure_openai_generate_and_auth_header(self, mock_session_cls):
        resp = MagicMock(status_code=200)
        resp.json.return_value = {
            'model': 'gpt-4o',
            'choices': [{'message': {'content': 'Azure summary'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 12, 'completion_tokens': 6, 'total_tokens': 18},
        }
        mock_session = mock_session_cls.return_value.__enter__.return_value
        mock_session.post.return_value = resp
        adapter = ProviderRegistry.create(
            'azure_openai',
            base_url='https://example.openai.azure.com',
            model='pt-6-luna',
            api_key='az-test-key',
        )
        out = adapter.generate(LLMRequest(prompt='Hello'))
        self.assertEqual(out.text, 'Azure summary')
        self.assertEqual(out.usage.total_tokens, 18)
        call_kwargs = mock_session.post.call_args.kwargs
        self.assertEqual(call_kwargs['headers']['api-key'], 'az-test-key')
        self.assertIn('/openai/deployments/pt-6-luna/chat/completions', mock_session.post.call_args.args[0])

    @patch('apps.ai_engine.providers.openai_provider.requests.Session')
    def test_openai_generate_and_usage(self, mock_session_cls):
        resp = MagicMock(status_code=200)
        resp.json.return_value = {
            'model': 'gpt-4o-mini',
            'choices': [{'message': {'content': 'Safe summary'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15},
        }
        mock_session_cls.return_value.__enter__.return_value.post.return_value = resp
        adapter = ProviderRegistry.create('openai', api_key='sk-test', model='gpt-4o-mini')
        out = adapter.generate(LLMRequest(prompt='Hello'))
        self.assertEqual(out.text, 'Safe summary')
        self.assertEqual(out.usage.total_tokens, 15)

    @patch('apps.ai_engine.providers.openai_provider.requests.Session')
    def test_openai_auth_error(self, mock_session_cls):
        resp = MagicMock(status_code=401)
        mock_session_cls.return_value.__enter__.return_value.post.return_value = resp
        adapter = ProviderRegistry.create('openai', api_key='bad-key', model='gpt-4o-mini')
        with self.assertRaises(ProviderAuthError):
            adapter.generate(LLMRequest(prompt='Hello'))

    @patch('apps.ai_engine.providers.gemini_provider.requests.Session')
    def test_gemini_generate(self, mock_session_cls):
        resp = MagicMock(status_code=200)
        resp.json.return_value = {
            'candidates': [{'content': {'parts': [{'text': 'Gemini output'}]}, 'finishReason': 'STOP'}],
            'usageMetadata': {'promptTokenCount': 8, 'candidatesTokenCount': 4, 'totalTokenCount': 12},
        }
        mock_session_cls.return_value.__enter__.return_value.post.return_value = resp
        adapter = ProviderRegistry.create('gemini', api_key='gem-key', model='gemini-2.5-flash')
        out = adapter.generate(LLMRequest(prompt='Hello'))
        self.assertEqual(out.text, 'Gemini output')
        self.assertEqual(out.usage.total_tokens, 12)

    @patch('apps.ai_engine.providers.claude_provider.requests.Session')
    def test_claude_rate_limit(self, mock_session_cls):
        resp = MagicMock(status_code=429)
        mock_session_cls.return_value.__enter__.return_value.post.return_value = resp
        adapter = ProviderRegistry.create('claude', api_key='ant-key', model='claude-3-5-sonnet-latest')
        with self.assertRaises(ProviderRateLimitError):
            adapter.generate(LLMRequest(prompt='Hello'))

    @patch('apps.ai_engine.providers.ollama_provider.requests.Session')
    def test_ollama_model_not_found(self, mock_session_cls):
        resp = MagicMock(status_code=404)
        mock_session_cls.return_value.__enter__.return_value.post.return_value = resp
        adapter = ProviderRegistry.create('ollama', model='missing:latest')
        with self.assertRaises(ModelNotFoundError):
            adapter.generate(LLMRequest(prompt='Hello'))

    def test_router_blocks_external_without_privacy_gateway(self):
        cfg = ProviderRouteConfig(
            id='p1', name='OpenAI', provider_type='openai', base_url='', model='gpt-4o-mini',
            api_key='sk-test', is_default=True, is_local=False,
        )
        router = LLMRouter([cfg])
        with self.assertRaises(PolicyViolationError):
            router.invoke(LLMRequest(prompt='Sensitive'), privacy_verified=False)

    @patch('apps.ai_engine.providers.ollama_provider.requests.Session')
    def test_router_controlled_fallback(self, mock_session_cls):
        import requests as req
        mock_session = mock_session_cls.return_value.__enter__.return_value
        ok_resp = MagicMock(status_code=200)
        ok_resp.json.return_value = {'response': 'Fallback ok', 'model': 'llama3.2:3b', 'done': True}
        mock_session.post.side_effect = [req.Timeout('timeout'), req.Timeout('timeout'), ok_resp]
        primary = ProviderRouteConfig(
            id='p1', name='Primary', provider_type='ollama', base_url='http://127.0.0.1:11434',
            model='llama3.2:3b', api_key='', is_default=True, is_local=True, fallback_provider_id='p2',
        )
        fallback = ProviderRouteConfig(
            id='p2', name='Fallback', provider_type='ollama', base_url='http://127.0.0.1:11434',
            model='llama3.2:3b', api_key='', is_local=True,
        )
        router = LLMRouter([primary, fallback])
        out = router.invoke(LLMRequest(prompt='Hello'), privacy_verified=True)
        self.assertEqual(out.text, 'Fallback ok')
