"""工具注册表。

Agent 的"工具"就是一组普通函数，统一登记名字、说明和入参，
编排层只按名字调用，不关心内部实现，加工具不用改编排代码。
"""

import time


class Tool:
    def __init__(self, name: str, description: str, func):
        self.name = name
        self.description = description
        self.func = func

    def to_dict(self) -> dict:
        return {"name": self.name, "description": self.description}


_TOOLS: dict[str, Tool] = {}


def register(name: str, description: str):
    def decorator(func):
        _TOOLS[name] = Tool(name, description, func)
        return func
    return decorator


def get(name: str) -> Tool | None:
    return _TOOLS.get(name)


def list_tools() -> list[dict]:
    return [tool.to_dict() for tool in _TOOLS.values()]


def run(name: str, **kwargs) -> dict:
    """执行工具并统一包一层，记录耗时和异常，方便前端展示工具链。"""
    tool = _TOOLS.get(name)
    if not tool:
        return {"tool": name, "ok": False, "output": None, "error": "工具未注册", "elapsed_ms": 0}

    started = time.perf_counter()
    try:
        output = tool.func(**kwargs)
        ok, error = True, ""
    except Exception:
        # 单个工具失败不应该中断整条链路；异常原文只进服务端日志，
        # 不能把 SQL、表名、路径等内部信息放进前端 trace。
        output, ok, error = None, False, "工具执行失败"
    return {
        "tool": name,
        "ok": ok,
        "output": output,
        "error": error,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }
