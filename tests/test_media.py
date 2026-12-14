"""Voice notes (D-113), prescription photos (D-112) and the valid-till reminder (D-114). No model, no
Whisper, no WhatsApp: every outside call is a fake."""
import json
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from sukhamano import app, llm, prescription, scheduler, voice, whatsapp


# ---- WhatsApp parsing and download ------------------------------------------------------------------

def webhook(msg):
    return {"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}


def test_parse_voice_note_and_photo():
    audio = whatsapp.parse_webhook(webhook({"from": "91", "type": "audio", "audio": {"id": "m1", "mime_type": "audio/ogg; codecs=opus", "voice": True}}))
    photo = whatsapp.parse_webhook(webhook({"from": "91", "type": "image", "image": {"id": "m2", "mime_type": "image/jpeg", "caption": "new rx"}}))
    assert audio == [{"from": "91", "kind": "audio", "text": "", "media_id": "m1", "mime": "audio/ogg; codecs=opus"}]
    assert photo == [{"from": "91", "kind": "image", "text": "new rx", "media_id": "m2", "mime": "image/jpeg"}]


class Resp:
    def __init__(self, data=None, content=b"", status=200):
        self._data, self.content, self.status_code = data, content, status

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_download_media_uses_the_token_twice(monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "tok")
    seen = []

    def get(url, headers, timeout):
        seen.append((url, headers["Authorization"]))
        return Resp({"url": "https://cdn/x", "mime_type": "image/jpeg", "file_size": 10}) if "graph" in url else Resp(content=b"IMG")

    monkeypatch.setattr(whatsapp.httpx, "get", get)
    assert whatsapp.download_media("m9") == (b"IMG", "image/jpeg")
    assert seen == [("https://graph.facebook.com/v25.0/m9", "Bearer tok"), ("https://cdn/x", "Bearer tok")]


def test_download_media_refuses_huge_files(monkeypatch):
    monkeypatch.setenv("WHATSAPP_TOKEN", "tok")
    monkeypatch.setattr(whatsapp.httpx, "get", lambda url, headers, timeout: Resp({"url": "u", "file_size": 10 ** 9}))
    with pytest.raises(ValueError):
        whatsapp.download_media("m9")


# ---- voice -------------------------------------------------------------------------------------------

def seg(text, no_speech=0.1, logprob=-0.3):
    return SimpleNamespace(text=text, no_speech_prob=no_speech, avg_logprob=logprob)


def fake_whisper(monkeypatch, by_task, language="en"):
    calls = []

    def segments(source, task):
        calls.append(task)
        return by_task[task], SimpleNamespace(language=language)

    monkeypatch.setattr(voice, "_segments", segments)
    return calls


def test_english_note_is_transcribed_once(monkeypatch):
    calls = fake_whisper(monkeypatch, {"transcribe": [seg(" I took my tablet. "), seg("All fine.")]})
    heard = voice.transcribe(b"ogg")
    assert heard["text"] == "I took my tablet. All fine." and heard["english"] == heard["text"]
    assert not heard["unclear"] and calls == ["transcribe"]
    assert voice.reader_text(heard) == "I took my tablet. All fine."
    assert voice.heard_line(heard) == "🎙️ I heard: “I took my tablet. All fine.”"


def test_hindi_note_also_gets_an_english_translation(monkeypatch):
    calls = fake_whisper(monkeypatch, {"transcribe": [seg("सीने में दर्द है")], "translate": [seg("There is chest pain")]},
                         language="hi")
    heard = voice.transcribe("note.wav")
    assert calls == ["transcribe", "translate"]
    assert voice.reader_text(heard) == "सीने में दर्द है (There is chest pain)"


def test_noise_or_mumbling_is_unclear(monkeypatch):
    fake_whisper(monkeypatch, {"transcribe": [seg("uh", no_speech=0.9)]})
    assert voice.transcribe(b"x")["unclear"]
    fake_whisper(monkeypatch, {"transcribe": [seg("something", logprob=-1.6)]})
    heard = voice.transcribe(b"x")
    assert heard["unclear"] and "couldn't hear" in voice.heard_line(heard)


def test_whisper_model_loads_once(monkeypatch):
    import sys

    made = []

    class FakeModel:
        def __init__(self, name, device, compute_type):
            made.append((name, device, compute_type))

        def transcribe(self, source, **kw):
            return iter([seg("hello")]), SimpleNamespace(language="en")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(voice, "_model", None)
    voice.transcribe(b"a")
    voice.transcribe(b"b")
    assert made == [(voice.MODEL_NAME, "cpu", "int8")]


# ---- prescriptions -----------------------------------------------------------------------------------

RX = {"is_prescription": True, "readable": True, "cut_off": False, "doctor": "Dr. Meera Raghavan", "date": "2026-12-02",
      "valid_till": None, "duration_days": 30, "instruction_text": False,
      "medicines": [{"name": "Amlodipine", "strength": "5 mg", "timing": "1-0-0"}, {"name": " "}]}


def fake_vision(monkeypatch, reply):
    def vision(prompt, image, mime, schema, purpose):
        if isinstance(reply, Exception):
            raise reply
        return json.loads(json.dumps(reply))

    monkeypatch.setattr(llm, "vision", vision)


def test_read_computes_valid_till_from_a_written_duration(monkeypatch):
    fake_vision(monkeypatch, RX)
    rx = prescription.read(b"jpg")
    assert rx["status"] == "ok" and rx["valid_till"] == "2027-01-01"
    assert [m["name"] for m in rx["medicines"]] == ["Amlodipine"]  # an empty name is dropped


@pytest.mark.parametrize("reply,status", [
    ({**RX, "is_prescription": False}, "not_prescription"),
    ({**RX, "readable": False}, "unreadable"),
    ({**RX, "medicines": []}, "unreadable"),
    (RuntimeError("down"), "failed"),
])
def test_read_statuses(monkeypatch, reply, status):
    fake_vision(monkeypatch, reply)
    assert prescription.read(b"jpg")["status"] == status


def test_read_a_cut_off_photo_is_unreadable_even_with_medicines(monkeypatch):
    fake_vision(monkeypatch, {**RX, "cut_off": True})  # readable, medicines listed, but the page is cut
    rx = prescription.read(b"jpg")
    assert rx["status"] == "unreadable" and rx["cut_off"] is True
    text, buttons = prescription.card(rx, "Amma", date(2026, 12, 17))
    assert "cut off" in text and "full page" in text and buttons is None  # nothing offered for saving


def test_read_treats_a_missing_cut_off_as_cut_off(monkeypatch):
    fake_vision(monkeypatch, {k: v for k, v in RX.items() if k != "cut_off"})
    rx = prescription.read(b"jpg")
    assert rx["status"] == "unreadable" and rx["cut_off"] is True


def test_read_a_whole_page_is_not_cut_off(monkeypatch):
    fake_vision(monkeypatch, RX)
    rx = prescription.read(b"jpg")
    assert rx["status"] == "ok" and rx["cut_off"] is False


def test_cut_off_is_a_required_schema_field():
    assert prescription.SCHEMA["properties"]["cut_off"] == {"type": "boolean"}
    assert "cut_off" in prescription.SCHEMA["required"]


def test_not_a_prescription_wins_over_cut_off(monkeypatch):
    fake_vision(monkeypatch, {**RX, "is_prescription": False, "cut_off": True})
    rx = prescription.read(b"jpg")
    assert rx["status"] == "not_prescription"
    assert "doesn't look like" in prescription.card(rx, "Amma", date(2026, 12, 17))[0]


def test_valid_till_is_written_or_computed_never_guessed():
    assert prescription.valid_till({"valid_till": "2027-03-01", "date": "2026-12-02", "duration_days": 30}) == date(2027, 3, 1)
    assert prescription.valid_till({"date": "2026-12-05", "duration_days": 14}) == date(2026, 12, 19)
    assert prescription.valid_till({"date": "2026-12-05", "duration_days": None}) is None
    assert prescription.valid_till({"date": "05/12/2026", "duration_days": 14}) is None  # not ISO: no guess
    assert prescription.valid_till({"date": "2026-12-05", "duration_days": 5000}) is None


def test_card_lists_what_was_read_and_asks_to_confirm():
    rx = {**RX, "status": "ok", "valid_till": "2027-01-01", "instruction_text": True, "medicines": RX["medicines"][:1]}
    text, buttons = prescription.card(rx, "Amma", date(2026, 12, 17))
    assert "Dr. Meera Raghavan" in text and "• Amlodipine 5 mg 1-0-0" in text
    assert "Valid till: 1 Jan 2027. I'll remind you 3 days before." in text
    assert "note addressed to an assistant, which I ignored" in text
    assert buttons == [("rx_save", "Save"), ("rx_wrong", "Not right")]


@pytest.mark.parametrize("valid_till,expect", [(None, "not written"), ("2026-12-01", "already expired")])
def test_card_says_when_there_is_no_reminder(valid_till, expect):
    rx = {**RX, "status": "ok", "valid_till": valid_till, "doctor": None}
    text, _ = prescription.card(rx, "Amma", date(2026, 12, 17))
    assert expect in text and "Doctor:" not in text


@pytest.mark.parametrize("status,expect", [("failed", "send it again"), ("not_prescription", "doesn't look like"),
                                           ("unreadable", "sharper photo")])
def test_card_for_a_photo_with_nothing_to_save(status, expect):
    text, buttons = prescription.card({"status": status}, "Amma", date(2026, 12, 17))
    assert expect in text and buttons is None


def test_reminder_once_within_three_days():
    rx = {"valid_till": "2026-12-20", "doctor": "Dr. Meera Raghavan"}
    assert not prescription.reminder_due(rx, date(2026, 12, 16))
    assert prescription.reminder_due(rx, date(2026, 12, 17))
    assert prescription.reminder_due(rx, date(2026, 12, 20))
    assert not prescription.reminder_due(rx, date(2026, 12, 21))
    assert not prescription.reminder_due({**rx, "reminded_on": "2026-12-17"}, date(2026, 12, 18))
    assert not prescription.reminder_due(None, date(2026, 12, 18))
    assert "ends in 3 days" in prescription.reminder_text(rx, "Amma", date(2026, 12, 17))
    assert "ends tomorrow" in prescription.reminder_text(rx, "Amma", date(2026, 12, 19))
    text = prescription.reminder_text({"valid_till": "2026-12-20"}, "Amma", date(2026, 12, 20))
    assert "ends today" in text and "book a visit with the doctor" in text


def test_answer_words():
    assert prescription.answer("rx_save") == prescription.answer("Save") == "save"
    assert prescription.answer("rx_wrong") == prescription.answer("not right") == "wrong"
    assert prescription.answer("taken") is None


def test_store_keeps_the_newest_and_the_reminder(tmp_path):
    store = prescription.Store(str(tmp_path / "rx.db"))
    assert store.current() is None
    store.save({"doctor": "A", "valid_till": "2027-01-01", "medicines": []}, date(2026, 12, 1))
    store.save({"doctor": "B", "valid_till": "2027-02-01", "medicines": []}, date(2026, 12, 2))
    rx = store.current()
    assert rx["doctor"] == "B" and rx["reminded_on"] is None
    store.mark_reminded(rx["id"], date(2026, 12, 3))
    assert store.current()["reminded_on"] == "2026-12-03"


# ---- the WhatsApp flow -------------------------------------------------------------------------------

@pytest.fixture
def phones(monkeypatch, tmp_path):
    from sukhamano import runtime

    monkeypatch.setenv("ELDER_PHONE", "91e")
    monkeypatch.setenv("FAMILY_PHONE", "91f")
    monkeypatch.setenv("ELDER_NAME", "Amma")
    sent, runs = [], []
    monkeypatch.setattr(whatsapp, "send", lambda to, text, buttons=None: sent.append((to, text, buttons)) or True)
    monkeypatch.setattr(app, "run", lambda event, thread: runs.append(event))
    monkeypatch.setattr(runtime, "rx_store", prescription.Store(str(tmp_path / "rx.db")))
    monkeypatch.setattr(runtime, "_pending_rx", {})
    return SimpleNamespace(sent=sent, runs=runs, runtime=runtime)


def test_photo_then_save(monkeypatch, phones):
    monkeypatch.setattr(whatsapp, "download_media", lambda mid: (b"jpg", "image/jpeg"))
    fake_vision(monkeypatch, {**RX, "valid_till": "2099-01-01"})
    app.handle({"from": "91f", "kind": "image", "text": "", "media_id": "m", "mime": "image/jpeg"})
    assert phones.sent[-1][2] == [("rx_save", "Save"), ("rx_wrong", "Not right")]
    app.handle({"from": "91f", "kind": "button", "text": "rx_save"})
    assert phones.sent[-1][1].startswith("✅ Saved. I'll remind you 3 days before")
    assert phones.runtime.rx_store.current()["valid_till"] == "2099-01-01" and phones.runs == []
    app.handle({"from": "91f", "kind": "text", "text": "prescription"})
    assert phones.sent[-1][1].startswith("📋 Saved prescription for Amma") and "Please check" not in phones.sent[-1][1]


def test_photo_then_not_right_saves_nothing(monkeypatch, phones):
    monkeypatch.setattr(whatsapp, "download_media", lambda mid: (b"jpg", ""))
    fake_vision(monkeypatch, RX)
    app.handle({"from": "91e", "kind": "image", "text": "", "media_id": "m", "mime": ""})
    app.handle({"from": "91e", "kind": "button", "text": "rx_wrong"})
    assert "haven't saved" in phones.sent[-1][1] and phones.runtime.rx_store.current() is None


def test_save_with_no_card_waiting_goes_to_the_agent(phones):
    app.handle({"from": "91e", "kind": "button", "text": "rx_save"})
    assert phones.runs and phones.runs[0]["text"] == "rx_save"


def test_show_prescription_when_none_saved(phones):
    app.handle({"from": "91f", "kind": "text", "text": "prescription"})
    assert "No prescription saved yet" in phones.sent[-1][1]


def test_failed_download_is_said(monkeypatch, phones):
    def boom(mid):
        raise RuntimeError("expired url")

    monkeypatch.setattr(whatsapp, "download_media", boom)
    app.handle({"from": "91e", "kind": "audio", "text": "", "media_id": "m", "mime": "audio/ogg"})
    assert phones.sent == [("91e", "Sorry, I couldn't open that file. Please send it again.", None)] and phones.runs == []


def test_voice_note_from_amma_is_handled_like_text(monkeypatch, phones):
    monkeypatch.setattr(whatsapp, "download_media", lambda mid: (b"ogg", "audio/ogg"))
    monkeypatch.setattr(voice, "transcribe", lambda audio: {"text": "chest pain", "english": "chest pain",
                                                            "language": "en", "unclear": False, "ms": 1.0})
    app.handle({"from": "91e", "kind": "audio", "text": "", "media_id": "m", "mime": "audio/ogg"})
    assert phones.sent[0] == ("91e", "🎙️ I heard: “chest pain”", None)
    assert phones.runs[0]["kind"] == "text" and phones.runs[0]["text"] == "chest pain"


def test_unclear_voice_note_records_nothing(monkeypatch, phones):
    monkeypatch.setattr(whatsapp, "download_media", lambda mid: (b"ogg", "audio/ogg"))
    monkeypatch.setattr(voice, "transcribe", lambda audio: {"text": "", "english": "", "language": "en",
                                                            "unclear": True, "ms": 1.0})
    app.handle({"from": "91e", "kind": "audio", "text": "", "media_id": "m", "mime": "audio/ogg"})
    assert "couldn't hear" in phones.sent[0][1] and phones.runs == []


def test_strangers_are_ignored(phones):
    app.handle({"from": "999", "kind": "image", "text": "", "media_id": "m", "mime": ""})
    assert phones.sent == [] and phones.runs == []


def test_reminder_goes_to_the_family_once(phones):
    phones.runtime.rx_store.save({"doctor": "Dr. Meera Raghavan", "valid_till": "2026-12-20", "medicines": []},
                                 date(2026, 12, 1))
    assert not phones.runtime.prescription_reminder(date(2026, 12, 10))
    assert phones.runtime.prescription_reminder(date(2026, 12, 17))
    assert phones.sent[-1][0] == "91f" and "Dr. Meera Raghavan" in phones.sent[-1][1]
    assert not phones.runtime.prescription_reminder(date(2026, 12, 18))


def test_scheduler_tick_sends_the_reminder_after_check_in_time(monkeypatch, tmp_path):
    from sukhamano import runtime

    sent = []
    monkeypatch.setattr(runtime, "prescription_reminder", lambda on: sent.append(on) or True)
    monkeypatch.setattr(runtime, "run", lambda event, thread: {})
    monkeypatch.setattr(runtime, "replied_today", lambda: True)
    jobs = scheduler.JobLog(str(tmp_path / "j.db"))
    assert "rx_reminder" not in scheduler.tick(datetime(2026, 12, 17, 7, 0), jobs) and sent == []
    assert "rx_reminder" in scheduler.tick(datetime(2026, 12, 17, 12, 0), jobs)


def test_scheduler_survives_a_failing_reminder(monkeypatch, tmp_path):
    from sukhamano import runtime

    def boom(on):
        raise RuntimeError("db locked")

    monkeypatch.setattr(runtime, "prescription_reminder", boom)
    monkeypatch.setattr(runtime, "run", lambda event, thread: {})
    assert scheduler.tick(datetime(2026, 12, 17, 8, 0), scheduler.JobLog(str(tmp_path / "j.db"))) == ["check_in"]
