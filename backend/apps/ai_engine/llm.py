from abc import ABC, abstractmethod
import os
import requests


class BaseAIProvider(ABC):
    @abstractmethod
    def generate_structured(self, prompt: str, schema):
        raise NotImplementedError

    @abstractmethod
    def generate_text(self, prompt: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def health_check(self):
        raise NotImplementedError

    @abstractmethod
    def get_provider_name(self) -> str:
        raise NotImplementedError

    def is_available(self) -> bool:
        return bool(self.health_check().get('available'))


class OllamaProvider(BaseAIProvider):
    def __init__(self):
        self.base_url = os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11434').rstrip('/')
        self.model = os.getenv('OLLAMA_MODEL', 'llama3.2:3b')
        self.timeout = int(os.getenv('AI_TIMEOUT_SECONDS', '60'))

    def generate_text(self, prompt: str) -> str:
        try:
            response = requests.post(
                f'{self.base_url}/api/generate',
                json={'model': self.model, 'prompt': prompt, 'stream': False},
                timeout=self.timeout,
            )
            response.raise_for_status()
            return str(response.json().get('response', ''))
        except requests.Timeout as exc:
            raise RuntimeError('AI_PROVIDER_TIMEOUT') from exc
        except requests.RequestException as exc:
            raise RuntimeError('AI_PROVIDER_UNAVAILABLE') from exc

    def generate_structured(self, prompt: str, schema):
        text = self.generate_text(prompt)
        try:
            return schema.model_validate_json(text)
        except Exception:
            return None

    def health_check(self):
        try:
            response = requests.get(f'{self.base_url}/api/tags', timeout=min(5, self.timeout))
            response.raise_for_status()
            models = response.json().get('models', [])
            model_names = {item.get('name', '').split(':')[0] for item in models}
            configured = self.model.split(':')[0]
            return {
                'available': configured in model_names,
                'error': None if configured in model_names else 'MODEL_NOT_FOUND',
            }
        except requests.RequestException:
            return {'available': False, 'error': 'AI_PROVIDER_UNAVAILABLE'}

    def get_provider_name(self) -> str:
        return 'ollama'


class GeminiProvider(BaseAIProvider):
    def __init__(self):
        self.model = os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')
        self.api_key = os.getenv('GEMINI_API_KEY', '')

    def generate_text(self, prompt: str) -> str:
        if not self.api_key:
            raise RuntimeError('AI_PROVIDER_UNAVAILABLE')
        from langchain_google_genai import ChatGoogleGenerativeAI
        client = ChatGoogleGenerativeAI(model=self.model, google_api_key=self.api_key)
        return str(client.invoke(prompt).content)

    def generate_structured(self, prompt: str, schema):
        return schema.model_validate_json(self.generate_text(prompt))

    def health_check(self):
        if not self.api_key:
            return {'available': False, 'error': 'AI_PROVIDER_UNAVAILABLE'}
        return {'available': True, 'error': None}

    def get_provider_name(self) -> str:
        return 'gemini'


class ProviderFactory:
    @staticmethod
    def configured_name():
        return os.getenv('AI_PROVIDER', 'ollama').strip().lower()

    @staticmethod
    def create(explicit=None):
        name = (explicit or ProviderFactory.configured_name()).strip().lower()
        if name == 'gemini':
            return GeminiProvider()
        if name == 'ollama':
            return OllamaProvider()
        raise ValueError('Unsupported AI provider')
