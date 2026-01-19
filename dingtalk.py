import os
import datetime
import requests

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_FILE = os.path.join(_BASE_DIR, ".env")
if os.path.exists(_ENV_FILE):
    with open(_ENV_FILE, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if not _line or _line.startswith("#") or "=" not in _line:
                continue
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())


def send_text(content: str) -> bool:
    url = os.getenv("DINGTALK_WEBHOOK")
    if not url:
        print("Dingtalk webhook not configured")
        return False
    project = os.getenv("DINGTALK_PROJECT", "extra-link")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    keyword = os.getenv("DINGTALK_KEYWORD")
    text = f"[{project}] {now}\n{content}"
    if keyword and keyword not in text:
        text = f"{keyword} {text}"
    payload = {
        "msgtype": "text",
        "text": {
            "content": text,
        },
    }
    print("Dingtalk payload:", payload)
    try:
        resp = requests.post(url, json=payload, timeout=5)
        print("Dingtalk response:", resp.status_code, resp.text)
        data = {}
        try:
            data = resp.json()
        except Exception:
            pass
        if resp.status_code == 200 and data.get("errcode") == 0:
            print("Dingtalk send success")
            return True
        print("Dingtalk send failed, errcode:", data.get("errcode"), "errmsg:", data.get("errmsg"))
        return False
    except Exception as e:
        print("Dingtalk send failed:", e)
        return False

if __name__ == "__main__":
    send_text("test")
