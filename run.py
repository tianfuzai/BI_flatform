"""本地启动入口。

在项目根目录执行：
    python run.py
等价于：
    uvicorn backend.app.main:app --reload
"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("backend.app.main:app", host="127.0.0.1", port=8000, reload=False)
