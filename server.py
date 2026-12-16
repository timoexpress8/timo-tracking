#!/usr/bin/env python3
"""Timo Express tracking server.

Locally (inside Muse) the Bosta key comes from the registered custom.bosta
connection through the surrogate exchange, so no key is stored anywhere.
When deployed on real hosting, set the BOSTA_API_KEY environment variable on
the server (never in the page or in git) and the same code uses it directly.
"""
import json, os, re, sys, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
BOSTA = "https://app.bosta.co/api/v2/deliveries/search"
_hits = {}

STATE_AR = {
    10: "تم إنشاء الشحنة", 11: "بانتظار الاستلام", 20: "تم الاستلام من المرسل",
    21: "في الطريق إلى مركز الفرز", 22: "وصلت مركز الفرز", 23: "في الطريق إليك",
    24: "خرجت للتوصيل", 25: "تم التسليم", 30: "تم التسليم", 31: "تم التسليم جزئيًا",
    40: "جارٍ الإرجاع", 41: "في طريق العودة للمرسل", 45: "تم الإرجاع",
    46: "تم إرجاعها إلى المرسل", 47: "استثناء - تواصل معنا", 48: "ملغاة",
    49: "مرفوضة", 50: "مفقودة", 60: "تم الإلغاء", 100: "استثناء - تواصل معنا",
}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused")

def bosta_search(phone):
    body = json.dumps({"mobilePhones": [phone]}).encode()
    req = urllib.request.Request(BOSTA, data=body, method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    key = os.environ.get("BOSTA_API_KEY")
    if key:
        req.add_header("Authorization", key)
    else:
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        from dynamic_credentials import add_surrogate_to_request
        add_surrogate_to_request(req, "custom.bosta", allowed_hosts=["app.bosta.co"])
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as r:
        return json.loads(r.read().decode())

def clean(d):
    state = d.get("state") or {}
    city = ((d.get("dropOffAddress") or {}).get("city") or {})
    return {
        "trackingNumber": d.get("trackingNumber"),
        "state": STATE_AR.get(state.get("code"), state.get("value") or "غير معروف"),
        "city": city.get("nameAr") or city.get("name"),
        "cod": d.get("cod"),
        "attempts": d.get("numberOfAttempts"),
        "createdAt": d.get("createdAt"),
        "updatedAt": d.get("updatedAt"),
        "type": (d.get("type") or {}).get("value"),
    }

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            data = (ROOT / "static" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/track":
            return self.send_json(404, {"error": "not found"})
        ip = self.client_address[0]
        now = time.time()
        _hits[ip] = [t for t in _hits.get(ip, []) if now - t < 60]
        if len(_hits[ip]) >= 10:
            return self.send_json(429, {"error": "محاولات كثيرة، انتظر دقيقة وحاول تاني"})
        _hits[ip].append(now)
        try:
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except Exception:
            return self.send_json(400, {"error": "طلب غير صالح"})
        phone = re.sub(r"[\s\-()]", "", str(payload.get("phone", "")))
        phone = re.sub(r"^\+?2(?=01[0125]\d{8}$)", "", phone)
        if not re.fullmatch(r"01[0125]\d{8}", phone):
            return self.send_json(400, {"error": "ادخل رقم موبايل مصري صحيح من 11 رقم يبدأ بـ 01"})
        try:
            result = bosta_search(phone)
        except urllib.error.HTTPError:
            return self.send_json(502, {"error": "خدمة التتبع غير متاحة حاليًا، حاول بعد قليل"})
        except Exception:
            return self.send_json(502, {"error": "خدمة التتبع غير متاحة حاليًا، حاول بعد قليل"})
        deliveries = ((result.get("data") or {}).get("deliveries") or [])
        deliveries = sorted(deliveries, key=lambda d: d.get("updatedAt") or "", reverse=True)[:10]
        self.send_json(200, {"shipments": [clean(d) for d in deliveries]})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    print(f"Timo tracking on http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
