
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
    tool = _TOOLS.get(name)
    if not tool:
        return {"tool": name, "ok": False, "output": None, "error": "工具未注册", "elapsed_ms": 0}

    started = time.perf_counter()
    try:
        output = tool.func(**kwargs)
        ok, error = True, ""
    except Exception:
        output, ok, error = None, False, "工具执行失败"
    return {
        "tool": name,
        "ok": ok,
        "output": output,
        "error": error,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }
