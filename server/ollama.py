"""Minimal Ollama client (standard library only). The server only ever talks to the Ollama URL you give it."""
import json
import time
import urllib.error
import urllib.request

# Never go through an HTTP proxy: Ollama is on your own network.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _post(url, path, payload, timeout):
    req = urllib.request.Request(url.rstrip("/") + path, method="POST", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with _opener.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def chat_json(url, model, system, user, schema, timeout, retries=0, num_predict=700):
    """Ask the model for a JSON object that follows ``schema``. Raises RuntimeError if Ollama is unreachable or answers garbage."""
    payload = {"model": model, "stream": False, "think": False, "format": schema, "keep_alive": "10m",
               "options": {"temperature": 0, "num_predict": num_predict},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    last = None
    for k in range(retries + 1):
        try:
            return json.loads(_post(url, "/api/chat", payload, timeout)["message"]["content"])
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:      # JSONDecodeError is a ValueError
            last = e
            if k < retries:
                time.sleep(1 + k)
    raise RuntimeError(str(last))


def embed(url, texts, model="bge-m3", timeout=300):
    """Embeddings for a list of texts. Raises RuntimeError if Ollama is unreachable."""
    try:
        return _post(url, "/api/embed", {"model": model, "input": texts, "keep_alive": "10m"}, timeout)["embeddings"]
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
        raise RuntimeError(f"embeddings unavailable: {e}")
