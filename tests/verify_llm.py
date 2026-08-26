"""验证 LLM 配置（DeepSeek）：真实调用一次，确认模型名/Key 可用"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langchain_openai import ChatOpenAI

from app.core.config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL


def main() -> None:
    print(f"model={LLM_MODEL} base_url={LLM_BASE_URL} key=***{LLM_API_KEY[-4:]}")
    llm = ChatOpenAI(model=LLM_MODEL, api_key=LLM_API_KEY,
                     base_url=LLM_BASE_URL or None, temperature=0)
    reply = llm.invoke("用一句话回答：1+1等于几？")
    print("LLM 响应:", reply.content.strip()[:80])


if __name__ == "__main__":
    main()
