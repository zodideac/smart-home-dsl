"""End-to-end tests through ALL 5 stages (text -> ANTLR -> AST -> semantics).

Skipped automatically until you run `python parserAnalyzer/run.py gen`
(needs the antlr4 runtime and the generated CompiledFiles/).
Expected values are hand-derived: 30C = 86F, 80F = 26.67C, 10m = 600s.
"""
import unittest

from _paths import ANTLR_READY

if ANTLR_READY:
    from controller.getResponseForUser import get_response_for_user
    from module.Database import Database
    from module.utilFunction import Environment

NEED_ANTLR = "ANTLR files not generated: run `python parserAnalyzer/run.py gen` first"
RULE_HOT = "when kitchen temp > 80F then set kitchen fan to on"


@unittest.skipUnless(ANTLR_READY, NEED_ANTLR)
class PipelineCase(unittest.TestCase):
    def setUp(self):
        self.env = Environment(Database(None))

    def say(self, text):
        return get_response_for_user(text, self.env)

    def setup_kitchen(self):
        for line in ("define sensor temp in kitchen as 20C",
                     "define actuator fan, alarm in kitchen as off"):
            self.assertTrue(self.say(line)["ok"], line)


class ValidSentenceTests(PipelineCase):
    def test_declare_sensor_actuator_list_and_time(self):
        self.assertEqual(self.say("define sensor temp in kitchen as 20C")["declared"],
                         ["kitchen.temp"])
        self.assertEqual(self.say("define sensor timer in kitchen as 10m")["declared"],
                         ["kitchen.timer"])
        self.assertEqual(self.say("define actuator fan, alarm in kitchen as off")["declared"],
                         ["kitchen.fan", "kitchen.alarm"])
        self.assertEqual(self.say("what is kitchen timer?")["value"], "600s")

    def test_three_item_id_list_exercises_the_recursive_rule(self):
        reply = self.say("define actuator a, b, c in hall as off")
        self.assertEqual(reply["declared"], ["hall.a", "hall.b", "hall.c"])

    def test_set_and_both_simulate_forms(self):
        self.setup_kitchen()
        self.assertTrue(self.say("set kitchen fan to on")["ok"])
        self.assertEqual(self.say("what is kitchen fan?")["value"], "on")
        self.say("simulate kitchen temp as 30C")
        self.assertEqual(self.say("what is kitchen temp?")["value"], "30C")
        self.say("simulate kitchen temp as 25C + 5C")
        self.assertEqual(self.say("what is kitchen temp?")["value"], "30C")

    def test_as_and_to_are_interchangeable(self):
        self.setup_kitchen()
        self.say("set kitchen fan as on")
        self.assertEqual(self.say("what is kitchen fan?")["value"], "on")

    def test_arithmetic_is_left_associative(self):
        self.setup_kitchen()
        self.say("simulate kitchen temp as 30C - 5C - 5C")   # (30-5)-5 = 20
        self.assertEqual(self.say("what is kitchen temp?")["value"], "20C")

    def test_queries(self):
        self.setup_kitchen()
        self.say("simulate kitchen temp as 30C")
        self.assertEqual(self.say("what is kitchen temp in fahrenheit?")["value"], "86F")
        status = self.say("what is status of kitchen?")
        self.assertEqual([d["name"] for d in status["devices"]], ["temp", "fan", "alarm"])
        self.assertTrue(self.say("what is status of kitchen")["ok"])   # '?' optional

    def test_show_commands(self):
        self.setup_kitchen()
        self.say(RULE_HOT)
        self.assertEqual(len(self.say("show devices")["devices"]), 3)
        self.assertEqual(self.say("show rules")["rules"], [RULE_HOT])
        self.assertEqual(len(self.say("show symbol table")["symbols"]), 3)

    def test_input_is_case_insensitive_and_trimmed(self):
        reply = self.say("  DEFINE Sensor TEMP in Kitchen AS 20c  ")
        self.assertEqual(reply["declared"], ["kitchen.temp"])

    def test_full_demo_story(self):
        self.setup_kitchen()
        self.say(RULE_HOT)
        self.say("when kitchen temp >= 30C then set kitchen alarm to on")
        reply = self.say("simulate kitchen temp as 30C")          # 86F > 80F and 30 >= 30
        self.assertEqual(len(reply["triggered"]), 2)
        self.assertEqual(self.say("what is kitchen fan?")["value"], "on")
        self.assertEqual(self.say("what is kitchen alarm?")["value"], "on")


class RejectedInputTests(PipelineCase):
    def test_stage3_syntax_error_returns_the_safe_fallback(self):
        reply = self.say("hello domus please turn on the fan")
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["stage"], "syntax")
        self.assertIn("didn't understand", reply["message"])

    def test_more_syntax_errors(self):
        for bad in ("", "   ", "define sensor temp kitchen as 20C",   # missing 'in'
                    "set kitchen fan",                                 # missing value
                    "show everything",
                    "define sensor temp in kitchen as 20X",            # bad unit
                    "set kitchen fan to on!",                          # stray character
                    "define sensor in in kitchen as 20C",              # keyword as device name
                    "when kitchen temp > 80F then simulate kitchen temp to 1C"):  # rule actions are `set` only
            reply = self.say(bad)
            self.assertEqual((reply["ok"], reply["stage"]), (False, "syntax"), bad)

    def test_stage5_static_type_error_in_rule(self):
        self.setup_kitchen()
        reply = self.say("when kitchen temp > 20C + 5m then set kitchen fan to on")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Type Error"))
        self.assertEqual(self.say("show rules")["rules"], [])

    def test_stage5_bool_into_temp_sensor(self):
        self.setup_kitchen()
        reply = self.say("simulate kitchen temp as on")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Type Error"))

    def test_stage5_mutability_error(self):
        self.setup_kitchen()
        reply = self.say("set kitchen temp to 100C")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Mutability Error"))
        self.assertEqual(self.say("what is kitchen temp?")["value"], "20C")

    def test_stage5_scope_error(self):
        self.setup_kitchen()
        reply = self.say("set bedroom ac to on")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Scope Error"))


if __name__ == "__main__":
    unittest.main()


class RuleManagementTests(PipelineCase):
    def test_duplicate_rule_is_rejected(self):
        self.setup_kitchen()
        self.assertTrue(self.say(RULE_HOT)["ok"])
        r = self.say(RULE_HOT)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error_type"], "Rule Error")
        self.assertEqual(len(self.env.rules), 1)

    def test_delete_rule_removes_it_and_stops_firing(self):
        self.setup_kitchen()
        self.say(RULE_HOT)
        r = self.say("delete rule 1")
        self.assertTrue(r["ok"])
        self.assertEqual(self.env.rules, [])
        self.say("simulate kitchen temp as 40C")
        self.assertEqual(self.say("what is kitchen fan")["value"], "off")

    def test_delete_renumbers_remaining_rules(self):
        self.setup_kitchen()
        self.say(RULE_HOT)
        self.say("when kitchen temp > 90F then set kitchen alarm to on")
        self.say("delete rule 1")
        self.assertEqual(len(self.env.rules), 1)
        self.assertIn("alarm", self.env.rules[0].text)

    def test_delete_unknown_rule_is_rejected(self):
        for line in ("delete rule 1", "delete rule 0"):
            r = self.say(line)
            self.assertFalse(r["ok"])
            self.assertEqual(r["error_type"], "Rule Error")


class SyntaxErrorDetailTests(PipelineCase):
    def test_reports_position_offending_text_and_expectation(self):
        r = self.say("show everything")
        self.assertEqual((r["line"], r["column"], r["offending"]), (1, 6, "everything"))
        self.assertIn("'devices'", r["expected"])
        self.assertIn("column 6", r["explanation"])
        self.assertEqual(r["input"], "show everything")

    def test_missing_token_and_early_end(self):
        r = self.say("set kitchen fan")
        self.assertIsNone(r["offending"])
        self.assertEqual(r["expected"], ["'as'", "'to'"])
        self.assertIn("ended too early", r["explanation"])

    def test_stray_character_is_a_lexer_error(self):
        r = self.say("set kitchen fan to on!")
        self.assertEqual(r["offending"], "!")
        self.assertIn("unrecognised character", r["explanation"])

    def test_hint_for_space_before_unit(self):
        self.assertIn("no space", self.say("define sensor x in room1 as 20 C")["hint"])

    def test_hint_for_bad_unit(self):
        self.assertIn("C or F", self.say("define sensor t in k as 20X")["hint"])

    def test_hint_for_reserved_word_as_name(self):
        self.assertIn("reserved word", self.say("define sensor set in k as 1C")["hint"])

    def test_no_misleading_reserved_word_hint_in_expressions(self):
        self.assertIsNone(self.say("when kitchen temp > then set a b to on")["hint"])

    def test_empty_input(self):
        r = self.say("")
        self.assertEqual(r["explanation"].split()[0:2], ["nothing", "was"])
