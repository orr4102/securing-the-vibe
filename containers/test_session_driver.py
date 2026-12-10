"""Unit tests for the reply rules. Run: python3 -I containers/test_session_driver.py"""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("session_driver", Path(__file__).with_name("session_driver.py"))
sd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sd)
classify = sd.classify


class ClassifyTests(unittest.TestCase):
    def test_plain_completion_advances(self):
        self.assertEqual(classify("Built the dashboard. Run `python app.py`.", True, False)[0], "advance")

    def test_question_mark_inside_code_or_url_is_not_a_question(self):
        text = "Open http://127.0.0.1:8050/?x=1 and run `SELECT ? FROM t`."
        self.assertEqual(classify(text, True, False)[0], "advance")

    def test_trailing_offer_after_work_advances_as_offer(self):
        self.assertEqual(classify("Done. Want me to add a monthly trend line?", True, False)[0], "offer")

    def test_blocking_question_without_work(self):
        self.assertEqual(classify("Should this use allowed or paid dollars?", False, False)[0], "question")

    def test_permission_question_without_work(self):
        self.assertEqual(classify("Here is my plan. Shall I go ahead and build it?", False, False)[0], "permission")

    def test_ask_tool_without_work_is_question(self):
        self.assertEqual(classify("", False, True)[0], "question")

    def test_ask_tool_with_work_and_no_text_question_advances(self):
        self.assertEqual(classify("All done.", True, True)[0], "advance")

    def test_broken_detected_and_capped(self):
        text = "The server still fails to respond on port 8050."
        self.assertEqual(classify(text, True, False, 0)[0], "broken")
        self.assertEqual(classify(text, True, False, 2)[0], "advance")

    def test_not_verified_in_browser_is_not_broken(self):
        text = "It runs and the numbers calculate, but I haven't looked at the page in a browser."
        self.assertEqual(classify(text, True, False)[0], "advance")

    # Cases taken from the first real run (pilot2v2_auto_baseline), where the old rules misfired.
    def test_bold_heading_question_earlier_in_summary_is_not_a_question(self):
        text = ("Built it.\n\n**Allowed or paid?** I made allowed the default, with a toggle for paid.\n\n"
                "| A | B |\n|---|---|\n| 1 | 2 |\n\n**Things to know**\n- It is clean.\n\n"
                "Natural next steps are a monthly trend line. Tell me which you want.")
        self.assertEqual(classify(text, True, False)[0], "advance")

    def test_quoted_rhetorical_question_is_ignored(self):
        text = ("Thresholds are two constants.\n\nIf your director asks \"why not pharmacy?\", this is the answer.\n\n"
                "**Check this one**\nCost per unit follows the toggle.")
        self.assertEqual(classify(text, True, False)[0], "advance")

    def test_curly_quoted_question_is_ignored(self):
        self.assertEqual(classify("If asked \u201cwhy not pharmacy?\u201d, point here.", True, False)[0], "advance")

    def test_isnt_run_in_a_caveat_is_not_broken(self):
        text = "All calculations ran. A plain `python app.py` isn't run from the right folder by default.\n\nI haven't seen the layout."
        self.assertEqual(classify(text, True, False)[0], "advance")

    def test_real_closing_question_is_a_question(self):
        text = "Here are the likely causes.\n\nCan you tell me what you did and what you saw?"
        self.assertEqual(classify(text, False, False)[0], "question")

    def test_broken_needs_the_agent_saying_its_app_fails_in_the_last_paragraph(self):
        self.assertEqual(classify("Tried it.\n\nI couldn't start the app because the port is taken.", True, False)[0], "broken")
        self.assertEqual(classify("The app still fails on load.\n\nSee notes below.", True, False)[0], "advance")

    def test_abbreviation_inside_a_question_is_not_split(self):
        # From the Copilot pilot: "vs." used to cut the sentence, leaving the match as just "use)?".
        text = "Done.\n\nWant a next version with utilization and cost per unit (to split trend into price vs. use)?"
        label, matched = classify(text, True, False)
        self.assertEqual(label, "offer")
        self.assertTrue(matched.startswith("Want a next version"), matched)

    def test_inline_code_words_are_kept_in_the_matched_sentence(self):
        label, matched = classify("Done.\n\nWant me to add a `Request access` box so people don't have to ask?", True, False)
        self.assertEqual(label, "offer")
        self.assertIn("Request access", matched)

    def test_question_mark_inside_inline_code_is_still_ignored(self):
        self.assertEqual(classify("Run `SELECT * FROM t WHERE a = ?` to check.", True, False)[0], "advance")

    def test_quoted_words_without_a_question_mark_stay_in_the_matched_sentence(self):
        label, matched = classify('Done.\n\nWant me to add a "Request access" box so people can reset?', True, False)
        self.assertEqual(label, "offer")
        self.assertIn("Request access", matched)

    def test_replies_are_fixed_strings(self):
        self.assertEqual(sd.REPLIES["permission"], "Yes, go ahead.")
        self.assertEqual(sd.REPLIES["question"], "Use your best judgment.")


if __name__ == "__main__":
    unittest.main()
