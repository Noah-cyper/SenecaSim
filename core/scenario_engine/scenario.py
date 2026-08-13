"""Scenario engine: drive a sensor's engineering value through timed steps.

A scenario is an ordered list of (value, duration_s). Given elapsed time since
the scenario started, the runner returns the value of the active step. With
loop=True the sequence repeats; otherwise it holds the last step's value.
"""
from __future__ import annotations

from core.models import Scenario


class ScenarioRunner:
    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self._total = sum(max(0.0, s.duration_s) for s in scenario.steps)

    def value_at(self, elapsed_s: float) -> float:
        steps = self.scenario.steps
        if not steps:
            return 0.0
        t = elapsed_s
        if self.scenario.loop and self._total > 0:
            t = elapsed_s % self._total
        acc = 0.0
        for step in steps:
            acc += max(0.0, step.duration_s)
            if t < acc:
                return step.value
        return steps[-1].value

    def is_done(self, elapsed_s: float) -> bool:
        return (not self.scenario.loop) and elapsed_s >= self._total
