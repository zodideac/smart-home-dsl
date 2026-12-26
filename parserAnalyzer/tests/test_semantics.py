"""Stage 4/5 tests: build Op nodes directly (no ANTLR needed) and run them.

Every expected value below is a hand-derived literal:
  80F = (80-32)*5/9 = 26.666...C      86F = 30C       140F = 60C
  10m = 600s
"""
import copy
import json
import os
import tempfile
import unittest
from dataclasses import FrozenInstanceError

from _paths import ROOT  # noqa: F401  (puts project root on sys.path)

from module.ASTUtils import (DeleteRuleOp, BinExpr, BoolLit, DeclareOp, DeviceRef, MutateOp,
                             QueryOp, RuleOp, ShowOp, UnitLit, convert_unit)
from module.Database import Database
from module.utilFunction import (UNDO_LIMIT, Device, DomusError, DomusSyntaxError,
                                 DomusTypeError, Environment, TemperatureRangeError,
                                 Err, History, HomeState, MutabilityError, Ok, RuleError,
                                 ScopeError, check_expr, check_scope, compile_rule, eval_expr,
                                 extract_refs, step, type_of, unwrap)


def run(env, op):
    return env.run(op)


def kitchen_env():
    env = Environment(Database(None))
    run(env, DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")))
    run(env, DeclareOp("actuator", ["fan", "alarm"], "kitchen", BoolLit(False)))
    return env


def value(env, room, device, unit=None):
    return run(env, QueryOp(room, device, unit))["value"]


def hot_rule(op=">", limit=None, device="fan"):
    limit = limit or UnitLit(80, "F")
    return RuleOp(BinExpr(op, DeviceRef("kitchen", "temp"), limit),
                  "kitchen", device, BoolLit(True))


RULE_TEXT = "when kitchen temp > 80F then set kitchen fan to on"


class UnitCoercionTests(unittest.TestCase):
    def test_fahrenheit_literal_normalises_to_celsius(self):
        self.assertAlmostEqual(UnitLit(80, "F").normalized, 26.666667, places=5)
        self.assertEqual(UnitLit(32, "F").normalized, 0)

    def test_minutes_normalise_to_seconds(self):
        self.assertEqual(UnitLit(10, "M").normalized, 600)

    def test_literal_dimensions(self):
        self.assertEqual(UnitLit(5, "C").dtype, "temp")
        self.assertEqual(UnitLit(5, "S").dtype, "time")


class DeclareTests(unittest.TestCase):
    def test_id_list_declares_every_device(self):
        env = kitchen_env()
        status = run(env, QueryOp("kitchen"))["devices"]
        self.assertEqual(
            [(d["name"], d["kind"], d["value"]) for d in status],
            [("temp", "sensor", "20C"), ("fan", "actuator", "off"),
             ("alarm", "actuator", "off")])

    def test_time_sensor_is_stored_in_seconds(self):
        env = kitchen_env()
        run(env, DeclareOp("sensor", ["timer"], "kitchen", UnitLit(10, "M")))
        self.assertEqual(value(env, "kitchen", "timer"), "600s")

    def test_redeclaring_a_device_is_rejected(self):
        env = kitchen_env()
        with self.assertRaises(ScopeError):
            run(env, DeclareOp("actuator", ["fan"], "kitchen", BoolLit(True)))
        self.assertEqual(value(env, "kitchen", "fan"), "off")

    def test_duplicate_inside_one_list_declares_nothing(self):
        env = Environment(Database(None))
        with self.assertRaises(ScopeError):
            run(env, DeclareOp("actuator", ["fan", "fan"], "hall", BoolLit(False)))
        with self.assertRaises(ScopeError):
            run(env, QueryOp("hall"))

    def test_initial_value_must_type_check(self):
        env = Environment(Database(None))
        with self.assertRaises(DomusTypeError):
            run(env, DeclareOp("sensor", ["t"], "hall",
                               BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))))


class MutateTests(unittest.TestCase):
    def test_set_changes_an_actuator(self):
        env = kitchen_env()
        run(env, MutateOp("set", "kitchen", "fan", BoolLit(True)))
        self.assertEqual(value(env, "kitchen", "fan"), "on")

    def test_set_on_sensor_is_a_mutability_error(self):
        env = kitchen_env()
        with self.assertRaises(MutabilityError):
            run(env, MutateOp("set", "kitchen", "temp", UnitLit(100, "C")))
        self.assertEqual(value(env, "kitchen", "temp"), "20C")

    def test_simulate_changes_a_sensor(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(value(env, "kitchen", "temp"), "30C")

    def test_simulate_on_actuator_is_rejected(self):  # design call, see spec
        env = kitchen_env()
        with self.assertRaises(MutabilityError):
            run(env, MutateOp("simulate", "kitchen", "fan", BoolLit(True)))
        self.assertEqual(value(env, "kitchen", "fan"), "off")

    def test_addition_and_subtraction(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp",
                          BinExpr("+", UnitLit(25, "C"), UnitLit(5, "C"))))
        self.assertEqual(value(env, "kitchen", "temp"), "30C")
        run(env, MutateOp("simulate", "kitchen", "temp",
                          BinExpr("-", UnitLit(30, "C"), UnitLit(5, "C"))))
        self.assertEqual(value(env, "kitchen", "temp"), "25C")

    def test_fahrenheit_is_coerced_to_celsius_on_store(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(140, "F")))
        self.assertEqual(value(env, "kitchen", "temp"), "60C")
        with self.assertRaises(TemperatureRangeError):
            run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(212, "F")))
        self.assertEqual(value(env, "kitchen", "temp"), "60C")

    def test_bool_into_temp_sensor_is_a_type_error(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError):
            run(env, MutateOp("simulate", "kitchen", "temp", BoolLit(True)))
        self.assertEqual(value(env, "kitchen", "temp"), "20C")

    def test_temp_plus_time_is_a_type_error(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError):
            run(env, MutateOp("simulate", "kitchen", "temp",
                              BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))))

    def test_arithmetic_on_bools_is_a_type_error(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError):
            run(env, MutateOp("set", "kitchen", "fan",
                              BinExpr("+", BoolLit(True), BoolLit(False))))

    def test_temp_into_actuator_is_a_type_error(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError):
            run(env, MutateOp("set", "kitchen", "fan", UnitLit(20, "C")))

    def test_undeclared_room_is_a_scope_error(self):
        env = kitchen_env()
        with self.assertRaises(ScopeError):
            run(env, MutateOp("set", "bedroom", "ac", BoolLit(True)))

    def test_undeclared_device_in_known_room_is_a_scope_error(self):
        env = kitchen_env()
        with self.assertRaises(ScopeError):
            run(env, MutateOp("set", "kitchen", "ac", BoolLit(True)))


class RuleRegistrationTests(unittest.TestCase):
    def test_valid_rule_is_listed_with_its_source_text(self):
        env = kitchen_env()
        run(env, hot_rule())
        self.assertEqual(run(env, ShowOp("rules"))["rules"], [RULE_TEXT])

    def test_temp_plus_time_in_condition_is_rejected_and_not_stored(self):
        env = kitchen_env()
        bad = RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"),
                             BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))),
                     "kitchen", "fan", BoolLit(True))
        with self.assertRaises(DomusTypeError):
            run(env, bad)
        self.assertEqual(run(env, ShowOp("rules"))["rules"], [])

    def test_comparing_temp_with_time_is_a_type_error(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError):
            run(env, hot_rule(limit=UnitLit(5, "M")))

    def test_ordering_on_bools_is_a_type_error(self):
        env = kitchen_env()
        bad = RuleOp(BinExpr(">", DeviceRef("kitchen", "fan"), BoolLit(True)),
                     "kitchen", "alarm", BoolLit(True))
        with self.assertRaises(DomusTypeError):
            run(env, bad)

    def test_condition_must_be_boolean(self):
        env = kitchen_env()
        bad = RuleOp(DeviceRef("kitchen", "temp"), "kitchen", "fan", BoolLit(True))
        with self.assertRaises(DomusTypeError):
            run(env, bad)

    def test_action_on_a_sensor_is_a_mutability_error(self):
        env = kitchen_env()
        with self.assertRaises(MutabilityError):
            run(env, RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(1, "C")),
                            "kitchen", "temp", UnitLit(0, "C")))

    def test_undeclared_device_in_condition_is_a_scope_error(self):
        env = kitchen_env()
        bad = RuleOp(BinExpr(">", DeviceRef("kitchen", "humidity"), UnitLit(1, "C")),
                     "kitchen", "fan", BoolLit(True))
        with self.assertRaises(ScopeError):
            run(env, bad)

    def test_action_value_type_must_match_the_actuator(self):
        env = kitchen_env()
        bad = RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(1, "C")),
                     "kitchen", "fan", UnitLit(5, "C"))
        with self.assertRaises(DomusTypeError):
            run(env, bad)

    def test_registering_does_not_fire_even_if_condition_already_true(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(40, "C")))
        run(env, hot_rule())
        self.assertEqual(value(env, "kitchen", "fan"), "off")


class ReactiveEvaluationTests(unittest.TestCase):
    def test_rule_fires_when_a_simulated_sensor_crosses_the_threshold(self):
        env = kitchen_env()
        run(env, hot_rule())
        result = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(27, "C")))  # 80.6F
        self.assertEqual(value(env, "kitchen", "fan"), "on")
        self.assertEqual(
            [(t["rule"], t["target"], t["value"]) for t in result["triggered"]],
            [(RULE_TEXT, "kitchen.fan", "on")])

    def test_rule_stays_quiet_below_the_threshold(self):
        env = kitchen_env()
        run(env, hot_rule())
        result = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(26, "C")))  # 78.8F
        self.assertEqual(value(env, "kitchen", "fan"), "off")
        self.assertEqual(result["triggered"], [])

    def test_strict_and_inclusive_comparison_at_exactly_80f(self):
        env = kitchen_env()
        run(env, hot_rule(op=">"))
        run(env, hot_rule(op=">=", device="alarm"))
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(80, "F")))
        self.assertEqual(value(env, "kitchen", "fan"), "off")
        self.assertEqual(value(env, "kitchen", "alarm"), "on")

    def test_celsius_rule_threshold(self):
        env = kitchen_env()
        run(env, RuleOp(BinExpr(">=", DeviceRef("kitchen", "temp"), UnitLit(30, "C")),
                        "kitchen", "alarm", BoolLit(True)))
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(29, "C")))
        self.assertEqual(value(env, "kitchen", "alarm"), "off")
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(value(env, "kitchen", "alarm"), "on")

    def test_rule_fires_once_per_rising_edge(self):
        env = kitchen_env()
        run(env, hot_rule())
        first = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(len(first["triggered"]), 1)
        with self.assertRaises(RuleError):
            run(env, MutateOp("set", "kitchen", "fan", BoolLit(False)))
        again = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(35, "C")))
        self.assertEqual(again["triggered"], [])
        self.assertEqual(value(env, "kitchen", "fan"), "on")

    def test_rule_rearms_after_condition_goes_false(self):
        env = kitchen_env()
        run(env, hot_rule())
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(20, "C")))
        run(env, MutateOp("set", "kitchen", "fan", BoolLit(False)))
        result = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(len(result["triggered"]), 1)
        self.assertEqual(value(env, "kitchen", "fan"), "on")

    def test_rule_registered_while_true_waits_for_next_edge(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(40, "C")))
        run(env, hot_rule())
        stay = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(41, "C")))
        self.assertEqual(stay["triggered"], [])
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(20, "C")))
        edge = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(40, "C")))
        self.assertEqual(len(edge["triggered"]), 1)

    def test_deleting_a_rule_keeps_other_latches_aligned(self):
        env = kitchen_env()
        run(env, hot_rule())
        run(env, hot_rule(op=">=", device="alarm"))
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))   # both latched true
        env.run(DeleteRuleOp(1))
        stay = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(31, "C")))
        self.assertEqual(stay["triggered"], [])

    def test_reloading_saved_state_does_not_refire(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")
            env = Environment(Database(path))
            for op in (DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")),
                       DeclareOp("actuator", ["fan"], "kitchen", BoolLit(False)),
                       hot_rule(),
                       MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C"))):
                run(env, op)
            env2 = Environment(Database(path))
            again = run(env2, MutateOp("simulate", "kitchen", "temp", UnitLit(31, "C")))
            self.assertEqual(again["triggered"], [])

    def test_set_does_not_fire_rules_for_other_devices(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(40, "C")))
        run(env, hot_rule())
        result = run(env, MutateOp("set", "kitchen", "alarm", BoolLit(True)))
        self.assertEqual(result["triggered"], [])
        self.assertEqual(value(env, "kitchen", "fan"), "off")

    def test_rule_can_act_on_a_different_room(self):
        env = kitchen_env()
        run(env, DeclareOp("actuator", ["vent"], "attic", BoolLit(False)))
        run(env, RuleOp(BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(30, "C")),
                        "attic", "vent", BoolLit(True)))
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(31, "C")))
        self.assertEqual(value(env, "attic", "vent"), "on")


class AutomationPriorityTests(unittest.TestCase):
    def test_opposing_active_rules_block_both_directions_until_removed(self):
        env = kitchen_env()
        cond = BinExpr("<=", DeviceRef("kitchen", "temp"), UnitLit(30, "C"))
        for desired in (False, True):
            run(env, RuleOp(cond, "kitchen", "fan", BoolLit(desired)))
        before = env.history
        for requested, blocking in [(True, 1), (False, 2)]:
            with self.assertRaises(RuleError) as caught:
                run(env, MutateOp("set", "kitchen", "fan", BoolLit(requested)))
            self.assertEqual(caught.exception.fields["index"], blocking)
            self.assertIs(env.history, before)
        run(env, DeleteRuleOp(1))
        self.assertEqual(run(env, MutateOp("set", "kitchen", "fan", BoolLit(True)))["value"], "on")

    def test_a_manual_switch_fires_its_rule_at_once_and_the_rule_keeps_priority(self):
        env = kitchen_env()
        run(env, RuleOp(DeviceRef("kitchen", "alarm"), "kitchen", "fan", BoolLit(True)))
        reply = run(env, MutateOp("set", "kitchen", "alarm", BoolLit(True)))
        self.assertEqual(len(reply["triggered"]), 1)
        self.assertEqual(value(env, "kitchen", "fan"), "on")
        with self.assertRaises(RuleError):
            run(env, MutateOp("set", "kitchen", "fan", BoolLit(False)))
        run(env, MutateOp("set", "kitchen", "alarm", BoolLit(False)))
        self.assertEqual(run(env, MutateOp("set", "kitchen", "fan", BoolLit(False)))["value"], "off")

    def test_computed_target_checks_normalized_values_and_exact_room(self):
        env = kitchen_env()
        for room in ("hall", "kitchen"):
            run(env, DeclareOp("actuator", ["ac"], room, UnitLit(18, "C")))
        desired = BinExpr("+", DeviceRef("kitchen", "temp"), UnitLit(5, "C"))
        run(env, RuleOp(BoolLit(True), "hall", "ac", desired))
        run(env, MutateOp("set", "kitchen", "ac", UnitLit(22, "C")))
        with self.assertRaises(RuleError):
            run(env, MutateOp("set", "hall", "ac", UnitLit(22, "C")))
        reply = run(env, MutateOp("set", "hall", "ac", UnitLit(77, "F")))
        self.assertEqual(reply["value"], "25C")
        self.assertEqual(reply["triggered"], [])


class QueryTests(unittest.TestCase):
    def test_temperature_in_fahrenheit(self):
        env = kitchen_env()
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(value(env, "kitchen", "temp", "fahrenheit"), "86F")

    def test_time_in_minutes(self):
        env = kitchen_env()
        run(env, DeclareOp("sensor", ["timer"], "kitchen", UnitLit(600, "S")))
        self.assertEqual(value(env, "kitchen", "timer", "minutes"), "10m")

    def test_incompatible_unit_is_a_type_error(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError):
            value(env, "kitchen", "fan", "fahrenheit")
        with self.assertRaises(DomusTypeError):
            value(env, "kitchen", "temp", "seconds")

    def test_unknown_device_and_room_are_scope_errors(self):
        env = kitchen_env()
        with self.assertRaises(ScopeError):
            value(env, "kitchen", "oven")
        with self.assertRaises(ScopeError):
            run(env, QueryOp("garage"))


class OverlapWarningTests(unittest.TestCase):
    def warned(self, first, second, on=False):
        env = kitchen_env()
        for (op, limit), action in ((first, on), (second, True)):
            reply = run(env, RuleOp(BinExpr(op, DeviceRef("kitchen", "temp"), UnitLit(limit, "C")),
                                    "kitchen", "alarm", BoolLit(action)))
        self.assertEqual(len(env.rules), 2)                 # a warning never blocks saving
        return "warning" in reply

    def test_opposite_actions_that_can_both_be_true_are_flagged(self):
        for first, second in ((("<=", 30), (">=", 30)), (("<", 35), (">", 30)), (("==", 30), (">=", 30))):
            self.assertTrue(self.warned(first, second), (first, second))

    def test_separate_ranges_and_matching_actions_are_not_flagged(self):
        for first, second in ((("<", 30), (">=", 30)), (("<", 28), (">", 30)), (("<", 30), (">", 30))):
            self.assertFalse(self.warned(first, second), (first, second))
        self.assertFalse(self.warned(("<=", 30), (">=", 30), on=True))

    def test_constant_on_the_left_is_understood(self):
        env = kitchen_env()
        temp = DeviceRef("kitchen", "temp")
        run(env, RuleOp(BinExpr(">=", UnitLit(30, "C"), temp), "kitchen", "alarm", BoolLit(False)))
        reply = run(env, hot_rule(">=", UnitLit(86, "F"), device="alarm"))      # 86F = 30C
        self.assertIn("rule 1 set kitchen.alarm differently", reply["warning"])


class ManualTriggerTests(unittest.TestCase):
    def test_set_fires_rules_and_a_self_cancelling_rule_works_every_time(self):
        env = kitchen_env()
        run(env, RuleOp(BinExpr("==", DeviceRef("kitchen", "alarm"), BoolLit(True)),
                        "kitchen", "alarm", BoolLit(False)))
        for _ in range(3):
            reply = run(env, MutateOp("set", "kitchen", "alarm", BoolLit(True)))
            self.assertEqual(len(reply["triggered"]), 1)
            self.assertEqual(value(env, "kitchen", "alarm"), "off")


class ShowTests(unittest.TestCase):
    def test_show_devices(self):
        env = kitchen_env()
        devices = run(env, ShowOp("devices"))["devices"]
        self.assertEqual(
            [(d["room"], d["name"], d["value"]) for d in devices],
            [("kitchen", "temp", "20C"), ("kitchen", "fan", "off"),
             ("kitchen", "alarm", "off")])

    def test_show_symbol_table_has_kind_and_type_but_no_values(self):
        env = kitchen_env()
        symbols = run(env, ShowOp("symbol table"))["symbols"]
        self.assertEqual(symbols[0], {"room": "kitchen", "name": "temp",
                                      "kind": "sensor", "type": "Temp"})
        self.assertEqual(symbols[1]["type"], "Bool")
        self.assertNotIn("value", symbols[0])

    def test_show_on_an_empty_house(self):
        env = Environment(Database(None))
        self.assertEqual(run(env, ShowOp("devices"))["devices"], [])
        self.assertEqual(run(env, ShowOp("rules"))["rules"], [])


class PersistenceTests(unittest.TestCase):
    def test_state_and_rules_survive_a_restart_and_rules_still_fire(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            env = Environment(Database(path))
            run(env, DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")))
            run(env, DeclareOp("actuator", ["fan"], "kitchen", BoolLit(False)))
            run(env, hot_rule())
            run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(22, "C")))

            reborn = Environment(Database(path))
            self.assertEqual(value(reborn, "kitchen", "temp"), "22C")
            self.assertEqual(run(reborn, ShowOp("rules"))["rules"], [RULE_TEXT])
            run(reborn, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
            self.assertEqual(value(reborn, "kitchen", "fan"), "on")

    def test_failed_commands_are_not_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            env = Environment(Database(path))
            run(env, DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")))
            with self.assertRaises(MutabilityError):
                run(env, MutateOp("set", "kitchen", "temp", UnitLit(99, "C")))
            self.assertEqual(value(Environment(Database(path)), "kitchen", "temp"), "20C")

    def test_corrupt_state_file_starts_empty_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            with open(path, "w") as fh:
                fh.write("{ not json")
            env = Environment(Database(path))
            self.assertEqual(run(env, ShowOp("devices"))["devices"], [])
            run(env, DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")))
            with open(path) as fh:
                self.assertIn("kitchen", json.load(fh)["rooms"])

    def test_snapshot_feeds_the_status_panel(self):
        env = kitchen_env()
        run(env, hot_rule())
        snap = env.snapshot()
        self.assertEqual(snap["rooms"]["kitchen"]["fan"],
                         {"kind": "actuator", "type": "Bool", "value": "off"})
        self.assertEqual(snap["rules"], [RULE_TEXT])


class FrozenAstTests(unittest.TestCase):
    """Step 1: AST nodes are immutable values."""

    def test_nodes_cannot_be_changed(self):
        with self.assertRaises(FrozenInstanceError):
            UnitLit(20, "C").number = 99
        with self.assertRaises(FrozenInstanceError):
            hot_rule().device = "alarm"

    def test_equal_fields_mean_equal_nodes(self):
        self.assertEqual(UnitLit(20, "c"), UnitLit(20.0, "C"))      # cleaned at construction
        self.assertEqual(hot_rule(), hot_rule())
        self.assertNotEqual(hot_rule(), hot_rule(device="alarm"))

    def test_declare_names_become_a_tuple(self):
        self.assertEqual(DeclareOp("actuator", ["fan"], "k", BoolLit(False)).names, ("fan",))

    def test_running_an_op_does_not_change_its_equality(self):
        env, rule = kitchen_env(), hot_rule()
        run(env, rule)
        self.assertEqual(rule, hot_rule())


class HomeStateTests(unittest.TestCase):
    """Step 2: a command builds a new HomeState and never edits the old one."""

    def test_old_state_is_unchanged_after_a_command(self):
        env = kitchen_env()
        run(env, hot_rule())
        before = env.state
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(before.rooms["kitchen"]["fan"].value, False)
        self.assertEqual(before.rules[0][1], False)                 # latch was off
        self.assertEqual(env.state.rooms["kitchen"]["fan"].value, True)
        self.assertEqual(env.state.rules[0][1], True)

    def test_rooms_and_devices_are_read_only(self):
        env = kitchen_env()
        with self.assertRaises(TypeError):
            env.rooms["kitchen"]["fan"] = Device("actuator", "bool", True)
        with self.assertRaises(FrozenInstanceError):
            env.rooms["kitchen"]["fan"].value = True

    def test_caller_dict_cannot_leak_into_the_state(self):
        rooms = {"kitchen": {"fan": Device("actuator", "bool", False)}}
        state = HomeState(rooms)
        rooms["kitchen"]["alarm"] = Device("actuator", "bool", False)
        self.assertEqual(list(state.rooms["kitchen"]), ["fan"])

    def test_each_rule_keeps_its_latch_after_a_delete(self):
        env = kitchen_env()
        run(env, hot_rule())
        run(env, hot_rule(limit=UnitLit(50, "C"), device="alarm"))
        run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))   # only rule 1 is true
        env.run(DeleteRuleOp(1))
        self.assertEqual(env.state.rules, ((hot_rule(limit=UnitLit(50, "C"), device="alarm"), False),))

    def test_copying_a_state_returns_the_same_object(self):
        env = kitchen_env()
        self.assertIs(copy.copy(env.state), env.state)
        self.assertIs(copy.deepcopy(env.state), env.state)
        clone = copy.deepcopy(env)
        run(clone, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))
        self.assertEqual(value(env, "kitchen", "temp"), "20C")

    def test_failed_save_keeps_the_current_state(self):
        env = kitchen_env()
        before = env.state

        def broken_save(state):
            raise OSError("disk full")
        env.db.save = broken_save
        with self.assertRaises(OSError):
            run(env, MutateOp("set", "kitchen", "fan", BoolLit(True)))
        self.assertIs(env.state, before)


class PureCoreTests(unittest.TestCase):
    """Step 3: pure evaluation, results instead of exceptions, curried units."""

    def test_convert_unit_is_curried(self):
        self.assertEqual(convert_unit("F")("C")(212), 100)
        to_celsius = convert_unit("F")("C")                  # partial application
        self.assertEqual([to_celsius(32), to_celsius(86)], [0, 30])
        self.assertEqual(convert_unit("M")("S")(10), 600)
        with self.assertRaises(ValueError):
            convert_unit("C")("M")                            # Temp vs Time

    def test_extract_refs_walks_the_tree_left_to_right(self):
        e = BinExpr("+", BinExpr("+", DeviceRef("a", "x"), UnitLit(1, "C")), DeviceRef("b", "y"))
        self.assertEqual(extract_refs(e), (DeviceRef("a", "x"), DeviceRef("b", "y")))
        self.assertEqual(extract_refs(UnitLit(1, "C")), ())

    def test_check_scope_returns_the_first_missing_device(self):
        state = kitchen_env().state
        e = BinExpr("+", DeviceRef("kitchen", "nope"), DeviceRef("attic", "x"))
        result = check_scope(state, e)
        self.assertIsInstance(result, Err)
        self.assertEqual(result.error.fields["device"], "nope")

    def test_checks_return_results_instead_of_raising(self):
        state = kitchen_env().state
        self.assertEqual(type_of(state, BinExpr(">", DeviceRef("kitchen", "temp"), UnitLit(80, "F"))),
                         Ok("bool"))
        bad = type_of(state, BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M")))
        self.assertIsInstance(bad, Err)
        self.assertIsInstance(bad.error, DomusTypeError)

    def test_scope_is_checked_before_types(self):
        state = kitchen_env().state
        e = BinExpr("+", BinExpr("+", DeviceRef("kitchen", "temp"), UnitLit(5, "M")),
                    DeviceRef("attic", "x"))
        self.assertIsInstance(check_expr(state, e).error, ScopeError)

    def test_err_skips_the_rest_of_the_chain(self):
        calls = []
        Err(ScopeError("x")).then(lambda v: calls.append(v))
        self.assertEqual(calls, [])
        self.assertEqual(Ok(2).then(lambda v: Ok(v * 10)), Ok(20))
        with self.assertRaises(ScopeError):
            unwrap(Err(ScopeError("x")))

    def test_eval_expr_is_pure(self):
        state = kitchen_env().state
        e = BinExpr("+", DeviceRef("kitchen", "temp"), UnitLit(50, "F"))   # 20C + 10C
        self.assertEqual(eval_expr(state, e), 30)
        self.assertEqual(eval_expr(state, e), 30)                          # same input, same output
        self.assertEqual(state, kitchen_env().state)                       # input untouched


class StructuredErrorTests(unittest.TestCase):
    """Step 3 / compat #3: every error carries its facts as data in `fields`."""

    def fields_of(self, error_type, env, op):
        with self.assertRaises(error_type) as caught:
            run(env, op)
        return caught.exception.fields

    def test_scope_fields(self):
        env = kitchen_env()
        self.assertEqual(self.fields_of(ScopeError, env, QueryOp("attic", "x")),
                         {"reason": "unknown_room", "room": "attic", "device": "x"})
        self.assertEqual(self.fields_of(ScopeError, env, QueryOp("kitchen", "x"))["reason"],
                         "unknown_device")
        self.assertEqual(self.fields_of(ScopeError, env, DeclareOp("actuator", ["fan"], "kitchen",
                                                                    BoolLit(True))),
                         {"reason": "duplicate", "room": "kitchen", "device": "fan"})

    def test_mutability_fields(self):
        env = kitchen_env()
        self.assertEqual(self.fields_of(MutabilityError, env,
                                        MutateOp("set", "kitchen", "temp", UnitLit(1, "C"))),
                         {"reason": "read_only", "room": "kitchen", "device": "temp", "verb": "set"})
        self.assertEqual(self.fields_of(MutabilityError, env,
                                        MutateOp("simulate", "kitchen", "fan", BoolLit(True)))["reason"],
                         "not_sensor")
        rule = RuleOp(BoolLit(True), "kitchen", "temp", UnitLit(1, "C"))
        self.assertEqual(self.fields_of(MutabilityError, env, rule)["verb"], "rule")

    def test_type_fields(self):
        env = kitchen_env()
        temp_plus_time = MutateOp("simulate", "kitchen", "temp",
                                  BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M")))
        self.assertEqual(self.fields_of(DomusTypeError, env, temp_plus_time),
                         {"reason": "mismatch", "op": "+", "left": "20C", "left_type": "Temp",
                          "right": "5M", "right_type": "Time"})
        bool_math = MutateOp("set", "kitchen", "fan", BinExpr("+", BoolLit(True), BoolLit(False)))
        self.assertEqual(self.fields_of(DomusTypeError, env, bool_math)["reason"], "bool_math")
        self.assertEqual(self.fields_of(DomusTypeError, env,
                                        MutateOp("simulate", "kitchen", "temp", BoolLit(True))),
                         {"reason": "wrong_value", "room": "kitchen", "device": "temp",
                          "expected": "Temp", "got": "Bool"})
        not_bool = RuleOp(UnitLit(1, "C"), "kitchen", "fan", BoolLit(True))
        self.assertEqual(self.fields_of(DomusTypeError, env, not_bool),
                         {"reason": "not_boolean", "got": "Temp"})
        self.assertEqual(self.fields_of(DomusTypeError, env, QueryOp("kitchen", "fan", "minutes"))["reason"],
                         "unit")

    def test_rule_fields(self):
        env = kitchen_env()
        run(env, hot_rule())
        self.assertEqual(self.fields_of(RuleError, env, hot_rule()), {"reason": "duplicate", "index": 1})
        self.assertEqual(self.fields_of(RuleError, env, DeleteRuleOp(5)),
                         {"reason": "missing", "index": 5, "count": 1})

    def test_messages_are_unchanged(self):
        env = kitchen_env()
        with self.assertRaises(DomusTypeError) as caught:
            run(env, MutateOp("simulate", "kitchen", "temp", BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))))
        self.assertEqual(caught.exception.message,
                         "'+' cannot be applied to Temp (20C) and Time (5M).")


class StepTests(unittest.TestCase):
    """Step 4: step(state, op) is the one pure transition."""

    def test_step_returns_the_next_state_and_leaves_the_input_alone(self):
        state = kitchen_env().state
        result = step(state, MutateOp("set", "kitchen", "fan", BoolLit(True)))
        self.assertIsInstance(result, Ok)
        after, reply = result.value
        self.assertEqual(after.rooms["kitchen"]["fan"].value, True)
        self.assertEqual(state.rooms["kitchen"]["fan"].value, False)
        self.assertEqual(reply["value"], "on")

    def test_same_input_same_output(self):
        state, op = kitchen_env().state, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C"))
        self.assertEqual(step(state, op).value[0], step(state, op).value[0])

    def test_rejection_is_a_value_not_an_exception(self):
        result = step(kitchen_env().state, MutateOp("set", "kitchen", "temp", UnitLit(1, "C")))
        self.assertIsInstance(result, Err)
        self.assertIsInstance(result.error, MutabilityError)

    def test_read_only_commands_return_the_same_state(self):
        state = kitchen_env().state
        for op in (QueryOp("kitchen"), QueryOp("kitchen", "temp"), ShowOp("devices"),
                   ShowOp("rules"), ShowOp("symbol table")):
            self.assertIs(step(state, op).value[0], state)

    def test_read_only_commands_never_save(self):
        env = kitchen_env()

        def broken_save(state):
            raise OSError("disk full")
        env.db.save = broken_save
        self.assertEqual(value(env, "kitchen", "temp"), "20C")       # would raise if it saved

    def test_what_if_is_just_step_without_commit(self):
        env = kitchen_env()
        run(env, hot_rule())
        preview, reply = step(env.state, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C"))).value
        self.assertEqual(len(reply["triggered"]), 1)
        self.assertEqual(preview.rooms["kitchen"]["fan"].value, True)
        self.assertEqual(value(env, "kitchen", "fan"), "off")         # the real house is unchanged

    def test_compile_rule_gives_two_closures(self):
        state = kitchen_env().state
        predicate, transform = compile_rule(hot_rule())
        self.assertFalse(predicate(state))                             # 20C > 80F is false
        hot = state.with_value("kitchen", "temp", 30.0)
        self.assertTrue(predicate(hot))
        self.assertEqual(transform(hot).rooms["kitchen"]["fan"].value, True)

    def test_later_rules_see_earlier_effects_in_one_pass(self):
        env = kitchen_env()
        run(env, hot_rule())                                            # temp > 80F -> fan on
        run(env, RuleOp(BinExpr("==", DeviceRef("kitchen", "fan"), BoolLit(True)),
                        "kitchen", "alarm", BoolLit(True)))             # fan on -> alarm on
        fired = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))["triggered"]
        self.assertEqual([t["target"] for t in fired], ["kitchen.fan", "kitchen.alarm"])

    def test_rules_are_checked_in_a_single_pass(self):
        env = kitchen_env()
        run(env, RuleOp(BinExpr("==", DeviceRef("kitchen", "fan"), BoolLit(True)),
                        "kitchen", "alarm", BoolLit(True)))             # checked first
        run(env, hot_rule())
        fired = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")))["triggered"]
        self.assertEqual([t["target"] for t in fired], ["kitchen.fan"])
        self.assertEqual(value(env, "kitchen", "alarm"), "off")
        again = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(31, "C")))["triggered"]
        self.assertEqual([t["target"] for t in again], ["kitchen.alarm"])   # its edge, next time


class RunAndUndoTests(unittest.TestCase):
    """Step 5: one entry point (run) and an undo history of HomeState values."""

    def test_run_returns_the_full_reply(self):
        reply = kitchen_env().run(QueryOp("kitchen", "fan"))
        self.assertEqual((reply["ok"], reply["op"], reply["value"]), (True, "QueryOp", "off"))

    def test_undo_restores_the_previous_house(self):
        env = kitchen_env()
        run(env, MutateOp("set", "kitchen", "fan", BoolLit(True)))
        self.assertEqual(env.undo()["op"], "Undo")
        self.assertEqual(value(env, "kitchen", "fan"), "off")

    def test_undo_restores_latches_so_the_rule_can_fire_again(self):
        env = kitchen_env()
        run(env, hot_rule())
        hot = MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C"))
        self.assertEqual(len(run(env, hot)["triggered"]), 1)
        env.undo()
        self.assertEqual((value(env, "kitchen", "temp"), value(env, "kitchen", "fan")), ("20C", "off"))
        self.assertEqual(len(run(env, hot)["triggered"]), 1)          # the edge is back

    def test_nothing_to_undo(self):
        env = Environment(Database(None))
        with self.assertRaises(DomusError) as caught:
            env.undo()
        self.assertEqual(caught.exception.fields, {"reason": "empty_history"})

    def test_queries_and_rejected_commands_make_no_undo_point(self):
        env = kitchen_env()                                           # 2 declares
        run(env, QueryOp("kitchen"))
        run(env, ShowOp("rules"))
        with self.assertRaises(MutabilityError):
            run(env, MutateOp("set", "kitchen", "temp", UnitLit(1, "C")))
        self.assertEqual(len(env.history.states), 3)                  # empty house + 2 declares

    def test_undo_is_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "s.json")
            env = Environment(Database(path))
            run(env, DeclareOp("actuator", ["fan"], "kitchen", BoolLit(False)))
            run(env, MutateOp("set", "kitchen", "fan", BoolLit(True)))
            env.undo()
            self.assertEqual(value(Environment(Database(path)), "kitchen", "fan"), "off")

    def test_failed_save_on_undo_keeps_the_history(self):
        env = kitchen_env()
        before = env.history

        def broken_save(state):
            raise OSError("disk full")
        env.db.save = broken_save
        with self.assertRaises(OSError):
            env.undo()
        self.assertIs(env.history, before)

    def test_history_is_bounded(self):
        env = Environment(Database(None))
        run(env, DeclareOp("actuator", ["fan"], "kitchen", BoolLit(False)))
        for i in range(UNDO_LIMIT + 5):
            run(env, MutateOp("set", "kitchen", "fan", BoolLit(i % 2 == 0)))
        for _ in range(UNDO_LIMIT):
            env.undo()
        self.assertFalse(env.history.can_undo)

    def test_the_house_cannot_be_assigned_directly(self):
        env = kitchen_env()
        for name in ("state", "rooms", "rules"):
            with self.assertRaises(AttributeError, msg=name):
                setattr(env, name, ())                # only run, undo and commit change it

    def test_history_is_a_pure_value(self):
        start = History()
        later = start.push(kitchen_env().state)
        self.assertEqual(len(start.states), 1)
        self.assertEqual(len(later.states), 2)
        self.assertEqual(later.undo(), Ok(start))
        self.assertIsInstance(start.undo(), Err)


def every_command():
    """One accepted and one rejected example of each command type."""
    temp = DeviceRef("kitchen", "temp")
    return [
        DeclareOp("actuator", ["lamp"], "den", BoolLit(False)),           # ok
        DeclareOp("actuator", ["fan"], "kitchen", BoolLit(False)),         # duplicate
        MutateOp("set", "kitchen", "fan", BoolLit(True)),                  # ok
        MutateOp("set", "kitchen", "temp", UnitLit(1, "C")),               # read-only
        MutateOp("simulate", "kitchen", "temp", UnitLit(30, "C")),         # ok, fires the rule
        MutateOp("simulate", "kitchen", "temp", BoolLit(True)),            # wrong type
        RuleOp(BinExpr("<", temp, UnitLit(10, "C")), "kitchen", "alarm", BoolLit(True)),  # ok
        hot_rule(),                                                         # duplicate
        DeleteRuleOp(1),                                                    # ok
        DeleteRuleOp(9),                                                    # missing
        QueryOp("kitchen", "temp", "fahrenheit"),                           # ok
        QueryOp("ghost"),                                                   # unknown room
        ShowOp("devices"), ShowOp("rules"), ShowOp("symbol table"),
    ]


class PurityTests(unittest.TestCase):
    """Step 7: step() never changes the house it is given, for every command."""

    def house(self):
        env = kitchen_env()
        run(env, hot_rule())
        return env.state

    def test_no_command_changes_its_input_state(self):
        state = self.house()
        before = state.to_dict()
        for op in every_command():
            step(state, op)
            self.assertEqual(state.to_dict(), before, op)

    def test_every_command_is_deterministic(self):
        state = self.house()
        for op in every_command():
            first, second = step(state, op), step(state, op)
            self.assertIs(type(first), type(second), op)
            if isinstance(first, Ok):
                self.assertEqual(first.value, second.value, op)
            else:
                self.assertEqual(first.error.fields, second.error.fields, op)

    def test_an_unknown_command_is_a_programming_error(self):
        with self.assertRaises(TypeError):
            step(self.house(), "turn on the fan")


class TemperatureLimitTests(unittest.TestCase):
    def test_rule_overflow_rolls_back_the_reading_earlier_actions_and_latches(self):
        env = kitchen_env()
        run(env, DeclareOp("actuator", ["ac"], "kitchen", UnitLit(20, "C")))
        run(env, hot_rule())
        action = BinExpr("+", DeviceRef("kitchen", "temp"), UnitLit(10, "C"))
        run(env, RuleOp(hot_rule().cond, "kitchen", "ac", action))
        before = env.history
        with self.assertRaises(TemperatureRangeError):
            run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(51, "C")))
        self.assertIs(env.history, before)
        reply = run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(50, "C")))
        self.assertEqual(len(reply["triggered"]), 2)
        self.assertEqual(value(env, "kitchen", "ac"), "60C")

    def test_legacy_data_is_backed_up_on_first_write_only(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "state.json")
            data = kitchen_env().state.to_dict()
            data["rooms"]["kitchen"]["temp"]["value"] = 100
            data["rules"] = [hot_rule().to_state(), hot_rule(limit=UnitLit(-31, "C")).to_state()]
            db = Database(path)
            db.save(data)
            env = Environment(db)
            self.assertEqual(value(env, "kitchen", "temp"), "60C")
            self.assertEqual(len(env.load_warnings), 2)
            self.assertEqual(env.state.rules, ((hot_rule(), True),))
            self.assertEqual(db.load(), data)
            self.assertEqual(os.listdir(folder), ["state.json"])
            for n in (50, 40):
                run(env, MutateOp("simulate", "kitchen", "temp", UnitLit(n, "C")))
            backup, = [name for name in os.listdir(folder) if name.endswith(".bak")]
            self.assertEqual(Database(os.path.join(folder, backup)).load(), data)
            self.assertFalse(Environment(db).load_warnings)
            self.assertEqual(value(env, "kitchen", "fan"), "off")


class CoverageGapTests(unittest.TestCase):
    """Step 7: branches the earlier tests never ran."""

    def test_env_lookup_returns_the_device_or_raises(self):
        env = kitchen_env()
        self.assertEqual(env.lookup("kitchen", "temp"), Device("sensor", "temp", 20.0))
        with self.assertRaises(ScopeError):
            env.lookup("kitchen", "ghost")

    def test_a_type_error_inside_the_left_operand_is_reported(self):
        state = kitchen_env().state
        bad_left = BinExpr("+", UnitLit(20, "C"), UnitLit(5, "M"))           # Temp + Time
        result = type_of(state, BinExpr(">", bad_left, UnitLit(10, "C")))
        self.assertIsInstance(result, Err)
        self.assertEqual(result.error.fields["reason"], "mismatch")

    def test_with_explanation_replaces_the_text_and_keeps_the_error(self):
        err = DomusSyntaxError("extraneous input 'x'", line=1, column=5)
        self.assertIs(err.with_explanation("Remove the stray 'x'."), err)
        self.assertEqual((err.explanation, err.message),
                         ("Remove the stray 'x'.", "extraneous input 'x'"))


if __name__ == "__main__":
    unittest.main()
