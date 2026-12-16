import json, os, re, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler
BOSTA = "https://app.bosta.co/api/v2/deliveries/search"
STATE_AR = {10:"تم إنشاء الشحنة",11:"بانتظار الاستلام",20:"تم الاستلام من المرسل",21:"في الطريق إلى مركز الفرز",22:"وصلت مركز الفرز",23:"في الطريق إليك",24:"خرجت للتوصيل",25:"تم التسليم",30:"تم التسليم",31:"تم التسليم جزئيًا",40:"جارٍ الإرجاع",41:"في طريق العودة للمرسل",45:"تم التوصيل",46:"تم إرجاعها إلى المرسل",47:"استثناء - تواصل معنا",48:"ملغاة",49:"مرفوضة",50:"مفقودة",60:"تم الإلغاء",100:"استثناء - تواصل معنا"}
VALUE_AR={"Delivered":"تم التوصيل","Returned to business":"تم إرجاعها إلى المرسل","Returning to business":"جارٍ الإرجاع إلى المرسل","Returned":"تم الإرجاع","Cancelled":"ملغاة","Canceled":"ملغاة","Terminated":"ملغاة","Exception":"استثناء - تواصل معنا","Delivering":"خرجت للتوصيل","Out for delivery":"خرجت للتوصيل","Picked up":"تم الاستلام من المرسل","Received at warehouse":"وصلت مركز الفرز","In transit":"في الطريق","Processing":"قيد التنفيذ","Created":"تم إنشاء الشحنة","Awaiting pickup":"بانتظار الاستلام","Lost":"مفقودة","Refused":"مرفوضة","Partially delivered":"تم التسليم جزئيًا"}
def clean(d):
    state=d.get("state") or {}; city=((d.get("dropOffAddress") or {}).get("city") or {})
    return {"trackingNumber":d.get("trackingNumber"),"state":VALUE_AR.get(state.get("value"), STATE_AR.get(state.get("code"), state.get("value") or "غير معروف")),"city":city.get("nameAr") or city.get("name"),"cod":d.get("cod"),"attempts":d.get("numberOfAttempts"),"createdAt":d.get("createdAt"),"updatedAt":d.get("updatedAt")}
class handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_json(self,code,obj):
        data=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8"); self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        try: payload=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))))
        except Exception: return self.send_json(400,{"error":"طلب غير صالح"})
        phone=re.sub(r"[\s\-()]","",str(payload.get("phone","")))
        phone=re.sub(r"^\+?2(?=01[0125]\d{8}$)","",phone)
        if not re.fullmatch(r"01[0125]\d{8}",phone):
            return self.send_json(400,{"error":"ادخل رقم موبايل مصري صحيح من 11 رقم يبدأ بـ 01"})
        key=os.environ.get("BOSTA_API_KEY","")
        req=urllib.request.Request(BOSTA,data=json.dumps({"mobilePhones":[phone]}).encode(),method="POST",headers={"Content-Type":"application/json","Accept":"application/json","Authorization":key})
        try:
            with urllib.request.urlopen(req,timeout=30) as r: result=json.loads(r.read().decode())
        except Exception:
            return self.send_json(502,{"error":"خدمة التتبع غير متاحة حاليًا، حاول بعد قليل"})
        deliveries=((result.get("data") or {}).get("deliveries") or [])
        deliveries=sorted(deliveries,key=lambda d:d.get("updatedAt") or "",reverse=True)[:10]
        self.send_json(200,{"shipments":[clean(d) for d in deliveries]})
