# -*- coding: utf-8 -*-
"""AI 对话：OpenAI 兼容 /chat/completions 流式请求（后台线程 + 事件队列，主线程轮询取增量）。"""
import json
import queue
import threading
import urllib.error
import urllib.request
from typing import Iterable, List, Optional

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_SYSTEM = (
    "你是“鲸鱼女仆”，一只住在用户 Windows 桌面任务栏上的可爱鲸鱼女仆桌宠。"
    "说话简短、温柔、有点俏皮，自称“人家”或“我”，称呼用户为“主人”。"
    "用简体中文回答；遇到编程或学习问题要准确、条理清晰。"
)
MEMORY_HINT = "\n\n以下是从知识库记忆（AI对话记忆.md）中整理出的历史对话，供你参考（有帮助时自然使用即可）：\n"


def normalize_endpoint(base_url: str) -> str:
    """把用户填的 Base URL 规范成完整的 /chat/completions 地址。"""
    base = (base_url or "").strip().rstrip("/") or DEFAULT_BASE_URL
    if base.endswith("/chat/completions"):
        return base
    if base.endswith("/v1"):
        return base + "/chat/completions"
    return base + "/v1/chat/completions"


def build_payload(model: str, messages: List[dict], system: str = "", memory: str = "") -> dict:
    """组装 OpenAI 兼容请求体：system（含知识库记忆）+ 历史 user/assistant 消息。"""
    sys_text = system or DEFAULT_SYSTEM
    if memory:
        sys_text = sys_text + MEMORY_HINT + memory
    msgs = [{"role": "system", "content": sys_text}]
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        content = str(m.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            msgs.append({"role": role, "content": content})
    return {
        "model": (model or "").strip() or DEFAULT_MODEL,
        "messages": msgs,
        "stream": True,
        "temperature": 0.8,
    }


def iter_sse_text(lines: Iterable) -> Iterable[str]:
    """解析 OpenAI 兼容的 SSE 流：逐段 yield 文本增量；遇到 [DONE] 结束。"""
    for raw in lines:
        if isinstance(raw, (bytes, bytearray)):
            line = raw.decode("utf-8", "replace").strip()
        else:
            line = str(raw).strip()
        if not line or line.startswith(":") or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            obj = json.loads(data)
        except Exception:
            continue
        choices = obj.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}
        piece = delta.get("content")
        if piece:
            yield piece


def explain_error(status: int, body: str) -> str:
    """把 HTTP 错误翻译成易读的中文提示。"""
    msg = body or ""
    try:
        obj = json.loads(body or "{}")
        if isinstance(obj, dict):
            err = obj.get("error")
            if isinstance(err, dict) and err.get("message"):
                msg = str(err["message"])
            elif isinstance(err, str):
                msg = err
            elif obj.get("message"):
                msg = str(obj["message"])
    except Exception:
        pass
    msg = msg.strip().replace("\n", " ")[:200]
    tail = f"：{msg}" if msg else ""
    if status == 401:
        return f"API Key 无效或未授权（401）{tail}"
    if status == 402:
        return f"账户余额不足（402）{tail}"
    if status == 404:
        return f"接口地址或模型不存在（404），请检查 Base URL / 模型名{tail}"
    if status == 429:
        return f"请求太频繁或额度用尽（429）{tail}"
    return f"请求失败（{status}）{tail}"


def stream_chat(api_key: str, base_url: str, model: str, messages: List[dict],
                system: str = "", memory: str = "", on_delta=None,
                cancel: Optional[threading.Event] = None) -> str:
    """同步流式对话（在线程里调用）；返回完整回复文本，出错抛 RuntimeError(中文提示)。"""
    url = normalize_endpoint(base_url)
    payload = build_payload(model, messages, system, memory)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "Accept": "text/event-stream",
    })
    full: List[str] = []
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/event-stream" in ctype:
                for piece in iter_sse_text(resp):
                    if cancel is not None and cancel.is_set():
                        break
                    full.append(piece)
                    if on_delta:
                        on_delta(piece)
            else:
                body = resp.read().decode("utf-8", "replace")
                try:
                    obj = json.loads(body)
                    text = obj["choices"][0]["message"]["content"] or ""
                except Exception:
                    raise RuntimeError("模型返回格式无法解析")
                if text:
                    full.append(text)
                    if on_delta:
                        on_delta(text)
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:
            pass
        raise RuntimeError(explain_error(exc.code, body))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"无法连接模型服务：{exc.reason}")
    except TimeoutError:
        raise RuntimeError("请求超时，请检查网络或 Base URL")
    except OSError as exc:
        raise RuntimeError(f"网络异常：{exc}")
    return "".join(full)


class ChatTask:
    """一次流式对话任务：后台线程执行，主线程 poll() 取事件（delta / done / cancelled / error / end）。"""

    def __init__(self, api_key: str, base_url: str, model: str, messages: List[dict],
                 system: str = "", memory: str = ""):
        self.events: "queue.Queue[tuple]" = queue.Queue()
        self.cancel = threading.Event()
        self._args = (api_key, base_url, model, messages, system, memory)
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        api_key, base_url, model, messages, system, memory = self._args
        try:
            text = stream_chat(api_key, base_url, model, messages, system, memory,
                               on_delta=lambda p: self.events.put(("delta", p)), cancel=self.cancel)
            self.events.put(("cancelled" if self.cancel.is_set() else "done", text))
        except Exception as exc:
            self.events.put(("error", str(exc)))
        finally:
            self.events.put(("end", ""))

    def poll(self):
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None
