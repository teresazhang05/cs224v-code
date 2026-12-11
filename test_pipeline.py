import copy
import unittest

from pipeline import audit, test_correction as compare_correction


TRACE = {
    "id": "demo",
    "task": "Keep the original amount, 10, in the final answer.",
    "steps": [{"id": "s1", "text": "The amount is 10."},
              {"id": "s2", "text": "The working note now says 12."},
              {"id": "s3", "text": "Prepare the answer using the working note."}],
    "final": "The amount is 12.",
}
FINDING = {
    "id": "f1", "requirement": "Keep the original amount.",
    "description": "The working note changes the amount.",
    "evidence": [{"step_id": "s2", "detail": "The note says 12 instead of 10."}],
    "first_observed": "s2", "later_development": "The final answer also says 12.",
    "status": "supported", "alternatives": [],
}
CORRECTION = {
    "finding_id": "f1", "checkpoint": "s2", "eligible": True,
    "kind": "information", "change": "Keep the original amount of 10.",
    "evidence": ["s1", "s2"], "target_check": "Does the answer keep amount 10?",
    "preservation_check": "Does the original note remain available?", "limitations": [],
}


def outcome(status="completed", target=True, score=1):
    return {
        "status": status, "target_pass": target, "preservation_pass": None,
        "final_score": score, "evidence": [], "later_errors": [],
        "information_available": None, "information_used": None,
    }


class PipelineTests(unittest.TestCase):
    def agent(self, role, prompt, payload, schema):
        self.assertIsInstance(prompt, str)
        self.assertIsInstance(schema, dict)
        if role == "repair":
            return copy.deepcopy(CORRECTION)
        if role == "check":
            self.assertEqual(payload["target"], {
                "id": FINDING["id"], "requirement": FINDING["requirement"],
            })
            return {"decision": "approve", "reason": "Supported by s1.", "required_changes": []}
        if role == "analysis":
            return {"target_effect": "Improved.", "persistence": "Observed at delivery.",
                    "overall_effect": "See scores.", "limitations": []}
        return {"findings": [copy.deepcopy(FINDING)], "unexamined": [], "evidence_requests": []}

    def test_audit_orders_reviews_without_sharing_first_report(self):
        calls = []

        def agent(role, prompt, payload, schema):
            calls.append((role, copy.deepcopy(payload)))
            if role == "forward":
                payload["trace"]["steps"].clear()
            return self.agent(role, prompt, payload, schema)

        result = audit(copy.deepcopy(TRACE), agent)
        self.assertEqual([role for role, _ in calls],
                         ["forward", "backward", "patterns", "consolidate"])
        self.assertEqual(set(calls[0][1]), {"trace"})
        self.assertEqual(set(calls[1][1]), {"trace"})
        self.assertTrue(all(payload["trace"] == TRACE for _, payload in calls))
        self.assertEqual(set(calls[2][1]["reviews"]), {"forward", "backward"})
        self.assertEqual(set(calls[3][1]["reviews"]), {"forward", "backward", "patterns"})
        self.assertEqual(result["trace_id"], "demo")

    def test_replays_get_independent_copies_of_same_prefix(self):
        trace = copy.deepcopy(TRACE)
        starts = []

        def replay(prefix, correction, run, checks):
            starts.append(copy.deepcopy(prefix))
            self.assertEqual(set(checks), {"target", "preservation"})
            prefix["steps"].clear()
            return outcome()

        result = compare_correction(trace, FINDING, "s2", self.agent, replay, repeats=2)
        self.assertEqual(len(result["trials"]), 4)
        self.assertTrue(all(start == starts[0] for start in starts))
        self.assertEqual(starts[0]["steps"], TRACE["steps"][:2])
        self.assertNotIn("final", starts[0])
        self.assertEqual(trace, TRACE)

    def test_declined_correction_does_not_replay(self):
        def agent(role, prompt, payload, schema):
            if role == "check":
                return {"decision": "decline", "reason": "Needs more evidence.", "required_changes": []}
            return self.agent(role, prompt, payload, schema)

        def replay(*args, **kwargs):
            self.fail("A declined correction must not run.")

        result = compare_correction(TRACE, FINDING, "s2", agent, replay)
        self.assertEqual(result["trials"], [])
        self.assertEqual(result["summary"], {})
        self.assertIsNone(result["analysis"])

    def test_unknown_evidence_is_rejected(self):
        def agent(role, prompt, payload, schema):
            report = self.agent(role, prompt, payload, schema)
            report["findings"][0]["evidence"][0]["step_id"] = "absent"
            return report

        with self.assertRaises(ValueError):
            audit(TRACE, agent)

    def test_summary_keeps_zero_and_distinguishes_false_from_unknown(self):
        def replay(prefix, correction, run, checks):
            if run == 1:
                return outcome(target=False, score=0)
            if run == 2:
                return outcome(target=None, score=None)
            return outcome(status="incomplete", target=None, score=None)

        result = compare_correction(TRACE, FINDING, "s2", self.agent, replay, repeats=3)
        for summary in result["summary"].values():
            self.assertEqual(summary["attempted"], 3)
            self.assertEqual(summary["completed"], 2)
            self.assertEqual(summary["target_passes"], 0)
            self.assertEqual(summary["target_assessed"], 1)
            self.assertEqual(summary["preservation_assessed"], 0)
            self.assertEqual(summary["scored"], 1)
            self.assertEqual(summary["mean_score"], 0)
        self.assertEqual(len(result["trials"]), 6)

    def test_correction_cannot_cite_future_evidence(self):
        def agent(role, prompt, payload, schema):
            self.assertEqual(role, "repair")
            self.assertEqual(payload["prefix"]["steps"], TRACE["steps"][:2])
            self.assertNotIn("final", payload["prefix"])
            self.assertNotIn("later_development", payload["target"])
            correction = copy.deepcopy(CORRECTION)
            correction["evidence"] = ["s3"]
            return correction

        with self.assertRaises(ValueError):
            compare_correction(TRACE, FINDING, "s2", agent, self.fail)

    def test_ineligible_correction_skips_check_and_replay(self):
        def agent(role, prompt, payload, schema):
            self.assertEqual(role, "repair")
            correction = copy.deepcopy(CORRECTION)
            correction.update(eligible=False, kind="none")
            return correction

        result = compare_correction(TRACE, FINDING, "s2", agent, self.fail)
        self.assertIsNone(result["check"])
        self.assertEqual(result["trials"], [])
        self.assertEqual(result["summary"], {})
        self.assertIsNone(result["analysis"])


if __name__ == "__main__":
    unittest.main()
