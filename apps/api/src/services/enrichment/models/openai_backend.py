import json
from typing import Any

from openai import OpenAI
from src.config import get_settings

class OpenAIStructuredBackend:
    def __init__(self, system_prompt: str, json_schema: dict):
        settings = get_settings()
        api_key = settings.nlp.openai_api_key
        self.client = OpenAI(api_key=api_key)
        self.system_prompt = system_prompt
        self.json_schema = json_schema

    def __call__(self, text: str) -> dict[str, Any]:
        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": text}
            ],
            response_format={"type": "json_schema", "json_schema": {"name": "extraction", "schema": self.json_schema, "strict": True}},
        )
        return json.loads(response.choices[0].message.content)

class OpenAIEmbeddingBackend:
    def __init__(self, model_name: str):
        settings = get_settings()
        api_key = settings.nlp.openai_api_key
        self.client = OpenAI(api_key=api_key)
        self.model_name = model_name

    def __call__(self, text: str) -> dict[str, Any]:
        response = self.client.embeddings.create(
            input=text,
            model=self.model_name
        )
        return {"embedding": response.data[0].embedding}
