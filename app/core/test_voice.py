from datetime import date
import time
import uuid
from unittest.mock import patch
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from delivery.commands import parse
from delivery.models import Shift
from desk.voice import process
from .voice import draft, confirm
from .media_voice import transcribe, GATE


class SpeechTests(TestCase):
    phrase = "вчера заработал две тысячи четыреста рублей после удержаний, пробег 90 км"

    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(username="owner")
        self.day = date(2026,12,29)
        self.event = str(uuid.uuid4())

    def test_examples(self):
        examples = [
            ("позавчера доход 2 400 на руки", dict(day="2026-12-27", amount="2400",basis="net")),
            ("вчера итог яндекс про 1250,75",dict(day="2026-12-28",amount="1250.75",basis="net")),
            ("28 декабря с 23:40 до 02:10",dict(day="2026-12-28",start="23:40",end="02:10")),
            ("28.12.2026 с шести вечера до десяти",dict(day="2026-12-28",start="18:00",end="22:00")),
            ("бензин по 61 рубль 5 копеек",dict(price="61.05")),
            ("расход 11,7 л/100 км",dict(burn="11.7")),
            ("израсходовал 9 с половиной литров",dict(litres="9.5")),
            ("проехал 101,7 километра",dict(km="101.7")),
            ("доход тысяча девятьсот до удержаний",dict(amount="1900",basis="gross")),
            ("итог 3000 после комиссий, до налога",dict(amount="3000",basis="day")),
            ("ожидаемый бонус 150",dict(pending="150")),
            ("без бонусов, расходы 0 рублей",dict(bonus="0",extra="0")),
            ("вывод 27 рублей, 10 заказов, 13 вручений",dict(withdrawal="27",orders="10",handoffs="13")),
        ]
        for phrase, want in examples:
            with self.subTest(phrase=phrase):
                _, got, _, errors = parse(phrase,self.day)
                self.assertEqual((got,errors),(want,[]))

    def test_block(self):
        for phrase in ["вчера заработал 300","вчера","сегодня 11 литров","нет", "удали все",
                       self.phrase+" пробег 100",self.phrase+" бонус 300",self.phrase+" сегодня",
                       self.phrase+" до удержаний",self.phrase+" с 25:00 до 26:00",
                       self.phrase+" расход 11 л",self.phrase+" с 6 до 10",
                       self.phrase+" расходы -500",self.phrase+" или 2000"]:
            with self.subTest(phrase=phrase):
                cmd=draft(phrase,"pwa_text",1,self.event,self.day)
                self.assertTrue(cmd["missing_fields"] or cmd["ambiguities"])
                self.assertIsNone(confirm(cmd,1))
        self.assertFalse(Shift.objects.exists())

    def test_http(self):
        endpoint = "/voice/command/"
        def post(op,**kwargs):
            from urllib.parse import urlencode
            return self.client.post(endpoint,urlencode(dict(op=op,event=self.event,**kwargs)),
                                    content_type="application/x-www-form-urlencoded")
        self.assertEqual(post("parse").status_code,302)
        self.assertEqual(self.client.get("/voice/assets/c2e03f26/speech.js").status_code,302)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get("/voice/assets/c2e03f26/django.key").status_code,404)
        self.assertEqual(self.client.post(endpoint,b"data",content_type="audio/ogg").status_code,400)
        a=post("parse",text=self.phrase).json()
        b=post("parse",text=self.phrase.replace("90","110")).json()
        self.assertEqual(post("confirm",nonce=a["nonce"]).status_code,409)
        self.assertFalse(Shift.objects.exists())
        for _ in range(2):
            self.assertIn("saved",post("confirm",nonce=b["nonce"],amount="8000").json())
        row=Shift.objects.get()
        self.assertEqual((row.amount,row.km,row.extra,row.bonus),(2400,110,None,None))
        self.assertIn("period=week",post("parse",text="сравни смены за неделю").json()["url"])
        url=post("parse",text="что если бензин по 68, пробег 110 км").json()["url"]
        self.assertEqual(self.client.get(url).context["form"].initial["price"],"68")
        c=post("parse",text=self.phrase).json()
        post("cancel",nonce=c["nonce"])
        self.assertEqual(post("confirm",nonce=c["nonce"]).status_code,409)

    def test_concurrent_record(self):
        first = draft(self.phrase, "pwa_text", 7, self.event, self.day)
        second = draft(self.phrase+" расходы 10", "pwa_text", 7, self.event, self.day)
        self.assertIsNotNone(confirm(first,7))
        self.assertIsNone(confirm(second,7))
        self.assertIsNone(Shift.objects.get().extra)

    def test_limits(self):
        self.client.force_login(self.owner)
        with patch("core.voice.cache.add",return_value=False), patch("core.voice.cache.incr",return_value=36):
            self.assertEqual(self.client.post("/voice/command/","op=parse",
                             content_type="application/x-www-form-urlencoded").status_code,429)
        with self.assertRaises(ValueError):
            transcribe(bytes(12*1024*1024+1))

    def test_metadata(self):
        cmd=draft(self.phrase,"pwa_voice",7,self.event,self.day)
        self.assertIsNone(confirm(cmd,8))
        cmd["received"]-=901
        self.assertIsNone(confirm(cmd,7))
        self.assertFalse(Shift.objects.exists())

    def test_pressure(self):
        with GATE, self.assertRaises(ValueError):
            transcribe(b"media")
        with patch("core.media_voice.run",side_effect=MemoryError), self.assertRaises(MemoryError):
            transcribe(b"media")
        self.assertFalse(GATE.locked())

    @patch("desk.voice.transcribe")
    def test_chat(self,asr):
        asr.return_value = {"text":self.phrase}
        state={"owner":7}
        def msg(i,**kw):
            return process(dict(message_id=i,**kw),state,time.time(),lambda key:b"ogg")
        note={"file_id":"x","duration":15}
        self.assertIn("/ok_",msg(1,video_note=note,forward_origin={}))
        self.assertFalse(msg(1,video_note=note))
        asr.assert_called_once()
        cmd=state["command"]
        cmd["reply"]=12
        self.assertIn("последний",msg(2,text="исправь",reply_to_message={"message_id":11}))
        state["media_at"]-=6
        asr.return_value={"text":"Нет, пробег был сто десять километров"}
        self.assertIn("110",msg(3,voice=note,reply_to_message={"message_id":12}))
        msg(4,text="/ok_"+cmd["nonce"])
        self.assertFalse(Shift.objects.exists())
        code=state["command"]["nonce"]
        for _ in range(2):
            msg(5,text="/ok_"+code)
        self.assertEqual(Shift.objects.get().km,110)
        msg(6,text="/pdc "+self.phrase)
        msg(7,text="/cancel_"+state["command"]["nonce"])
        self.assertNotIn("command",state)
        self.assertEqual(Shift.objects.count(),1)
