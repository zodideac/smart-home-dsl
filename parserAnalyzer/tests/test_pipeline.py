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


class AutomationPriorityTests(PipelineCase):
    def test_manual_fan_commands_follow_the_active_rule_including_at_30c(self):
        self.setup_kitchen()
        for rule in ("when kitchen temp <= 30C then set kitchen fan to off",
                     "when kitchen temp > 30C then set kitchen fan to on"):
            self.assertTrue(self.say(rule)["ok"])
        for temp, status, blocked, index in [(20, "off", "turn on the fan", 1),
                                             (31, "on", "turn off the fan", 2),
                                             (30, "off", "set kitchen fan to on", 1)]:
            with self.subTest(temp=temp):
                if temp != 20:
                    self.assertEqual(len(self.say(f"simulate kitchen temp to {temp}C")["triggered"]), 1)
                before = self.env.history
                reply = self.say(blocked)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["stage"], "semantic")
                self.assertEqual(reply["debug"]["coaching"], "automation_conflict")
                self.assertIn(f"Rule {index} requires {status}", reply["message"])
                self.assertIn(f"Kitchen Temp is {temp}C", reply["message"])
                self.assertIs(self.env.history, before)
                self.assertEqual(self.say("what is kitchen fan")["value"], status)
                self.assertTrue(self.say("set kitchen fan to " + status)["ok"])


class TemperatureRangeTests(PipelineCase):
    def test_inclusive_boundaries(self):
        self.assertTrue(self.say("define sensor temp in kitchen as -30C")["ok"])
        for reading, expected in [("60C", "60C"), ("-22F", "-30C"), ("140F", "60C"),
                                  ("-30C", "-30C"), ("50C + 10C", "60C")]:
            with self.subTest(reading=reading):
                self.assertEqual(self.say("simulate kitchen temp to " + reading)["value"], expected)

    def test_out_of_range_commands_are_semantic_errors_without_a_commit(self):
        self.setup_kitchen()
        self.assertTrue(self.say("define actuator ac in kitchen as 20C")["ok"])
        before = self.env.history
        for command in ("define sensor extra in kitchen as 100C",
                        "add sensor outdoor in garden at -31C",
                        "simulate kitchen temp to -30.01C",
                        "simulate kitchen temp to 60.01C",
                        "make kitchen temp 141F",
                        "set kitchen ac to -22.01F",
                        "set kitchen ac to 40C + 30C",
                        "when kitchen temp > 140.01F then set kitchen fan to on",
                        "when kitchen temp < 10C - 41C then set kitchen fan to off",
                        "when kitchen temp > 40C then set kitchen ac to 61C",
                        "when kitchen temp > 40C then set kitchen ac to kitchen temp + 70C"):
            with self.subTest(command=command):
                reply = self.say(command)
                self.assertEqual(reply.get("stage"), "semantic", reply)
                self.assertEqual(reply["error_type"], "Temperature Range Error")
                self.assertIn("-30°C", reply["message"])
                self.assertIn("140°F", reply["message"])
                self.assertIs(self.env.history, before)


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



# =====================================================================================
# TASK B ADDITIONS (names, normalizer, coaching, casual English, Inspector metadata).
# Everything above this line is the untouched v1 baseline (15 tests).
# Classes deriving from unittest.TestCase directly need NO ANTLR and always run.
# =====================================================================================
from controller.getResponseForUser import (DEBUG_KEYS, coaching_reply, describe_ast,  # noqa: E402
                                           friendly_error, get_response_for_user as _grfu,
                                           semantic_error_reply, vocabulary_from_env)
from controller.normalizer import (Coaching, Vocabulary, canonical_name, display_name,  # noqa: E402
                                   is_valid_name, normalize, to_dsl_name)
from module.ASTUtils import (BinExpr, BoolLit, DeclareOp, DeleteRuleOp, DeviceRef,  # noqa: E402
                             MutateOp, QueryOp, RuleOp, UnitLit)
from module.Database import Database  # noqa: E402,F811
from module.utilFunction import DomusError, Environment  # noqa: E402,F811


class TaskBCase(PipelineCase):
    """Needs ANTLR (inherits the skip). Adds a second ready-made house."""

    def setup_living_room(self):
        for line in ("add sensor temp in living room at 20C",
                     "add fan, alarm in living room"):
            self.assertTrue(self.say(line)["ok"], line)


# ------------------------------------------------------------ Names - Forms (pure)
class CanonicalNameTests(unittest.TestCase):
    def test_spaces_and_underscores_are_equivalent(self):
        self.assertEqual(canonical_name("living room"), "living_room")
        self.assertEqual(canonical_name("living_room"), "living_room")
        self.assertEqual(canonical_name("living   room"), "living_room")
        self.assertEqual(canonical_name("living__room"), "living_room")

    def test_case_is_ignored_and_edges_are_trimmed(self):
        self.assertEqual(canonical_name("  Living Room "), "living_room")

    def test_hyphens_count_as_separators(self):
        self.assertEqual(canonical_name("front-door"), "front_door")

    def test_surrounding_quotes_are_removed(self):
        self.assertEqual(canonical_name('"living room"'), "living_room")


class ValidityTests(unittest.TestCase):
    def test_valid_and_invalid_names(self):
        for ok in ("kitchen", "living_room", "_x", "fan2"):
            self.assertTrue(is_valid_name(ok), ok)
        for bad in ("", "2nd_floor", "kitchen!", "a.b"):
            self.assertFalse(is_valid_name(bad), bad)


class DslFormTests(unittest.TestCase):
    def test_plain_ids_stay_plain(self):
        self.assertEqual(to_dsl_name("kitchen"), "kitchen")

    def test_multi_word_names_are_quoted_with_spaces(self):
        self.assertEqual(to_dsl_name("living_room"), '"living room"')

    def test_underscore_edges_stay_plain_ids_because_quoted_names_must_start_with_a_letter(self):
        self.assertEqual(to_dsl_name("_x_y"), "_x_y")
        self.assertEqual(to_dsl_name("x_"), "x_")

    def test_every_reserved_word_is_quoted(self):
        for word in ("define", "set", "simulate", "when", "then", "in", "as", "to",
                     "what", "is", "of", "show", "on", "off", "true", "false"):
            self.assertEqual(to_dsl_name(word), '"%s"' % word, word)

    def test_contextual_words_stay_plain(self):
        for word in ("status", "table", "sensor", "rules", "celsius"):
            self.assertEqual(to_dsl_name(word), word, word)


class DisplayTests(unittest.TestCase):
    def test_display_name_is_title_cased_words(self):
        self.assertEqual(display_name("living_room"), "Living Room")
        self.assertEqual(display_name("temp"), "Temp")



# ------------------------------------------------------------ normalizer (pure)
HOUSE = Vocabulary.of({
    "living_room": {"temp": ("sensor", "temp"), "fan": "actuator",
                    "alarm": "actuator", "status_light": "actuator"},
    "kitchen": {"temp": ("sensor", "temp"), "timer": ("sensor", "time"),
                "fan": "actuator", "alarm": "actuator"},
    "bedroom": {"ac": "actuator"},
})
EMPTY = Vocabulary.of({})


class NormalizerCase(unittest.TestCase):
    def ok(self, text, expected, vocab=HOUSE):
        result = normalize(text, vocab)
        self.assertIsNone(result.coaching, "%r -> %r" % (text, result.coaching))
        self.assertEqual(result.canonical, expected, text)
        return result

    def coached(self, text, kind, vocab=HOUSE):
        result = normalize(text, vocab)
        self.assertIsNone(result.canonical, text)
        self.assertIsNotNone(result.coaching, text)
        self.assertEqual(result.coaching.kind, kind, text)
        return result.coaching


class DeclareTests(NormalizerCase):
    def test_sensor_with_multi_word_room_and_value(self):
        self.ok("add sensor temp in living room at 20C",
                'define sensor temp in "living room" as 20c')

    def test_bare_add_is_an_actuator_that_starts_off(self):
        self.ok("add fan, alarm in living room",
                'define actuator fan, alarm in "living room" as off')

    def test_spoken_units_and_degree_signs(self):
        self.ok("add sensor timer in kitchen at 10 minutes",
                "define sensor timer in kitchen as 10m")
        self.ok("add sensor temp in kitchen at 80 °F",
                "define sensor temp in kitchen as 80f")

    def test_and_works_like_a_comma_between_names(self):
        self.ok("add fan and alarm in kitchen", "define actuator fan, alarm in kitchen as off")

    def test_explicit_initial_state(self):
        self.ok("add heater in kitchen as on", "define actuator heater in kitchen as on")

    def test_multi_word_device_names_are_quoted(self):
        self.ok("add actuator status light in kitchen",
                'define actuator "status light" in kitchen as off')

    def test_reserved_words_become_legal_names_by_quoting(self):
        self.ok("add actuator on in kitchen", 'define actuator "on" in kitchen as off')

    def test_sensor_without_a_value_is_coached_with_a_runnable_example(self):
        c = self.coached("add sensor temp in kitchen", "incomplete")
        self.assertEqual(c.suggestions, ("add sensor temp in kitchen at 20C",))

    def test_missing_room_is_coached(self):
        self.coached("add fan", "incomplete")

    def test_names_must_start_with_a_letter(self):
        self.coached("add fan in 2nd floor", "bad_name")


class MutateTests(NormalizerCase):
    def test_turn_on_and_off_in_both_word_orders(self):
        self.ok("turn on living room fan", 'set "living room" fan to on')
        self.ok("switch off kitchen alarm", "set kitchen alarm to off")
        self.ok("turn kitchen fan on", "set kitchen fan to on")

    def test_make_and_change_route_by_declared_kind(self):
        self.ok("make kitchen temp 25C + 5C", "simulate kitchen temp as 25c + 5c")
        self.ok("change kitchen temp to 30C", "simulate kitchen temp as 30c")
        self.ok("change kitchen fan to on", "set kitchen fan to on")

    def test_explicit_verbs_keep_their_meaning(self):
        self.ok("set living room fan to on", 'set "living room" fan to on')
        self.ok("simulate living room temp as 30 C", 'simulate "living room" temp as 30c')

    def test_politeness_and_articles_are_ignored(self):
        self.ok("please turn on the kitchen fan", "set kitchen fan to on")
        self.ok("TURN ON Kitchen FAN!!", "set kitchen fan to on")

    def test_turning_on_a_sensor_stays_a_set_so_the_semantic_layer_can_explain(self):
        self.ok("turn on living room temp", 'set "living room" temp to on')

    def test_room_can_be_omitted_when_the_device_is_unique(self):
        self.ok("turn on ac", "set bedroom ac to on")

    def test_ambiguous_device_offers_each_room(self):
        c = self.coached("turn on fan", "ambiguous")
        self.assertEqual(c.suggestions, ("turn on living room fan", "turn on kitchen fan"))

    def test_value_is_required(self):
        self.coached("set kitchen fan", "incomplete")


class ScopeCoachingTests(NormalizerCase):
    def test_misspelled_room_gets_did_you_mean(self):
        c = self.coached("turn on bedrom ac", "unknown_room")
        self.assertIn("bedrom", c.message)
        self.assertIn("bedroom", c.message)
        self.assertEqual(c.suggestions, ("turn on bedroom ac",))

    def test_scope_coaching_carries_the_engine_style_technical_message(self):
        self.assertEqual(self.coached("turn on bedrom ac", "unknown_room").technical,
                         "Room 'bedrom' is not declared.")
        self.assertEqual(self.coached("turn on kitchen oven", "unknown_device").technical,
                         "Device 'oven' is not declared in room 'kitchen'.")

    def test_misspelled_device_gets_did_you_mean(self):
        c = self.coached("turn on kitchen fam", "unknown_device")
        self.assertEqual(c.suggestions, ("turn on kitchen fan",))

    def test_unknown_device_lists_what_the_room_has(self):
        c = self.coached("turn on kitchen oven", "unknown_device")
        self.assertIn("oven", c.message)
        for have in ("temp", "timer", "fan", "alarm"):
            self.assertIn(have, c.message)
        self.assertEqual(c.suggestions, ())

    def test_empty_house_points_at_adding_a_room(self):
        c = self.coached("turn on kitchen fan", "empty_house", vocab=EMPTY)
        self.assertEqual(c.suggestions[0], "add sensor temp in kitchen at 20C")


class RuleTests(NormalizerCase):
    def test_if_then_casual(self):
        self.ok("if kitchen temp > 80F turn on kitchen fan",
                "when kitchen temp > 80f then set kitchen fan to on")

    def test_whenever_with_multi_word_names_and_set(self):
        self.ok("whenever living room temp >= 28C set living room alarm to on",
                'when "living room" temp >= 28c then set "living room" alarm to on')

    def test_spoken_comparators_and_comma(self):
        self.ok("if living room temp is above 80F, turn on living room fan",
                'when "living room" temp > 80f then set "living room" fan to on')
        self.ok("if kitchen temp at least 30C turn on kitchen alarm",
                "when kitchen temp >= 30c then set kitchen alarm to on")

    def test_is_means_equals_in_a_condition(self):
        self.ok("if kitchen fan is on turn on kitchen alarm",
                "when kitchen fan == on then set kitchen alarm to on")

    def test_explicit_then_and_mixed_units_pass_through_for_the_type_checker(self):
        self.ok("when kitchen temp > 20C + 5m then turn on kitchen fan",
                "when kitchen temp > 20c + 5m then set kitchen fan to on")

    def test_rule_without_an_action_is_coached(self):
        self.coached("if kitchen temp > 80F", "incomplete")

    def test_rule_actions_cannot_simulate(self):
        self.coached("when kitchen temp > 80F then simulate kitchen temp to 1C", "rule_action")

    def test_unknown_device_inside_a_condition(self):
        c = self.coached("if kitchen humidity > 50C turn on kitchen fan", "unknown_device")
        self.assertIn("humidity", c.message)

    def test_number_without_a_unit_is_explained(self):
        self.coached("if kitchen temp > 80 turn on kitchen fan", "missing_unit")


class QueryAndShowTests(NormalizerCase):
    def test_room_status(self):
        self.ok("check kitchen", "what is status of kitchen")
        self.ok("check living room", 'what is status of "living room"')

    def test_device_value_with_unit(self):
        self.ok("how hot is kitchen temp in fahrenheit?",
                "what is kitchen temp in fahrenheit")
        self.ok("how long is kitchen timer in minutes", "what is kitchen timer in minutes")

    def test_unquoted_multi_word_and_contractions(self):
        self.ok("what is living room temp", 'what is "living room" temp')
        self.ok("what's the kitchen fan", "what is kitchen fan")

    def test_show_synonyms(self):
        self.ok("list devices", "show devices")
        self.ok("view rules", "show rules")
        self.ok("show house", "show symbol table")
        self.ok("show my automations", "show rules")

    def test_show_falls_back_to_a_query_for_a_real_target(self):
        self.ok("show kitchen", "what is status of kitchen")

    def test_misspelled_room_in_a_check(self):
        c = self.coached("check kitchn", "unknown_room")
        self.assertEqual(c.suggestions, ("check kitchen",))

    def test_unknown_target(self):
        self.coached("show unicorns", "unknown_room")
        self.coached("show everything", "unknown_room")      # v1 baseline rejects this too


class NotUnderstoodTests(NormalizerCase):
    def test_verb_typo_offers_the_corrected_sentence(self):
        c = self.coached("trun on kitchen fan", "typo_verb")
        self.assertEqual(c.suggestions, ("turn on kitchen fan",))

    def test_gibberish_gets_examples_built_from_the_real_house(self):
        c = self.coached("hello domus bake me a pizza", "not_understood")
        self.assertEqual(c.suggestions, (
            "turn on living room fan", "check living room",
            "if living room temp > 80F turn on living room fan"))

    def test_gibberish_in_an_empty_house_suggests_getting_started(self):
        c = self.coached("hello domus bake me a pizza", "not_understood", vocab=EMPTY)
        self.assertEqual(c.suggestions[0], "add sensor temp in kitchen at 20C")

    def test_empty_and_lonely_literals(self):
        self.coached("", "not_understood")
        self.coached("   ", "not_understood")
        self.coached("20C", "not_understood")


class ResultMetadataTests(NormalizerCase):
    def test_pattern_names_feed_the_inspector(self):
        self.assertEqual(self.ok("add fan in kitchen", "define actuator fan in kitchen as off").pattern, "add")
        self.assertEqual(self.ok("turn on kitchen fan", "set kitchen fan to on").pattern, "mutate")
        self.assertEqual(self.ok("if kitchen temp > 1C turn on kitchen fan",
                                 "when kitchen temp > 1c then set kitchen fan to on").pattern, "rule")
        self.assertEqual(self.ok("check kitchen", "what is status of kitchen").pattern, "query")
        self.assertEqual(self.ok("list devices", "show devices").pattern, "show")

    def test_normalizing_never_changes_the_vocabulary(self):
        before = {r: dict(d) for r, d in HOUSE.table.items()}
        normalize("turn on bedrom ac", HOUSE)
        self.assertEqual({r: dict(d) for r, d in HOUSE.table.items()}, before)



# ---------------------- status leads + action-verb device names (pure, polish round)
# "status of <room>" after check / what's / whats / tell me, and devices literally named
# like an action verb ("switch") inside a then-less rule. Expected strings are hand-written.
STATUS_HOUSE = Vocabulary.of({
    "kitchen": {"temp": ("sensor", "temp"), "switch": "actuator", "fan": "actuator",
                "status": "actuator"},
    "living_room": {"switch": "actuator", "fan": "actuator"},
})
DEN_HOUSE = Vocabulary.of({"den": {"switch": "actuator", "fan": "actuator"},
                           "kitchen": {"temp": ("sensor", "temp"), "fan": "actuator"}})


class StatusLeadTests(NormalizerCase):
    def test_status_of_a_room_after_every_lead_word(self):
        for text in ("check status of kitchen", "what's status of kitchen?",
                     "whats status of kitchen", "tell me status of kitchen",
                     "check the status of kitchen", "what's the status of kitchen"):
            self.ok(text, "what is status of kitchen", STATUS_HOUSE)

    def test_status_of_a_multi_word_room(self):
        self.ok("check the status of living room", 'what is status of "living room"', STATUS_HOUSE)

    def test_a_device_literally_named_status_still_works(self):
        self.ok("check kitchen status", "what is kitchen status", STATUS_HOUSE)
        self.ok("check status", "what is kitchen status", STATUS_HOUSE)          # unique device
        self.ok("what's kitchen status in celsius", "what is kitchen status in celsius", STATUS_HOUSE)

    def test_older_leads_are_untouched(self):
        self.ok("what is status of status", "what is kitchen status", STATUS_HOUSE)
        self.ok("what is status of kitchen", "what is status of kitchen", STATUS_HOUSE)
        self.ok("tell me about kitchen", "what is status of kitchen", STATUS_HOUSE)
        self.ok("status of kitchen", "what is status of kitchen", STATUS_HOUSE)
        self.ok("check kitchen", "what is status of kitchen", STATUS_HOUSE)

    def test_status_of_without_a_room_is_coached_not_misread(self):
        self.coached("check status of", "incomplete", STATUS_HOUSE)

    def test_status_of_a_misspelled_room_still_gets_did_you_mean(self):
        c = self.coached("check status of kitchn", "unknown_room", STATUS_HOUSE)
        self.assertEqual(c.suggestions, ("check status of kitchen",))


class ActionVerbNamedDeviceTests(NormalizerCase):
    """A device called `switch` must not be mistaken for the rule's action verb."""
    EXPECTED = "when kitchen switch == on then set kitchen fan to on"

    def test_switch_with_a_comparison(self):
        self.ok("if kitchen switch == on turn on kitchen fan", self.EXPECTED, STATUS_HOUSE)

    def test_switch_with_a_comparison_and_the_other_turn_word_order(self):
        self.ok("if kitchen switch == on turn kitchen fan on", self.EXPECTED, STATUS_HOUSE)

    def test_bare_switch_as_a_boolean_condition(self):
        self.ok("if kitchen switch turn on kitchen fan",
                "when kitchen switch then set kitchen fan to on", STATUS_HOUSE)

    def test_spoken_comparator_after_the_device(self):
        self.ok("if kitchen switch is on turn on kitchen fan", self.EXPECTED, STATUS_HOUSE)

    def test_action_target_named_switch_still_splits_at_the_real_verb(self):
        self.ok("if kitchen temp > 80F turn on living room switch",
                'when kitchen temp > 80f then set "living room" switch to on', STATUS_HOUSE)

    def test_switch_in_both_the_condition_and_the_action(self):
        self.ok("if kitchen switch == on turn on living room switch",
                'when kitchen switch == on then set "living room" switch to on', STATUS_HOUSE)

    def test_switch_is_still_a_real_action_verb_when_it_is_the_action(self):
        self.ok("if kitchen temp > 80F switch on kitchen fan",
                "when kitchen temp > 80f then set kitchen fan to on", STATUS_HOUSE)
        self.ok("if kitchen temp > 80F then switch on kitchen fan",
                "when kitchen temp > 80f then set kitchen fan to on", STATUS_HOUSE)

    def test_the_first_valid_verb_wins_when_the_target_is_a_room_less_switch(self):
        # `switch` exists only in the den, so "turn on switch" is a valid, room-less target.
        # Both `turn` and the trailing `switch` look like action verbs and neither is part of a
        # comparison or a declared pair: the rule must still split at the FIRST one (`turn`).
        expected = "when kitchen temp > 80f then set den switch to on"
        self.ok("if kitchen temp > 80F turn on switch", expected, DEN_HOUSE)
        self.ok("if kitchen temp > 80F turn switch on", expected, DEN_HOUSE)

    def test_comparison_after_a_verb_word_skips_it_even_when_the_room_is_wrong(self):
        # `switch` exists only in the den, so "kitchen switch" is not a declared pair.
        # The `==` after it still marks it as part of the condition: the user is told the
        # kitchen has no switch instead of getting a garbled split at the word "switch".
        c = self.coached("if kitchen switch == on turn on den fan", "unknown_device", DEN_HOUSE)
        self.assertIn("switch", c.message)

    def test_a_rule_without_any_action_verb_is_still_incomplete(self):
        self.coached("if kitchen switch == on", "incomplete", STATUS_HOUSE)
        self.coached("if kitchen switch", "incomplete", STATUS_HOUSE)


# ------------- round 3: `show ... status of <room>` leads + room-less verb-named device on the RHS (pure)
RHS_HOUSE = Vocabulary.of({"den": {"switch": "actuator", "lamp": "actuator"},
                           "kitchen": {"temp": ("sensor", "temp"), "fan": "actuator", "alarm": "actuator"}})


class ShowStatusLeadTests(NormalizerCase):
    def test_status_of_a_room_after_show_view_display(self):
        for text in ("show status of kitchen", "show me status of kitchen", "view status of kitchen",
                     "display status of kitchen", "show the status of kitchen",
                     "show me the status of kitchen", "SHOW STATUS OF KITCHEN?"):
            self.ok(text, "what is status of kitchen", STATUS_HOUSE)

    def test_status_of_a_multi_word_room(self):
        self.ok("show me the status of living room", 'what is status of "living room"', STATUS_HOUSE)
        self.ok("display status of living_room", 'what is status of "living room"', STATUS_HOUSE)

    def test_a_device_literally_named_status_still_works(self):
        self.ok("show kitchen status", "what is kitchen status", STATUS_HOUSE)
        self.ok("show me kitchen status", "what is kitchen status", STATUS_HOUSE)
        self.ok("show status", "what is kitchen status", STATUS_HOUSE)            # unique device
        self.ok("show status of status", "what is kitchen status", STATUS_HOUSE)
        self.ok("view status of status in celsius", "what is kitchen status in celsius", STATUS_HOUSE)

    def test_the_other_show_forms_are_untouched(self):
        self.ok("show devices", "show devices", STATUS_HOUSE)
        self.ok("show house", "show symbol table", STATUS_HOUSE)
        self.ok("show my automations", "show rules", STATUS_HOUSE)
        self.ok("show kitchen", "what is status of kitchen", STATUS_HOUSE)
        self.ok("view kitchen fan", "what is kitchen fan", STATUS_HOUSE)

    def test_status_of_without_a_room_is_incomplete(self):
        self.coached("show status of", "incomplete", STATUS_HOUSE)

    def test_misspelled_room_suggests_the_same_show_form(self):
        c = self.coached("show status of kitchn", "unknown_room", STATUS_HOUSE)
        self.assertEqual(c.suggestions, ("show status of kitchen",))


class RightHandVerbNamedDeviceTests(NormalizerCase):
    """`switch` is a room-less device on the RIGHT of a comparison: it is not the action verb."""
    EXPECTED = "when kitchen fan == den switch then set kitchen alarm to on"

    def test_room_less_switch_after_a_comparison(self):
        self.ok("if kitchen fan == switch turn on kitchen alarm", self.EXPECTED, RHS_HOUSE)

    def test_other_turn_word_order_and_spoken_comparator(self):
        self.ok("if kitchen fan == switch turn kitchen alarm on", self.EXPECTED, RHS_HOUSE)
        self.ok("if kitchen fan is switch turn on kitchen alarm", self.EXPECTED, RHS_HOUSE)

    def test_any_comparison_operator(self):
        self.ok("if kitchen fan != switch turn on kitchen alarm",
                "when kitchen fan != den switch then set kitchen alarm to on", RHS_HOUSE)

    def test_the_real_action_may_itself_start_with_the_word_switch(self):
        self.ok("if kitchen fan == switch switch on kitchen alarm", self.EXPECTED, RHS_HOUSE)

    def test_explicit_then_is_unchanged(self):
        self.ok("if kitchen fan == switch then turn on kitchen alarm", self.EXPECTED, RHS_HOUSE)

    def test_rules_without_a_verb_named_device_are_unchanged(self):
        self.ok("if kitchen fan == on turn on kitchen alarm",
                "when kitchen fan == on then set kitchen alarm to on", RHS_HOUSE)
        self.ok("if kitchen temp > 80F turn on switch",
                "when kitchen temp > 80f then set den switch to on", RHS_HOUSE)

    def test_a_verb_named_device_that_exists_in_several_rooms_is_not_guessed(self):
        # `switch` is in the kitchen AND the living room, so the rule cannot tell which one is
        # meant: it must ask (coaching), never silently pick a room. `then` or a room fixes it.
        self.coached("if kitchen fan == switch turn on kitchen status", "incomplete", STATUS_HOUSE)
        self.coached("if kitchen fan == switch then turn on kitchen status", "ambiguous", STATUS_HOUSE)
        self.ok("if kitchen fan == kitchen switch turn on kitchen status",
                "when kitchen fan == kitchen switch then set kitchen status to on", STATUS_HOUSE)


# ------------------------------------------- friendly coaching + reply builders (pure)
def build_house():
    env = Environment(Database(None))
    for op in (DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")),
               DeclareOp("actuator", ["fan", "alarm"], "kitchen", BoolLit(False)),
               DeclareOp("actuator", ["ac"], "bedroom", BoolLit(False)),
               DeclareOp("sensor", ["temp"], "living_room", UnitLit(20, "C"))):
        op.action(env)
    return env


def failure(env, op):
    try:
        op.action(env)
    except DomusError as err:
        return err
    raise AssertionError("expected the semantic layer to reject this")


class CoachCase(unittest.TestCase):
    def setUp(self):
        self.env = build_house()
        self.vocab = vocabulary_from_env(self.env)

    def coach(self, op):
        return friendly_error(failure(self.env, op), op, self.vocab)


class MutabilityCoachTests(CoachCase):
    def test_set_on_a_sensor_explains_and_offers_a_simulation(self):
        c = self.coach(MutateOp("set", "kitchen", "temp", UnitLit(100, "C")))
        self.assertIn("Kitchen Temp is a read-only sensor", c.message)
        self.assertEqual(c.suggestions, ("make kitchen temp 30C",))

    def test_hint_for_a_time_sensor_uses_a_time_example(self):
        DeclareOp("sensor", ["timer"], "kitchen", UnitLit(10, "M")).action(self.env)
        self.vocab = vocabulary_from_env(self.env)
        c = self.coach(MutateOp("set", "kitchen", "timer", UnitLit(5, "M")))
        self.assertEqual(c.suggestions, ("make kitchen timer 10m",))

    def test_simulate_on_an_actuator_points_at_turn_on(self):
        c = self.coach(MutateOp("simulate", "kitchen", "fan", BoolLit(True)))
        self.assertIn("Kitchen Fan", c.message)
        self.assertEqual(c.suggestions, ("turn on kitchen fan",))

    def test_rule_acting_on_a_sensor(self):
        op = RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(1, "C")),
                    "kitchen", "temp", UnitLit(0, "C"))
        c = self.coach(op)
        self.assertIn("Rules can only control devices", c.message)
        self.assertIn("Kitchen Temp", c.message)


class TypeCoachTests(CoachCase):
    def test_temperature_plus_time_in_a_rule(self):
        op = RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"),
                            BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))),
                    "kitchen", "fan", BoolLit(True))
        self.assertEqual(self.coach(op).message,
                         "Temperature (20C) and time (5m) can't be added together, "
                         "so I didn't save that rule.")

    def test_temperature_plus_time_in_a_command_changes_nothing(self):
        op = MutateOp("simulate", "kitchen", "temp",
                      BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M")))
        self.assertEqual(self.coach(op).message,
                         "Temperature (20C) and time (5m) can't be added together, "
                         "so nothing was changed.")

    def test_subtraction_and_comparison_use_their_own_verbs(self):
        sub = MutateOp("simulate", "kitchen", "temp",
                       BinExpr("-", UnitLit(20, "C"), UnitLit(5, "M")))
        self.assertIn("can't be subtracted", self.coach(sub).message)
        cmp_ = RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(5, "M")),
                      "kitchen", "fan", BoolLit(True))
        self.assertIn("can't be compared", self.coach(cmp_).message)

    def test_wrong_kind_of_value_for_a_sensor(self):
        c = self.coach(MutateOp("simulate", "kitchen", "temp", BoolLit(True)))
        self.assertEqual(c.message, "Kitchen Temp expects a temperature (like 30C), not on.")

    def test_temperature_into_an_on_off_device(self):
        c = self.coach(MutateOp("set", "kitchen", "fan", UnitLit(20, "C")))
        self.assertEqual(c.message, "Kitchen Fan is an on/off device, so it expects on or off, not 20C.")

    def test_rule_condition_that_is_not_a_comparison(self):
        op = RuleOp(DeviceRef("kitchen", "temp"), "kitchen", "fan", BoolLit(True))
        self.assertIn("yes/no condition", self.coach(op).message)

    def test_arithmetic_on_on_off_values(self):
        op = MutateOp("set", "kitchen", "fan", BinExpr("+", BoolLit(True), BoolLit(False)))
        self.assertIn("On/off values can't be added together", self.coach(op).message)


class ScopeCoachTests(CoachCase):
    def test_misspelled_room(self):
        c = self.coach(MutateOp("set", "bedrom", "ac", BoolLit(True)))
        self.assertEqual(c.message, 'I don\'t see a room called "bedrom". Did you mean "bedroom"?')
        self.assertEqual(c.suggestions, ("check bedroom",))

    def test_room_that_is_nowhere_close_offers_to_create_it(self):
        c = self.coach(MutateOp("set", "garage", "door", BoolLit(True)))
        self.assertIn('"garage"', c.message)
        self.assertEqual(c.suggestions, ("add sensor temp in garage at 20C",))

    def test_unknown_device_in_a_known_room(self):
        c = self.coach(MutateOp("set", "kitchen", "oven", BoolLit(True)))
        self.assertIn('nothing called "oven"', c.message)
        self.assertEqual(c.suggestions, ("check kitchen",))

    def test_unknown_device_inside_a_rule_condition(self):
        op = RuleOp(BinExpr(">", DeviceRef("kitchen", "humidity"), UnitLit(1, "C")),
                    "kitchen", "fan", BoolLit(True))
        self.assertIn('nothing called "humidity"', self.coach(op).message)

    def test_unknown_room_in_a_query(self):
        c = self.coach(QueryOp("kitchn"))
        self.assertIn('Did you mean "kitchen"', c.message)

    def test_declaring_into_a_new_room_with_a_bad_reference_blames_the_reference(self):
        op = DeclareOp("sensor", ["x"], "garage", DeviceRef("kitchen", "oven"))
        self.assertIn('nothing called "oven"', self.coach(op).message)

    def test_duplicate_declaration(self):
        c = self.coach(DeclareOp("actuator", ["fan"], "kitchen", BoolLit(False)))
        self.assertEqual(c.message, "Fan already exists in Kitchen.")
        self.assertEqual(c.suggestions, ("turn on kitchen fan",))


class FallbackTests(CoachCase):
    def test_unrecognised_errors_still_get_a_polite_message(self):
        class Strange(DomusError):
            label = "Strange Error"
        c = friendly_error(Strange("boom"), None, self.vocab)
        self.assertEqual(c.message, "Sorry, that didn't work: boom")
        self.assertEqual(c.suggestions, ())


class ReplyBuilderTests(CoachCase):
    def test_vocabulary_is_read_from_the_environment(self):
        info = self.vocab.info("kitchen", "temp")
        self.assertEqual((info.kind, info.dtype), ("sensor", "temp"))
        self.assertTrue(self.vocab.has("bedroom", "ac"))
        self.assertEqual(self.vocab.rooms, ["kitchen", "bedroom", "living_room"])

    def test_semantic_reply_keeps_engine_detail_for_the_inspector(self):
        op = MutateOp("set", "kitchen", "temp", UnitLit(100, "C"))
        err = failure(self.env, op)
        reply = semantic_error_reply(err, op, self.vocab, {"input": "x"})
        self.assertFalse(reply["ok"])
        self.assertEqual((reply["stage"], reply["error_type"]), ("semantic", "Mutability Error"))
        self.assertIn("read-only sensor", reply["message"])
        self.assertEqual(reply["suggestions"], ["make kitchen temp 30C"])
        self.assertEqual(reply["detail"], err.message)
        self.assertEqual(reply["debug"]["technical_message"], err.message)
        self.assertEqual(reply["debug"]["input"], "x")

    def test_scope_style_coaching_counts_as_a_semantic_scope_error(self):
        reply = coaching_reply(Coaching("unknown_room", "nope", ("check kitchen",)), {})
        self.assertEqual((reply["stage"], reply["error_type"]), ("semantic", "Scope Error"))
        self.assertEqual(reply["suggestions"], ["check kitchen"])

    def test_everything_else_counts_as_a_syntax_problem_with_detail_for_old_ui(self):
        reply = coaching_reply(Coaching("not_understood", "hm", ()), {}, parser_detail="line 1")
        self.assertEqual((reply["stage"], reply["error_type"]), ("syntax", "Syntax Error"))
        self.assertEqual(reply["detail"], "line 1")
        self.assertEqual(reply["debug"]["coaching"], "not_understood")



class InspectorSchemaTests(unittest.TestCase):
    """The debug dict is a contract for Task C: fixed keys, readable AST."""

    def test_ast_dump_is_readable_and_hides_execution_results(self):
        op = MutateOp("set", "kitchen", "fan", BoolLit(True))
        self.assertEqual(describe_ast(op),
                         "MutateOp(verb='set', room='kitchen', device='fan', expr=BoolLit(value=True))")
        rule = RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(80, "F")),
                      "kitchen", "fan", BoolLit(True))
        self.assertIn("BinExpr(op='>', left=DeviceRef(room='kitchen', device='temp'), "
                      "right=UnitLit(number=80.0, unit='F'))", describe_ast(rule))
        self.assertNotIn("result", describe_ast(DeclareOp("sensor", ["t"], "k", UnitLit(1, "C"))))

    def test_every_builder_emits_exactly_the_documented_keys(self):
        from controller.getResponseForUser import new_debug
        self.assertEqual(set(new_debug("x")), set(DEBUG_KEYS))
        self.assertEqual(set(coaching_reply(Coaching("not_understood", "m"), new_debug("x"))["debug"]),
                         set(DEBUG_KEYS))
        env = build_house()
        op = MutateOp("set", "kitchen", "temp", UnitLit(1, "C"))
        err = failure(env, op)
        reply = semantic_error_reply(err, op, vocabulary_from_env(env), new_debug("x"))
        self.assertEqual(set(reply["debug"]), set(DEBUG_KEYS))
        self.assertEqual((reply["debug"]["stage"], reply["debug"]["error_source"],
                          reply["debug"]["error_type"]), ("semantic", "engine", "Mutability Error"))

    def test_normalizer_stops_are_labelled_as_such_with_engine_style_text(self):
        from controller.getResponseForUser import new_debug
        n = normalize("turn on bedrom ac", vocabulary_from_env(build_house()))
        reply = coaching_reply(n.coaching, new_debug("turn on bedrom ac"), "line 1: parser text")
        self.assertEqual((reply["stage"], reply["error_type"]), ("semantic", "Scope Error"))
        self.assertEqual(reply["debug"]["error_source"], "normalizer")
        self.assertEqual(reply["debug"]["technical_message"], "Room 'bedrom' is not declared.")
        self.assertEqual(reply["detail"], "Room 'bedrom' is not declared.")


# ------------------------------------------- coaching reads err.fields, not text (pure)
class FieldDrivenCoachingTests(CoachCase):
    def rejected_ops(self):
        """One engine rejection for every reason the coach handles."""
        temp, fan = DeviceRef("kitchen", "temp"), BoolLit(True)
        temp_plus_time = BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))
        return {
            "unknown_room": MutateOp("set", "bedrom", "ac", fan),
            "unknown_device": MutateOp("set", "kitchen", "oven", fan),
            "duplicate": DeclareOp("actuator", ["fan"], "kitchen", fan),
            "label_collision": DeclareOp("sensor", ["room_temp"], "living", UnitLit(20, "C")),
            "read_only": MutateOp("set", "kitchen", "temp", UnitLit(1, "C")),
            "not_sensor": MutateOp("simulate", "kitchen", "fan", fan),
            "mismatch": MutateOp("simulate", "kitchen", "temp", temp_plus_time),
            "bool_math": MutateOp("set", "kitchen", "fan", BinExpr("+", fan, fan)),
            "wrong_value": MutateOp("simulate", "kitchen", "temp", fan),
            "not_boolean": RuleOp(temp, "kitchen", "fan", fan),
            "unit": QueryOp("kitchen", "fan", "fahrenheit"),
        }

    def test_rewording_an_engine_message_does_not_change_the_coaching(self):
        for reason, op in self.rejected_ops().items():
            with self.subTest(reason):
                err = failure(self.env, op)
                self.assertEqual(err.fields["reason"], reason)
                expected = friendly_error(err, op, self.vocab)
                self.assertNotIn(err.message, expected.message)          # not a fallback
                err.message = "reworded"
                self.assertEqual(friendly_error(err, op, self.vocab), expected)

    def test_errors_without_fields_fall_back_to_their_message(self):
        ops = self.rejected_ops()
        for reason, prefix in (("unknown_room", "Sorry, that didn't work: "),
                               ("mismatch", "That doesn't add up: ")):
            with self.subTest(reason):
                err = failure(self.env, ops[reason])
                err.fields = {}
                c = friendly_error(err, ops[reason], self.vocab)
                self.assertEqual((c.message, c.suggestions), (prefix + err.message, ()))

    def test_mutability_without_fields_reads_the_op(self):
        ops = self.rejected_ops()
        rule = RuleOp(BoolLit(True), "kitchen", "temp", UnitLit(1, "C"))
        for op in (ops["read_only"], ops["not_sensor"], rule):
            with self.subTest(op=op):
                err = failure(self.env, op)
                expected = friendly_error(err, op, self.vocab)
                err.fields = {}
                self.assertEqual(friendly_error(err, op, self.vocab), expected)

    def test_a_rule_that_sets_the_wrong_kind_of_value_is_explained(self):
        # The old message regex never matched the engine's wording for rules.
        op = RuleOp(BoolLit(True), "kitchen", "fan", UnitLit(20, "C"))
        self.assertEqual(self.coach(op).message,
                         "Kitchen Fan is an on/off device, so it expects on or off, not 20C.")

    def test_wrong_unit_is_explained_for_every_value_type(self):
        DeclareOp("sensor", ["timer"], "kitchen", UnitLit(10, "M")).action(self.env)
        self.vocab = vocabulary_from_env(self.env)
        for device, unit, expected in (
                ("fan", "fahrenheit", "Kitchen Fan holds an on/off value, so it can't be shown in fahrenheit."),
                ("temp", "minutes", "Kitchen Temp holds a temperature, so it can't be shown in minutes."),
                ("timer", "celsius", "Kitchen Timer holds a time, so it can't be shown in celsius.")):
            c = self.coach(QueryOp("kitchen", device, unit))
            self.assertEqual((c.kind, c.message, c.suggestions), ("type", expected, ()))


# --------------------------------------------------------------- end to end (ANTLR)
# ====================================================== Names - Forms in the grammar
@unittest.skipUnless(ANTLR_READY, NEED_ANTLR)
class NamesFormsTests(TaskBCase):
    def test_quoted_multi_word_names_and_canonical_equivalence(self):
        self.assertEqual(self.say('define sensor temp in "living room" as 20C')["declared"],
                         ["living_room.temp"])
        # three spellings, one room
        for spelling in ('"living room"', "living_room", '"LIVING   Room"'):
            self.assertEqual(self.say("what is %s temp" % spelling)["value"], "20C", spelling)

    def test_quoted_names_work_in_every_slot(self):
        self.say('define sensor temp in "living room" as 20C')
        self.say('define actuator fan in "living room" as off')
        self.assertTrue(self.say('set "living room" fan to on')["ok"])
        self.assertTrue(self.say('simulate "living room" temp as 30C')["ok"])
        self.assertTrue(self.say('when "living room" temp > 80F then set "living room" fan to on')["ok"])
        self.assertTrue(self.say('what is status of "living room"')["ok"])

    def test_contextual_words_are_legal_names(self):
        self.assertEqual(self.say("define sensor status in kitchen as 20C")["declared"], ["kitchen.status"])
        self.assertEqual(self.say("define actuator table, rules in kitchen as off")["declared"],
                         ["kitchen.table", "kitchen.rules"])
        self.assertEqual(self.say("what is kitchen status")["value"], "20C")
        self.assertEqual(len(self.say("show symbol table")["symbols"]), 3)   # keyword still works

    def test_reserved_words_become_names_only_when_quoted(self):
        self.assertEqual(self.say('define actuator "on" in kitchen as off')["declared"], ["kitchen.on"])
        self.assertTrue(self.say('set kitchen "on" to on')["ok"])
        reply = self.say("define actuator on in kitchen as off")
        self.assertEqual((reply["ok"], reply["stage"]), (False, "syntax"))

    def test_names_must_start_with_a_letter(self):
        reply = self.say('define sensor temp in "2nd floor" as 20C')
        self.assertEqual((reply["ok"], reply["stage"]), (False, "syntax"))


# ============================================================== casual English
@unittest.skipUnless(ANTLR_READY, NEED_ANTLR)
class CasualEnglishTests(TaskBCase):
    def test_the_spec_demo_conversation(self):
        self.assertEqual(self.say("add sensor temp in living room at 20C")["declared"],
                         ["living_room.temp"])
        self.assertEqual(self.say("add fan, alarm in living room")["declared"],
                         ["living_room.fan", "living_room.alarm"])
        rule = self.say("if living room temp > 80F turn on living room fan")
        self.assertTrue(rule["ok"])
        self.assertEqual(rule["debug"]["canonical_dsl"],
                         'when "living room" temp > 80f then set "living room" fan to on')
        move = self.say("make living room temp 30C")
        self.assertEqual(len(move["triggered"]), 1)
        self.assertEqual(self.say("turn off living room fan")["error_type"], "Rule Error")
        self.assertEqual(self.say("what is living room fan")["value"], "on")
        self.assertEqual(self.say("how hot is living room temp in fahrenheit?")["value"], "86F")
        self.assertEqual([d["name"] for d in self.say("check living room")["devices"]],
                         ["temp", "fan", "alarm"])

    def test_turning_things_on_and_off(self):
        self.setup_living_room()
        self.say("turn on living room fan")
        self.assertEqual(self.say("what is living room fan")["value"], "on")
        self.say("switch off the living room fan")
        self.assertEqual(self.say("what is living room fan")["value"], "off")

    def test_casual_show_commands(self):
        self.setup_kitchen()
        self.assertEqual(len(self.say("list devices")["devices"]), 3)
        self.assertEqual(self.say("view rules")["rules"], [])
        self.assertEqual(len(self.say("show house")["symbols"]), 3)

    def test_forgiving_punctuation(self):
        self.setup_kitchen()
        self.assertTrue(self.say("set kitchen fan to on!")["ok"])
        self.assertTrue(self.say("PLEASE turn off Kitchen FAN!!")["ok"])

    def test_debug_payload_shows_what_the_normalizer_did(self):
        self.setup_kitchen()
        casual = self.say("turn on kitchen fan")["debug"]
        self.assertEqual((casual["canonical_dsl"], casual["normalized"], casual["pattern"]),
                         ("set kitchen fan to on", True, "mutate"))
        canonical = self.say("set kitchen fan to off")["debug"]
        self.assertEqual((canonical["canonical_dsl"], canonical["normalized"]),
                         ("set kitchen fan to off", False))


# ====================================================== friendly rejections
@unittest.skipUnless(ANTLR_READY, NEED_ANTLR)
class FriendlyRejectionTests(TaskBCase):
    def test_gibberish_gets_the_fallback_with_clickable_suggestions(self):
        self.setup_kitchen()
        reply = self.say("hello domus bake me a pizza")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]),
                         (False, "syntax", "Syntax Error"))
        self.assertIn("didn't understand", reply["message"])
        self.assertEqual(reply["suggestions"], [
            "turn on kitchen fan", "check kitchen", "if kitchen temp > 80F turn on kitchen fan"])

    def test_syntax_problems_stay_syntax_problems(self):
        self.setup_kitchen()
        for bad in ("", "   ",
                    "define sensor temp kitchen as 20C",                       # missing 'in'
                    "set kitchen fan",                                         # missing value
                    "define sensor temp in kitchen as 20X",                    # bad unit
                    "define sensor in in kitchen as 20C",                      # reserved word as name
                    "when kitchen temp > 80F then simulate kitchen temp to 1C"):  # rules only `set`
            reply = self.say(bad)
            self.assertEqual((reply["ok"], reply["stage"]), (False, "syntax"), bad)

    def test_verb_typo_offers_the_corrected_sentence(self):
        self.setup_kitchen()
        reply = self.say("trun on kitchen fan")
        self.assertEqual(reply["suggestions"], ["turn on kitchen fan"])

    def test_temperature_plus_time_in_a_rule_is_explained_and_not_saved(self):
        self.setup_living_room()
        reply = self.say("if living room temp > 20C + 5m turn on living room fan")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Type Error"))
        self.assertEqual(reply["message"], "Temperature (20C) and time (5m) can't be added together, "
                                           "so I didn't save that rule.")
        self.assertEqual(self.say("show rules")["rules"], [])

    def test_canonical_type_error_gets_the_same_friendly_copy(self):
        self.setup_kitchen()
        reply = self.say("when kitchen temp > 20C + 5m then set kitchen fan to on")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Type Error"))
        self.assertIn("can't be added together", reply["message"])
        self.assertIn("Temp", reply["debug"]["technical_message"])      # engine text kept for Inspector

    def test_bool_into_a_temperature_sensor(self):
        self.setup_kitchen()
        reply = self.say("simulate kitchen temp as on")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Type Error"))
        self.assertEqual(reply["message"], "Kitchen Temp expects a temperature (like 30C), not on.")

    def test_turning_on_a_sensor_is_a_helpful_mutability_error(self):
        self.setup_living_room()
        reply = self.say("turn on living room temp")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Mutability Error"))
        self.assertIn("read-only sensor", reply["message"])
        self.assertEqual(reply["suggestions"], ["make living room temp 30C"])
        self.assertEqual(self.say("what is living room temp")["value"], "20C")      # untouched

    def test_canonical_set_on_a_sensor(self):
        self.setup_kitchen()
        reply = self.say("set kitchen temp to 100C")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Mutability Error"))
        self.assertEqual(self.say("what is kitchen temp?")["value"], "20C")

    def test_misspelled_room_gets_did_you_mean(self):
        self.say("add ac in bedroom")
        self.setup_kitchen()
        reply = self.say("turn on bedrom ac")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]),
                         (False, "semantic", "Scope Error"))
        self.assertIn('Did you mean "bedroom"', reply["message"])
        self.assertEqual(reply["suggestions"], ["turn on bedroom ac"])

    def test_canonical_undeclared_room(self):
        self.setup_kitchen()
        reply = self.say("set bedroom ac to on")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Scope Error"))
        self.assertIn('"bedroom"', reply["message"])

    def test_empty_house_points_at_getting_started(self):
        reply = self.say("turn on kitchen fan")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]), (False, "syntax", "Syntax Error"))
        self.assertEqual(reply["suggestions"][0], "add sensor temp in kitchen at 20C")




class WrongUnitQueryEndToEndTests(TaskBCase):
    def test_asking_for_an_on_off_device_in_fahrenheit(self):
        self.setup_kitchen()
        reply = self.say("what is kitchen fan in fahrenheit?")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]),
                         (False, "semantic", "Type Error"))
        self.assertEqual(reply["message"],
                         "Kitchen Fan holds an on/off value, so it can't be shown in fahrenheit.")
        self.assertEqual(reply["suggestions"], [])
        d = reply["debug"]
        self.assertEqual((d["error_source"], d["coaching"]), ("engine", "type"))
        self.assertEqual(d["technical_message"],
                         "kitchen.fan holds Bool and cannot be shown in fahrenheit.")


class AbuseLimitTests(TaskBCase):
    def test_redeclaring_a_sensor_suggests_a_reading_that_works(self):
        self.setup_kitchen()
        reply = self.say("define sensor temp in kitchen as 10C")
        self.assertEqual(reply["suggestions"], ["make kitchen temp 30C"])
        self.assertTrue(self.say(reply["suggestions"][0])["ok"])

    def test_input_over_300_characters_is_rejected_before_parsing(self):
        reply = self.say("show devices" + " " * 289)          # 301 characters
        self.assertEqual((reply["ok"], reply["error_type"], reply["debug"]["coaching"]),
                         (False, "Syntax Error", "too_long"))
        self.assertEqual(len(reply["debug"]["raw_input"]), 300)
        self.assertTrue(self.say("show devices" + " " * 288)["ok"])

    def test_expressions_over_25_nodes_are_rejected(self):
        self.setup_kitchen()
        ok = "simulate kitchen temp as " + " + ".join(["1c"] * 13)       # 25 nodes
        big = "simulate kitchen temp as " + " + ".join(["1c"] * 14)      # 27 nodes
        self.assertTrue(self.say(ok)["ok"])
        for command in (big, big.replace("simulate kitchen temp as", "make kitchen temp")):
            reply = self.say(command)
            self.assertEqual((reply["ok"], reply["debug"]["coaching"]), (False, "too_complex"), command)
        self.assertEqual(self.say("what is kitchen temp")["value"], "13C")

class LabelCollisionEndToEndTests(TaskBCase):
    def test_colliding_room_and_device_splits_are_rejected(self):
        self.setup_living_room()
        reply = self.say("Add room fan inside living")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]),
                         (False, "semantic", "Scope Error"))
        self.assertEqual(reply["message"],
                         "That would also be read as Living Room Fan. Please choose another name.")
        self.assertNotIn("living", self.env.rooms)

    def test_collision_rejects_in_reverse_order_and_is_atomic_for_lists(self):
        self.assertTrue(self.say("Add room fan inside living")["ok"])
        reply = self.say("Add fan, alarm in living room")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Scope Error"))
        self.assertEqual(reply["message"],
                         "That would also be read as Living Room Fan. Please choose another name.")
        self.assertNotIn("living_room", self.env.rooms)

    def test_different_combined_names_are_still_allowed(self):
        self.setup_living_room()
        self.assertTrue(self.say("define actuator room in living as off")["ok"])

class UnreadableValueTests(TaskBCase):
    def test_a_bad_value_is_not_reported_as_a_missing_room(self):
        self.setup_kitchen()
        for command in ("make kitchen temp nanC", "make kitchen temp nC",
                        "set kitchen fan to banana", "if kitchen temp > nanC turn on kitchen fan"):
            reply = self.say(command)
            self.assertEqual(reply["debug"]["coaching"], "bad_value", command)


class IntentionalErrorsAreNotSwallowedTests(TaskBCase):
    """Casual phrasing must still hit the real checks and explain them kindly."""

    def setUp(self):
        super().setUp()
        self.setup_kitchen()
        self.say("add ac in bedroom")

    def snapshot(self):
        return self.say("show devices")["devices"], self.say("show rules")["rules"]

    def test_turn_on_kitchen_temp(self):
        before = self.snapshot()
        reply = self.say("turn on kitchen temp")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]),
                         (False, "semantic", "Mutability Error"))
        self.assertIn("Kitchen Temp is a read-only sensor", reply["message"])
        self.assertEqual(reply["suggestions"], ["make kitchen temp 30C"])
        d = reply["debug"]
        self.assertEqual((d["raw_input"], d["canonical_dsl"], d["normalized"], d["error_source"]),
                         ("turn on kitchen temp", "set kitchen temp to on", True, "engine"))
        self.assertIn("read-only sensor", d["technical_message"])
        self.assertTrue(d["ast_repr"].startswith("MutateOp("))
        self.assertEqual(self.snapshot(), before)

    def test_temperature_plus_time_in_a_casual_rule(self):
        before = self.snapshot()
        reply = self.say("if kitchen temp > 20C + 5m turn on fan")
        self.assertEqual((reply["ok"], reply["error_type"]), (False, "Type Error"))
        self.assertEqual(reply["message"], "Temperature (20C) and time (5m) can't be added together, "
                                           "so I didn't save that rule.")
        d = reply["debug"]
        self.assertEqual(d["technical_message"], "'+' cannot be applied to Temp (20C) and Time (5M).")
        self.assertEqual(d["canonical_dsl"], "when kitchen temp > 20c + 5m then set kitchen fan to on")
        self.assertEqual((d["stage"], d["error_source"]), ("semantic", "engine"))
        self.assertTrue(d["ast_repr"].startswith("RuleOp("))
        self.assertEqual(self.snapshot(), before)

    def test_misspelled_room(self):
        before = self.snapshot()
        reply = self.say("turn on bedrom ac")
        self.assertEqual((reply["ok"], reply["stage"], reply["error_type"]),
                         (False, "semantic", "Scope Error"))
        self.assertIn('Did you mean "bedroom"', reply["message"])
        self.assertEqual(reply["suggestions"], ["turn on bedroom ac"])
        d = reply["debug"]
        self.assertEqual((d["error_source"], d["technical_message"], d["normalized"], d["ast_repr"]),
                         ("normalizer", "Room 'bedrom' is not declared.", False, None))
        self.assertIsNotNone(d["parser_message"])        # why the as-typed text did not parse
        self.assertEqual(self.snapshot(), before)

    def test_following_the_suggestion_then_works(self):
        reply = self.say(self.say("turn on bedrom ac")["suggestions"][0])
        self.assertTrue(reply["ok"])
        self.assertEqual(self.say("what is bedroom ac")["value"], "on")


class NameKeyConsistencyTests(TaskBCase):
    """One room, however it is spelled: grammar, visitor, normalizer and engine agree."""

    def test_every_spelling_lands_on_one_internal_key(self):
        self.assertTrue(self.say('define sensor temp in "Living Room" as 20C')["ok"])     # quoted, mixed case
        self.assertTrue(self.say("define actuator fan in living_room as off")["ok"])      # snake_case
        self.assertTrue(self.say("define actuator light in living__room as off")["ok"])   # double underscore
        self.assertTrue(self.say("add alarm in LIVING   ROOM")["ok"])                     # casual, unquoted
        self.assertTrue(self.say('define actuator vent in "living-room" as off')["ok"])   # hyphen
        self.assertEqual(list(self.env.rooms), ["living_room"])
        self.assertEqual(list(self.env.rooms["living_room"]), ["temp", "fan", "light", "alarm", "vent"])

    def test_every_spelling_reads_and_writes_the_same_device(self):
        self.setup_living_room()
        for spelling in ('"Living Room"', "living_room", '"LIVING   room"', "living__room"):
            self.assertEqual(self.say("what is %s temp" % spelling)["value"], "20C", spelling)
        for casual in ("turn on living room fan", "turn on Living_Room fan",
                       'turn on "living room" fan', "TURN ON LIVING   ROOM FAN"):
            self.say("turn off living room fan")
            self.assertTrue(self.say(casual)["ok"], casual)
            self.assertEqual(self.say("what is living_room fan")["value"], "on", casual)

    def test_normalizer_and_visitor_agree_on_the_key(self):
        self.setup_living_room()
        vocab = vocabulary_from_env(self.env)
        self.assertEqual(vocab.rooms, ["living_room"])
        for text in ("turn on living room fan", "turn on Living_Room fan", 'turn on "living  room" fan'):
            self.assertEqual(normalize(text, vocab).canonical, 'set "living room" fan to on', text)
        op_names = self.say("what is status of living_room")["devices"]
        self.assertEqual([d["name"] for d in op_names], ["temp", "fan", "alarm"])


class InspectorMetadataTests(TaskBCase):
    def test_success_reply(self):
        self.setup_kitchen()
        reply = self.say("  Turn ON Kitchen Fan!  ")
        d = reply["debug"]
        self.assertEqual(set(d), set(DEBUG_KEYS))
        self.assertEqual(d["raw_input"], "  Turn ON Kitchen Fan!  ")           # untouched
        self.assertEqual((d["canonical_dsl"], d["normalized"], d["pattern"], d["stage"]),
                         ("set kitchen fan to on", True, "mutate", "executed"))
        self.assertEqual(d["ast_repr"],
                         "MutateOp(verb='set', room='kitchen', device='fan', expr=BoolLit(value=True))")
        self.assertEqual((d["error_type"], d["technical_message"], d["coaching"]), (None, None, None))

    def test_canonical_input_is_not_marked_as_normalized(self):
        self.setup_kitchen()
        d = self.say("set kitchen fan to off")["debug"]
        self.assertEqual((d["normalized"], d["pattern"], d["parser_message"]), (False, None, None))

    def test_syntax_failure(self):
        d = self.say("hello domus bake me a pizza")["debug"]
        self.assertEqual(set(d), set(DEBUG_KEYS))
        self.assertEqual((d["stage"], d["error_type"], d["error_source"], d["coaching"]),
                         ("syntax", "Syntax Error", "normalizer", "not_understood"))
        self.assertIsNone(d["canonical_dsl"])
        self.assertIsNone(d["ast_repr"])
        self.assertIn("line 1", d["technical_message"])                         # ANTLR's own message

    def test_engine_failure_keeps_the_ast(self):
        self.setup_kitchen()
        d = self.say("set kitchen temp to 100C")["debug"]
        self.assertEqual((d["stage"], d["error_type"], d["error_source"]),
                         ("semantic", "Mutability Error", "engine"))
        self.assertEqual(d["canonical_dsl"], "set kitchen temp to 100c")
        self.assertIn("UnitLit(number=100.0, unit='C')", d["ast_repr"])


# ---------------------- end to end: status leads + action-verb device names (ANTLR)
class StatusAndSwitchEndToEndTests(TaskBCase):
    def setUp(self):
        super().setUp()
        for line in ("define sensor temp in kitchen as 20C", "add switch, fan, status in kitchen",
                     "add switch, fan in living room"):
            self.assertTrue(self.say(line)["ok"], line)

    def names(self, reply):
        return [d["name"] for d in reply["devices"]]

    def test_status_of_a_room_after_every_lead_word(self):
        for text in ("check status of kitchen", "what's status of kitchen?", "whats status of kitchen",
                     "tell me status of kitchen", "check the status of kitchen"):
            reply = self.say(text)
            self.assertTrue(reply["ok"], text)
            self.assertEqual(self.names(reply), ["temp", "switch", "fan", "status"], text)
            self.assertEqual(reply["debug"]["canonical_dsl"], "what is status of kitchen", text)

    def test_status_of_a_multi_word_room(self):
        reply = self.say("check the status of living room")
        self.assertEqual(self.names(reply), ["switch", "fan"])

    def test_a_device_named_status_is_still_reachable(self):
        self.assertEqual(self.say("check kitchen status")["value"], "off")
        self.assertEqual(self.say("check status")["value"], "off")           # the only `status`
        self.say("turn on kitchen status")
        self.assertEqual(self.say("what's kitchen status")["value"], "on")

    def test_what_is_status_of_status_means_the_room_called_status_when_it_exists(self):
        self.assertTrue(self.say("define sensor temp in status as 20C")["ok"])
        self.assertEqual(self.names(self.say("what is status of status")), ["temp"])

    def test_rule_condition_on_a_device_named_switch_with_a_comparison(self):
        for text in ("if kitchen switch == on turn on kitchen fan",
                     "if kitchen switch == on turn kitchen fan on"):
            self.env_reset_rules()
            reply = self.say(text)
            self.assertTrue(reply["ok"], text)
            self.assertEqual(reply["debug"]["canonical_dsl"],
                             "when kitchen switch == on then set kitchen fan to on", text)
            self.say("turn off kitchen fan")
            self.say("turn on kitchen switch")
            self.say("make kitchen temp 25C")                       # a simulate re-evaluates rules
            self.assertEqual(self.say("what is kitchen fan")["value"], "on", text)

    def test_rule_condition_on_a_bare_device_named_switch(self):
        reply = self.say("if kitchen switch turn on kitchen fan")
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["debug"]["canonical_dsl"], "when kitchen switch then set kitchen fan to on")
        self.say("turn on kitchen switch")
        self.say("make kitchen temp 25C")
        self.assertEqual(self.say("what is kitchen fan")["value"], "on")

    def test_rule_acting_on_a_device_named_switch(self):
        reply = self.say("if kitchen temp > 80F turn on living room switch")
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["debug"]["canonical_dsl"],
                         'when kitchen temp > 80f then set "living room" switch to on')
        self.say("make kitchen temp 30C")                           # 86F > 80F
        self.assertEqual(self.say("what is living room switch")["value"], "on")
        self.assertEqual(self.say("what is kitchen switch")["value"], "off")

    def env_reset_rules(self):
        for _ in self.env.rules:
            self.env.run(DeleteRuleOp(1))
        self.say("turn off kitchen switch")      # rules are edge-triggered: start from false


# --------- round 3 end to end: show-status leads + room-less verb-named device on the RHS (ANTLR)
class ShowStatusAndRhsEndToEndTests(TaskBCase):
    def setUp(self):
        super().setUp()
        for line in ("define sensor temp in kitchen as 20C", "add fan, alarm, status in kitchen",
                     "add switch, lamp in den", "add lamp in living room"):
            self.assertTrue(self.say(line)["ok"], line)

    def names(self, reply):
        return [d["name"] for d in reply["devices"]]

    def test_status_of_a_room_after_show_view_display(self):
        for text in ("show status of kitchen", "show me status of kitchen", "view status of kitchen",
                     "display status of kitchen", "show the status of kitchen",
                     "show me the status of kitchen"):
            reply = self.say(text)
            self.assertTrue(reply["ok"], text)
            self.assertEqual(self.names(reply), ["temp", "fan", "alarm", "status"], text)
            self.assertEqual(reply["debug"]["canonical_dsl"], "what is status of kitchen", text)

    def test_status_of_a_multi_word_room(self):
        self.assertEqual(self.names(self.say("show me the status of living room")), ["lamp"])

    def test_a_device_named_status_and_the_other_show_forms_still_work(self):
        self.assertEqual(self.say("show kitchen status")["value"], "off")
        self.assertEqual(self.say("show status")["value"], "off")
        reply = self.say("show status of status")
        self.assertEqual((reply["value"], reply["debug"]["canonical_dsl"]), ("off", "what is kitchen status"))
        self.assertEqual(len(self.say("show devices")["devices"]), 7)
        self.assertEqual(len(self.say("show symbol table")["symbols"]), 7)

    def test_a_room_less_verb_named_device_on_the_right_of_a_comparison(self):
        for text in ("if kitchen fan == switch turn on kitchen alarm",
                     "if kitchen fan == switch turn kitchen alarm on",
                     "if kitchen fan is switch turn on kitchen alarm"):
            for _ in self.env.rules:
                self.env.run(DeleteRuleOp(1))
            for off in ("kitchen fan", "kitchen alarm"):
                self.say("turn off " + off)
            self.say("turn on den switch")                       # register while false (edge-triggered)
            reply = self.say(text)
            self.assertTrue(reply["ok"], text)
            self.assertEqual(reply["debug"]["canonical_dsl"],
                             "when kitchen fan == den switch then set kitchen alarm to on", text)
            self.say("turn off den switch")
            self.say("make kitchen temp 25C")                   # fan off == switch off: false -> true, fires
            self.assertEqual(self.say("what is kitchen alarm")["value"], "on", text)
            self.assertFalse(self.say("turn off kitchen alarm")["ok"])
            self.say("turn on den switch")                       # fan off != switch on -> quiet
            self.assertTrue(self.say("turn off kitchen alarm")["ok"])
            self.say("make kitchen temp 26C")
            self.assertEqual(self.say("what is kitchen alarm")["value"], "off", text)


# ================================================== when ANTLR is NOT generated
@unittest.skipIf(ANTLR_READY, "only meaningful before `run.py gen`")
class MissingAntlrTests(unittest.TestCase):
    def test_chat_never_crashes_and_says_how_to_fix_it(self):
        reply = _grfu("show devices", Environment(Database(None)))
        self.assertEqual((reply["ok"], reply["stage"]), (False, "internal"))
        self.assertIn("run.py gen", reply["detail"])
        self.assertEqual(set(reply["debug"]), set(DEBUG_KEYS))


if __name__ == "__main__":
    unittest.main()
