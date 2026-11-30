"""大模型客户端（OpenAI 兼容协议）。

不装 openai 包，直接走 urllib，少一个依赖。
没配 key 或者请求失败都返回 None，上层一律有规则兜底，不会因为模型挂了导致接口 500。
连续失败达到阈值后暂停一段时间，避免每次问数都白等一个超时。
"""

import json
import time
import urllib.error
import urllib.request

from .. import config


class LLMClient:
    def __init__(self):
        self.calls = 0
        self.failures = 0
        self.consecutive_failures = 0
        self.last_failure_at = 0.0

    @property
    def available(self) -> bool:
        return bool(config.LLM_API_KEY)

    @property
    def cooling(self) -> bool:
        return (
            self.consecutive_failures >= config.LLM_FAIL_THRESHOLD
            and time.time() - self.last_failure_at < config.LLM_COOLDOWN_SECONDS
        )

    def chat(self, system: str, user: str, temperature: float = 0.3, max_tokens: int = 600) -> str | None:
        if not self.available or self.cooling:
            return None

        payload = {
            "model": config.LLM_MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        url = config.LLM_BASE_URL.rstrip("/") + "/chat/completions"
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {config.LLM_API_KEY}",
            },
            method="POST",
        )
        self.calls += 1
        try:
            with urllib.request.urlopen(request, timeout=config.LLM_TIMEOUT) as response:
                data = json.loads(response.read().decode("utf-8"))
            self.consecutive_failures = 0
            return data["choices"][0]["message"]["content"]
        except Exception:
            # 外部供应商的异常形状（空 choices、非 JSON、代理 HTML）也一律降级，
            # 不能把 200 但结构不对的响应变成接口 500。
            self.failures += 1
            self.consecutive_failures += 1
            self.last_failure_at = time.time()
            return None

    def status(self) -> dict:
        return {
            "configured": self.available,
            "model": config.LLM_MODEL if self.available else "",
            "base_url": config.LLM_BASE_URL if self.available else "",
            "calls": self.calls,
            "failures": self.failures,
            "cooling": self.cooling,
            "mode": "大模型增强" if self.available and not self.cooling else "规则兜底",
        }


llm = LLMClient()
