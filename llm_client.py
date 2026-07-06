from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import requests
from dotenv import load_dotenv


class LLMConfigError(RuntimeError):
    pass


class LLMResponseError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str
    model: str
    timeout_seconds: int = 180
    quick_timeout_seconds: int = 60

    @classmethod
    def from_env(cls) -> "LLMConfig":
        load_dotenv()
        api_key = os.getenv("MIMO_API_KEY", "").strip()
        base_url = os.getenv("MIMO_BASE_URL", "").strip().rstrip("/")
        model = os.getenv("MIMO_MODEL", "").strip()
        timeout_seconds = _parse_timeout(os.getenv("MIMO_TIMEOUT_SECONDS", "180"))
        quick_timeout_seconds = _parse_timeout(os.getenv("MIMO_QUICK_TIMEOUT_SECONDS", "60"))
        missing = [
            name
            for name, value in {
                "MIMO_API_KEY": api_key,
                "MIMO_BASE_URL": base_url,
                "MIMO_MODEL": model,
            }.items()
            if not value
        ]
        if missing:
            raise LLMConfigError(f"缺少 API 配置：{', '.join(missing)}")
        return cls(
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            quick_timeout_seconds=quick_timeout_seconds,
        )


class OpenAICompatibleClient:
    def __init__(self, config: LLMConfig | None = None, timeout: int | None = None) -> None:
        self.config = config or LLMConfig.from_env()
        self.timeout = timeout or self.config.timeout_seconds

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> str:
        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        except requests.Timeout as exc:
            raise LLMResponseError(
                f"API 响应超时：{self.timeout} 秒内没有返回结果。"
                "建议先点击“快速匹配”，确认报告后再单独生成简历草稿；"
                "也可以在 .env 中调大 MIMO_TIMEOUT_SECONDS。"
            ) from exc
        except requests.RequestException as exc:
            raise LLMResponseError(f"API 连接失败：{exc}") from exc
        if response.status_code >= 400:
            raise LLMResponseError(f"API 请求失败：{response.status_code} {response.text[:500]}")
        data = response.json()
        try:
            content = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseError(f"API 返回格式异常：{data}") from exc
        if not content:
            raise LLMResponseError("API 返回了空内容，请稍后重试，或检查当前模型是否支持 chat/completions。")
        return content

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        retries: int = 1,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        prompt = user_prompt
        for _ in range(retries + 1):
            content = self.chat(
                system_prompt,
                prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            try:
                parsed = _parse_json_object(content)
                if isinstance(parsed, dict):
                    return parsed
                raise ValueError("返回内容不是 JSON object")
            except ValueError as exc:
                last_error = exc
                prompt = (
                    f"{user_prompt}\n\n上一次返回不是严格 JSON。请只返回一个 JSON object，"
                    "不要输出解释、Markdown 或代码块。"
                )
        raise LLMResponseError(f"无法解析模型返回的 JSON：{last_error}") from last_error


def _parse_timeout(value: str) -> int:
    try:
        timeout = int(value)
    except ValueError:
        return 180
    return max(30, min(timeout, 600))


def _parse_json_object(content: str) -> Any:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("未找到 JSON object")
        return json.loads(cleaned[start : end + 1])
