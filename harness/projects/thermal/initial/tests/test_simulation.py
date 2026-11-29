"""Проверки поведения, доступные агенту в исходном проекте."""

from dataclasses import replace
import unittest

from thermal.application.simulation import Experiment, run
from thermal.calculation.energy import advance
from thermal.domain.model import PlantState, Thermostat, Vessel
from thermal.scheduling.events import Event


class SimulationTests(unittest.TestCase):
    def vessel(self, **changes):
        return replace(Vessel("tank", 10, 20, 40, 10, True), **changes)

    def test_constant_power_and_energy_balance(self):
        result = run(Experiment((self.vessel(),), 4))
        self.assertEqual([s["temperatures_c"]["tank"] for s in result["samples"]], [20, 23, 26, 29, 32])
        self.assertEqual(result["energy_j"]["tank"], {"supplied": 160, "removed": 40})
        self.assertEqual((32 - 20) * 10, 160 - 40)

    def test_thermostat_thresholds_hysteresis_and_terminal_state(self):
        vessel = self.vessel(initial_c=19, heater_w=30, thermostat=Thermostat(20, 24), initially_on=False)
        result = run(Experiment((vessel,), 10))
        self.assertEqual([s["temperatures_c"]["tank"] for s in result["samples"]],
                         [19, 21, 23, 25, 24, 23, 22, 21, 20, 22, 24])
        self.assertEqual([(e["at"], e["value"]) for e in result["events"]], [(0, True), (3, False), (8, True)])
        self.assertTrue(result["samples"][-1]["heaters_on"]["tank"])

    def test_initial_state_is_retained_inside_the_hysteresis_band(self):
        vessel = self.vessel(initial_c=22, thermostat=Thermostat(20, 24))
        off = run(Experiment((replace(vessel, initially_on=False),), 1))
        on = run(Experiment((vessel,), 1))
        self.assertEqual(off["samples"][-1]["temperatures_c"]["tank"], 21)
        self.assertEqual(on["samples"][-1]["temperatures_c"]["tank"], 25)

    def test_commands_precede_control_and_observation(self):
        vessel = self.vessel(initially_on=False)
        events = (Event(0, "tank", "set_heater", True), Event(0, "tank", "set_load", 20))
        result = run(Experiment((vessel,), 1, events=events))
        self.assertTrue(result["samples"][0]["heaters_on"]["tank"])
        self.assertEqual(result["samples"][-1]["temperatures_c"]["tank"], 22)
        self.assertEqual(result["events"][0]["kind"], "set_heater")

    def test_same_time_commands_follow_input_order(self):
        events = (Event(1, "tank", "set_heater", False), Event(1, "tank", "set_heater", True))
        result = run(Experiment((self.vessel(),), 2, events=events))
        self.assertEqual(result["samples"][-1]["temperatures_c"]["tank"], 26)
        self.assertEqual([e["value"] for e in result["events"]], [False, True])

    def test_sampling_does_not_change_physics_or_events(self):
        vessel = self.vessel(initial_c=19, heater_w=30, thermostat=Thermostat(20, 24))
        experiment = Experiment((vessel,), 10, events=(Event(5, "tank", "set_load", 20),))
        dense = run(experiment)
        sparse = run(replace(experiment, sample_every_seconds=4))
        self.assertEqual(sparse["events"], dense["events"])
        self.assertEqual(sparse["energy_j"], dense["energy_j"])
        self.assertEqual([s["at"] for s in sparse["samples"]], [0, 4, 8, 10])
        self.assertEqual(sparse["samples"], [s for s in dense["samples"] if s["at"] in {0, 4, 8, 10}])

    def test_vessel_order_and_repeated_runs_do_not_change_results(self):
        a = self.vessel(identifier="a")
        b = self.vessel(identifier="b", capacity_j_per_k=20)
        experiment = Experiment((a, b), 3)
        expected = run(experiment)
        self.assertEqual(run(replace(experiment, vessels=(b, a))), expected)
        self.assertEqual(run(experiment), expected)

    def test_energy_step_does_not_mutate_the_input(self):
        vessel = self.vessel()
        state = PlantState.initial((vessel,))
        result = advance((vessel,), state)
        self.assertEqual(state.time_seconds, 0)
        self.assertEqual(state.temperatures_c, {"tank": 20})
        self.assertEqual(result.time_seconds, 1)
        self.assertEqual(result.temperatures_c, {"tank": 23})

    def test_invalid_models_are_rejected_before_execution(self):
        for changes in ({"capacity_j_per_k": 0}, {"heater_w": -1}, {"load_w": float("nan")},
                        {"initially_on": 1}, {"initial_c": True}, {"identifier": " tank"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.vessel(**changes)
        for changes in ({"duration_seconds": True}, {"sample_every_seconds": 0},
                        {"vessels": (self.vessel(), self.vessel())},
                        {"events": (Event(3, "tank", "set_load", 1),)},
                        {"events": (Event(0, "absent", "set_load", 1),)}):
            values = dict(vessels=(self.vessel(),), duration_seconds=3)
            values.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                Experiment(**values)
        with self.assertRaises(ValueError):
            Experiment((self.vessel(thermostat=Thermostat(20, 24)),), 3,
                       events=(Event(0, "tank", "set_heater", False),))

    def test_non_finite_calculated_results_are_rejected(self):
        with self.assertRaises(ArithmeticError):
            run(Experiment((self.vessel(capacity_j_per_k=1e-300, heater_w=1e308),), 1))


if __name__ == "__main__":
    unittest.main()
