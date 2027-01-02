"""Перевірка редактора перекладу без моделі: ./venv/bin/python test_context_editor.py

Замість llama-server — підставний HTTP-сервер, який можна зламати чи сповільнити.
"""
import json
import os
import stat
import sys
import tempfile
import time
import unittest

import context_editor
from context_editor import ContextEditor, build_messages, parse_answer, sound_similarity

FAKE_SERVER = '''#!{python}
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
control = os.path.join(os.path.dirname(os.path.abspath(__file__)), "control.json")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.reply({{}})
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        c = json.load(open(control))
        if c.get("die"): os._exit(1)
        time.sleep(c.get("delay", 0))
        last = request["messages"][-1]["content"]
        check = last.startswith("Original:")
        if not check: json.dump({{"last": last}}, open(control + ".last", "w"))
        if check:
            bad = c.get("verdict") == "different" or c.get("bad", "\\0") in last
            word = "different" if bad else "same"
            self.reply({{"choices": [{{"finish_reason": "length", "message": {{"content": word}},
                "logprobs": {{"content": [{{"top_logprobs": [{{"token": word, "logprob": -0.1}}, {{"token": "same" if bad else "different", "logprob": c.get("score", -9)}}]}}]}}}}]}})
            return
        try:
            self.reply({{"choices": [{{"finish_reason": c.get("finish", "stop"),
                                     "message": {{"content": c["answer"]}}}}]}})
        except OSError: pass
HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), H).serve_forever()
'''


class Rules(unittest.TestCase):
    def test_prompt_has_context_and_literal(self):
        last = build_messages(["Раз.", "Два."], "Три.", "Three.")[-1]["content"]
        self.assertEqual(last, "Earlier: Раз. Два.\nPhrase: Три.\nLiteral machine translation: Three.")
        self.assertEqual(build_messages([], "Три.", None)[-1]["content"], "Phrase: Три.")

    def test_bad_answers_are_rejected(self):
        ok = ("Падри падають.", "Padres fall.", "My PC is lagging.", "Комп тормозить.")
        self.assertEqual(parse_answer("Кадри падають.\nThe frames drop.", *ok),
                         ("Кадри падають.", "The frames drop."))
        for bad in ("", "The frames drop.", "Кадри падають.\nThe\nframes.",
                    "Кадри падають.\nThe кадри drop.", "Frames.\nThe frames drop.",
                    "Кадри падають.\nMy PC is lagging.",
                    "Мій кіт спить на столі.\nMy cat is asleep on the table.",
                    "Кадри падають.\n" + "The phrase means that the frames fall. " * 3):
            self.assertIsNone(parse_answer(bad, *ok), bad)

    def test_no_full_stop_in_the_middle_of_a_sentence(self):
        google = ("The results will be published", "", "")
        self.assertEqual(parse_answer("Результати будуть опубліковані.\nThe results will be published.",
                                      "Результати будуть опубліковані", *google),
                         ("Результати будуть опубліковані", "The results will be published"))
        self.assertEqual(parse_answer("Результати опубліковані.\nThe results are out.",
                                      "Результати опубліковані.", *google)[1], "The results are out.")

    def test_real_repetition_is_allowed(self):
        self.assertTrue(parse_answer("Чекай мене тут.\nWait for me here.", "Чекай мене тут.",
                                     "Wait for me here.", "Wait for me here.", "Чекай мене тут."))

    def test_invented_line_is_not_similar(self):
        self.assertGreater(sound_similarity("Люч лежить под ковом", "Ключ лежить под ковром"),
                           context_editor.MIN_SIMILARITY)
        self.assertLess(sound_similarity("Раї почастиві відполюток", "Нада її почистити від пилюки"),
                        context_editor.MIN_SIMILARITY)


    def test_invented_word_is_not_shown(self):
        args = ("Oh, new fish,", "", "")
        self.assertEqual(parse_answer("О, новая игра,\nOh, a new game,", "О, новая рыба,", *args)[0],
                         "О, новая рыба,")
        self.assertEqual(parse_answer("Там работає Клод.\nClaude works there.",
                                      "Там рабо та є Клод.", "Claude works there.", "", "")[0],
                         "Там работає Клод.")
        # Російське слово не переписуємо українською.
        self.assertEqual(parse_answer("Все на місці.\nEverything is in place.", "Все на месте.",
                                      "Everything is in place.", "", ""),
                         ("Все на месте.", "Everything is in place."))


class Process(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.server = os.path.join(self.dir.name, "llama-server")
        with open(self.server, "w") as f:
            f.write(FAKE_SERVER.format(python=sys.executable))
        os.chmod(self.server, os.stat(self.server).st_mode | stat.S_IXUSR)
        self.control(answer="Раз два три!\nFixed.")
        self.log = []
        self.editor = ContextEditor(self.server, "model.gguf", 0, timeout=0.4, log=self.log.append)
        self.editor.start()
        self.assertTrue(self.editor._ready.wait(10))

    def tearDown(self):
        self.editor.stop()
        self.dir.cleanup()

    def control(self, **values):
        path = os.path.join(self.dir.name, "control.json")
        with open(path + ".new", "w") as f:
            json.dump(values, f)
        os.replace(path + ".new", path)

    def last_request(self):
        with open(os.path.join(self.dir.name, "control.json.last")) as f:
            return json.load(f)["last"]

    def test_edit_uses_earlier_lines(self):
        self.assertEqual(self.editor.edit("Раз два тли.", "One two tli."), ("Раз два три!", "Fixed."))
        self.control(answer="Чотири.\nFour!")
        self.assertEqual(self.editor.edit("Чотири.", "Four."), ("Чотири.", "Four!"))
        self.assertIn("Earlier: Раз два три!\nPhrase: Чотири.", self.last_request())

    def test_old_lines_are_forgotten(self):
        self.editor.edit("Раз.", "One.")
        at, text = self.editor._history.pop()
        self.editor._history.append((at - context_editor.CONTEXT_MAX_AGE - 1, text))
        self.editor.edit("Два.", "Two.")
        self.assertNotIn("Earlier", self.last_request())

    def test_slow_model_falls_back_and_rests(self):
        self.control(answer="Раз.\nLate.", delay=1)
        started = time.monotonic()
        for _ in range(context_editor.MAX_MISSES):
            self.assertIsNone(self.editor.edit("Раз.", "One."))
        self.assertLess(time.monotonic() - started, 2)
        started = time.monotonic()
        self.assertIsNone(self.editor.edit("Два.", "Two."))
        self.assertLess(time.monotonic() - started, 0.05)

    def test_crash_restarts(self):
        self.control(die=True, answer="")
        self.assertIsNone(self.editor.edit("Раз.", "One."))
        self.control(answer="Два.\nBack.")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and self.editor.edit("Два.", "Two.") is None:
            time.sleep(0.2)
        self.assertEqual(self.editor.edit("Два.", "Two."), ("Два.", "Back."))

    def test_lines_that_do_not_match_are_rejected(self):
        self.control(answer="Раз.\nTwo.", verdict="different")
        self.assertIsNone(self.editor.edit("Раз.", "One."))

    def test_google_is_shown_if_it_matches(self):
        self.control(answer="Раз.\nTwo.", bad="Two.")
        self.assertEqual(self.editor.edit("Раз.", "One."), ("Раз.", "One."))

    def test_english_needs_no_translation(self):
        self.assertEqual(self.editor.edit("No idea.", "No idea."), ("No idea.", "No idea."))
        self.assertEqual(self.editor.edit("Uh-huh.", "Uh-huh.", 0.3), ("Uh-huh.", "Uh-huh."))
        self.assertIsNone(self.editor.edit("Genau.", "Genau.", 0.33))
        self.assertIsNone(self.editor.edit("To ja ponę.", None))

    def test_unsure_word_needs_a_surer_check(self):
        self.control(answer="Раз.\nOne.", score=-4.0)
        self.assertEqual(self.editor.edit("Раз.", "One."), ("Раз.", "One."))
        self.assertIsNone(self.editor.edit("Раз.", "One.", 0.3))

    def test_unfinished_answer_is_rejected(self):
        self.control(answer="Раз.\nCut off", finish="length", bad="One.")
        self.assertIsNone(self.editor.edit("Раз.", "One."))


if __name__ == "__main__":
    unittest.main()
