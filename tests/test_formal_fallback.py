"""Regression cases for finite-state graph obligations, not runtime behavior."""
import copy
import json
import unittest

from tools.project_contract_formal import MODEL, FormalError, verify_model


class FallbackInvariantTests(unittest.TestCase):
    def setUp(self):
        self.model = json.loads(MODEL.read_text(encoding="utf-8"))

    def test_canonical_graph_accepted(self):
        self.assertTrue(verify_model(self.model)["bounded_fallback"])

    def test_unit_decrement_required(self):
        model = copy.deepcopy(self.model)
        model["fallback_progress"]["return_delta"] = -2
        for edge in model["transitions"]:
            if edge["progress_delta"] == -1:
                edge["progress_delta"] = -2
        with self.assertRaises(FormalError):
            verify_model(model)

    def test_terminal_states_are_sinks(self):
        model = copy.deepcopy(self.model)
        model["transitions"].append({
            "from": "SUCCESS", "to": "BLOCKED",
            "guard": "synthetic", "progress_delta": 0,
        })
        with self.assertRaises(FormalError):
            verify_model(model)

    def test_success_must_be_reachable(self):
        model = copy.deepcopy(self.model)
        for edge in model["transitions"]:
            if edge["to"] == "SUCCESS":
                edge["to"] = "UNKNOWN"
        with self.assertRaises(FormalError):
            verify_model(model)

    def test_exhaustion_goes_directly_to_terminal(self):
        model = copy.deepcopy(self.model)
        model["states"].append("TEST_EXIT")
        exhaustion = model["fallback_progress"]["exhausted_edge"]
        for edge in model["transitions"]:
            if (edge["from"], edge["to"]) == (exhaustion["from"], exhaustion["to"]):
                edge["to"] = "TEST_EXIT"
        exhaustion["to"] = "TEST_EXIT"
        model["transitions"].append({
            "from": "TEST_EXIT", "to": "UNKNOWN",
            "guard": "synthetic", "progress_delta": 0,
        })
        with self.assertRaises(FormalError):
            verify_model(model)


if __name__ == "__main__":
    unittest.main()
