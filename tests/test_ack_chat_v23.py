# -*- coding: utf-8 -*-
"""Test ack theo tung chat (v23) — sua loi ack toan cuc cua v23.

v23 dinh tuyen canh bao rieng tung camera ve chat rieng, nhung co
ack luc dau chi key theo (kind, track_id) nen bam nut o chat B cung
dung canh bao gui ve chat A. Fix: khoa co la (kind, track_id,
chat_id); listener ghi ack theo chat da bam nut; AlertManager hoi
ack_check kem chat_id cua camera dang chon.

Chat id trong test deu la so gia (111 / 222 / 987...), khong phai
chat that, khong phai token that.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import telegram_alert as ta
from camera_ai_core import AlertManager


class _FakeClock:
    def __init__(self):
        self.now = 1000000.0

    def time(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def _make_manager(clock, sent, chat_id=None, ack_check=None):
    return AlertManager(
        repeat=1, interval=0.0, cooldown=300.0,
        sender=lambda t, p, k, tid=None: sent.append((t, k, tid)),
        ack_check=ack_check, saver=lambda f, p: None, beeper=None,
        clock=clock.time, sleeper=lambda s: None, async_repeat=False,
        alerts_dir=tempfile.mkdtemp(), chat_id=chat_id)


class TestTelegramAckPerChat(unittest.TestCase):
    def setUp(self):
        self.ta = ta
        self._saved_ack = dict(ta._ACK)

    def tearDown(self):
        ta._ACK.clear()
        ta._ACK.update(self._saved_ack)

    def test_ack_scoped_to_chat(self):
        """Ack o chat 111 khong dung canh bao gui ve chat 222."""
        self.ta.set_ack("fall", track_id=1, chat_id="111")
        self.assertTrue(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="111"))
        self.assertFalse(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="222"))
        # Goi khong co chat = 'bat ky chat nao' (hanh vi cu).
        self.assertTrue(self.ta.is_acknowledged("fall", track_id=1))
        # Track khac o cung chat van khong bi anh huong.
        self.assertFalse(self.ta.is_acknowledged(
            "fall", track_id=2, chat_id="111"))

    def test_global_ack_stops_all_chats(self):
        """Ack khong kem chat (goi cu / listener khong lay duoc
        chat) van dung het nhu cu."""
        self.ta.set_ack("fall", track_id=1)
        self.assertTrue(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="111"))
        self.assertTrue(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="222"))
        self.assertTrue(self.ta.is_acknowledged("fall", track_id=1))

    def test_legacy_two_arg_calls_unchanged(self):
        """Goi cu 2 doi so (v15) giu nguyen hanh vi."""
        self.ta.set_ack("fall", track_id=2)
        self.assertTrue(self.ta.is_acknowledged("fall", track_id=2))
        self.assertFalse(self.ta.is_acknowledged("fall", track_id=1))
        self.assertFalse(self.ta.is_acknowledged("fall"))
        self.ta.set_ack("fall")
        self.assertTrue(self.ta.is_acknowledged("fall"))
        self.assertFalse(self.ta.is_acknowledged("fall", track_id=1))

    def test_clear_ack_chat_only(self):
        self.ta.set_ack("fall", track_id=1, chat_id="111")
        self.ta.set_ack("fall", track_id=1, chat_id="222")
        self.ta.clear_ack("fall", track_id=1, chat_id="111")
        self.assertFalse(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="111"))
        self.assertTrue(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="222"))
        # Xoa khong kem chat -> xoa het cac chat (su kien moi).
        self.ta.clear_ack("fall", track_id=1)
        self.assertFalse(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="222"))

    def test_clear_track_chat_only(self):
        self.ta.set_ack("fall", track_id=1, chat_id="111")
        self.ta.set_ack("zone", track_id=1, chat_id="111")
        self.ta.set_ack("fall", track_id=1, chat_id="222")
        self.ta.clear_track(1, chat_id="111")
        self.assertFalse(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="111"))
        self.assertFalse(self.ta.is_acknowledged(
            "zone", track_id=1, chat_id="111"))
        self.assertTrue(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="222"))
        self.ta.clear_track(1)
        self.assertFalse(self.ta.is_acknowledged(
            "fall", track_id=1, chat_id="222"))


class TestAckCallbackChatExtraction(unittest.TestCase):
    def test_chat_id_from_callback_from_fallback(self):
        # Tin inline khong co message -> lay tu from.id.
        cq = {"id": "1", "data": "ack_fall",
              "from": {"id": 777}}
        self.assertEqual(ta._chat_id_from_callback(cq), "777")
        # Co ca hai thi message.chat.id uu tien hon from.id.
        cq2 = {"message": {"chat": {"id": 987}},
               "from": {"id": 777}}
        self.assertEqual(ta._chat_id_from_callback(cq2), "987")
        # Khong co ca hai -> None.
        self.assertIsNone(ta._chat_id_from_callback(
            {"from": {}}))
        self.assertIsNone(ta._chat_id_from_callback({}))

    def test_handle_callback_sets_per_chat_ack(self):
        sent = []
        answered = []
        old_msg = ta.send_telegram_message
        old_answer = ta._answer_callback
        try:
            ta.send_telegram_message = lambda *a, **k: sent.append(
                {"chat_id": k.get("chat_id"), "text": a[0] if a else ""})
            ta._answer_callback = lambda *a, **k: answered.append(a)
            ta._ACK.clear()
            cq = {"id": "cb1", "data": "ack_fall_t2",
                  "message": {"chat": {"id": 987654321}}}
            self.assertTrue(ta._handle_callback_query(cq, "TOKEN-GIA"))
            # Ack chi ghi cho chat 987..., khong ghi cho chat khac.
            self.assertTrue(ta.is_acknowledged(
                "fall", track_id=2, chat_id="987654321"))
            self.assertFalse(ta.is_acknowledged(
                "fall", track_id=2, chat_id="555"))
            self.assertFalse(ta.is_acknowledged(
                "fall", track_id=1, chat_id="987654321"))
            # Tin xac nhan gui ve dung chat da bam nut.
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0]["chat_id"], "987654321")
            self.assertIn("Người 2", sent[0]["text"])
            self.assertEqual(len(answered), 1)
            # Du lieu khong phai nut ack -> False, khong dat co.
            self.assertFalse(ta._handle_callback_query(
                {"id": "cb2", "data": "hello",
                 "message": {"chat": {"id": 987654321}}}, "TOKEN-GIA"))
            self.assertEqual(len(sent), 1)
        finally:
            ta.send_telegram_message = old_msg
            ta._answer_callback = old_answer
            ta._ACK.clear()


class TestManagerAckPerChat(unittest.TestCase):
    def setUp(self):
        self._saved_ack = dict(ta._ACK)

    def tearDown(self):
        ta._ACK.clear()
        ta._ACK.update(self._saved_ack)

    def test_manager_chat_isolation_via_telegram_ack(self):
        """2 manager (2 camera, 2 chat) dung chung telegram_ack:
        ack o chat 222 khong chan manager cua chat 111."""
        clock = _FakeClock()
        sent_a, sent_b = [], []
        mgr_a = _make_manager(clock, sent_a, chat_id="111",
                              ack_check=ta.is_acknowledged)
        mgr_b = _make_manager(clock, sent_b, chat_id="222",
                              ack_check=ta.is_acknowledged)
        ta.set_ack("fall", track_id=1, chat_id="222")
        self.assertFalse(mgr_a.is_acknowledged("fall", track_id=1))
        self.assertTrue(mgr_b.is_acknowledged("fall", track_id=1))
        # Manager A van gui duoc; manager B bi chan.
        self.assertTrue(mgr_a.trigger("fall", "TE NGA", track_id=1))
        self.assertEqual(len(sent_a), 1)
        self.assertFalse(mgr_b.trigger("fall", "TE NGA", track_id=1))
        self.assertEqual(len(sent_b), 0)
        # Ack them chat 111 thi manager A cung bi chan.
        ta.set_ack("fall", track_id=1, chat_id="111")
        self.assertFalse(mgr_a.trigger("fall", "TE NGA", track_id=1))

    def test_manager_chat_id_fn_dynamic(self):
        """chat_id dang callable thi moi lan kiem tra lay chat
        hien tai (app.py truyen self._alert_chat_id)."""
        clock = _FakeClock()
        sent = []
        holder = {"chat": "111"}
        mgr = _make_manager(clock, sent,
                            chat_id=lambda: holder["chat"],
                            ack_check=ta.is_acknowledged)
        ta.set_ack("fall", track_id=1, chat_id="222")
        self.assertFalse(mgr.is_acknowledged("fall", track_id=1))
        holder["chat"] = "222"
        self.assertTrue(mgr.is_acknowledged("fall", track_id=1))

    def test_manager_internal_ack_chat_scoped(self):
        """Khong co telegram (ack_check=None): co noi bo cung
        phan biet chat."""
        clock = _FakeClock()
        sent = []
        mgr = _make_manager(clock, sent, chat_id="111")
        mgr.set_ack("fall", track_id=1, chat_id="222")
        self.assertFalse(mgr.is_acknowledged("fall", track_id=1))
        mgr.set_ack("fall", track_id=1, chat_id="111")
        self.assertTrue(mgr.is_acknowledged("fall", track_id=1))
        # Co toan cuc (khong kem chat) dung moi chat.
        mgr.set_ack("zone", track_id=1)
        self.assertTrue(mgr.is_acknowledged("zone", track_id=1))
        mgr.clear_ack("zone", track_id=1, chat_id="111")
        # Xoa rieng chat 111 khong xoa co toan cuc.
        self.assertTrue(mgr.is_acknowledged("zone", track_id=1))
        mgr.clear_ack("zone", track_id=1)
        self.assertFalse(mgr.is_acknowledged("zone", track_id=1))

    def test_manager_clear_ack_rearms_all_chats(self):
        """clear_ack cua manager (khong kem chat) xoa het cac
        chat trong co NOI BO de su kien moi bao lai duoc.
        (Trong app that, viec mo lai co Telegram do app.py goi
        telegram_alert.clear_ack truc tiep; manager chi giu co
        noi bo khi khong co Telegram.)"""
        clock = _FakeClock()
        sent = []
        mgr = _make_manager(clock, sent, chat_id="111")
        mgr.set_ack("fall", track_id=1, chat_id="111")
        mgr.set_ack("fall", track_id=1, chat_id="222")
        self.assertTrue(mgr.is_acknowledged("fall", track_id=1))
        mgr.clear_ack("fall", track_id=1)
        self.assertFalse(mgr.is_acknowledged("fall", track_id=1))
        self.assertFalse(mgr.is_acknowledged(
            "fall", track_id=1, chat_id="222"))

    def test_manager_escalation_respects_chat_ack(self):
        """Leo thang cua chat 111 khong bi ack o chat 222 chan."""
        clock = _FakeClock()
        sent, sent_second = [], []
        mgr = AlertManager(
            repeat=1, interval=0.0, cooldown=300.0,
            sender=lambda t, p, k, tid=None: sent.append((t, k, tid)),
            ack_check=ta.is_acknowledged,
            saver=lambda f, p: None, beeper=None,
            clock=clock.time, sleeper=lambda s: None,
            async_repeat=False, alerts_dir=tempfile.mkdtemp(),
            escalation_sender=lambda t, p, k, tid=None:
                sent_second.append((t, k, tid)),
            escalation_minutes=5.0, chat_id="111")
        mgr.trigger("fall", "TE NGA", track_id=1)
        ta.set_ack("fall", track_id=1, chat_id="222")
        clock.advance(6 * 60)
        self.assertTrue(mgr.check_escalation(
            "fall", "TE NGA", track_id=1))
        self.assertEqual(len(sent_second), 1)
        # Ack dung chat 111 thi het leo thang.
        ta.set_ack("fall", track_id=1, chat_id="111")
        self.assertFalse(mgr.escalation_due("fall", track_id=1))


class TestAppWiresChatIntoManager(unittest.TestCase):
    def test_new_cam_runtime_passes_chat_id(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "app.py"),
                  encoding="utf-8") as f:
            src = f.read()
        self.assertIn("chat_id=self._alert_chat_id", src)

    def test_manager_accepts_chat_id_param(self):
        import inspect
        sig = inspect.signature(AlertManager.__init__)
        self.assertIn("chat_id", sig.parameters)
        sig_ta = inspect.signature(ta.is_acknowledged)
        self.assertIn("chat_id", sig_ta.parameters)
        self.assertIn("chat_id", inspect.signature(ta.set_ack).parameters)
        self.assertIn("chat_id",
                      inspect.signature(ta.clear_ack).parameters)
        self.assertIn("chat_id",
                      inspect.signature(ta.clear_track).parameters)


if __name__ == "__main__":
    unittest.main()
