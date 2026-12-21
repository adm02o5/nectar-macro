"""Synthetic-only unit tests; no runtime, screenshots, outputs or training."""
import gc
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import weakref

import cv2
import numpy as np

import scene
from experiments.pine_landing_v1 import shadow_score as shadow


def _synthetic():
    return np.random.default_rng(9001).integers(0, 256, (1040, 1280, 3), dtype=np.uint8)


class ShadowScoreTests(unittest.TestCase):
    def test_scores_match_the_canonical_models(self):
        # Production does not import the trainer. Its comparison routines are
        # imported only for this test, and OpenCV's settings are restored.
        threads = cv2.getNumThreads()
        try:
            from experiments.pine_landing_v1 import train_eval
            image = _synthetic()
            rgb = scene.features(image)
            np.testing.assert_array_equal(shadow._candidate_features(image, rgb),
                                          train_eval.features(image))
            observer = shadow.ShadowScorer()
            self.assertIsNone(observer.observe(image, stage="landing", elapsed_s=8.638))
            report = json.loads(observer.to_json())
            self.assertEqual(len(report["records"]), 1)
            actual = report["records"][0]
            kind, probability = scene.predict(image)
            self.assertEqual(actual["deployed_class"], kind)
            self.assertAlmostEqual(actual["deployed_confidence"], probability, places=7)
            mean, s, w, b, v, c = scene.MODEL
            out = np.tanh(((rgb - mean) / s) @ w + b) @ v + c
            p = np.exp(out - out.max())
            self.assertAlmostEqual(actual["deployed_pine_score"], p[0] / p.sum(), places=7)
            with np.load(shadow._HERE / "candidate_binary_pine.npz", allow_pickle=False) as m:
                feat = train_eval.features(image)
                x = ((feat - m["mean"]) / m["scale"]).clip(-5, 5)
                z = (np.tanh(x @ m["w"] + m["b"]) @ m["v"] + m["c"]).item()
                expected = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
                self.assertAlmostEqual(actual["candidate_pine_score"], expected, places=7)
        finally:
            cv2.setNumThreads(threads)

    def test_schema_digest_and_no_frame_retention(self):
        observer = shadow.ShadowScorer()
        samples = _synthetic()
        reference = weakref.ref(samples)
        observer.observe(samples, stage="early_flight", elapsed_s=.57)
        del samples
        gc.collect()
        self.assertIsNone(reference())
        report = json.loads(observer.to_json())
        self.assertEqual(set(report), {
            "schema", "deployed_sha256", "candidate_sha256",
            "capacity_reached", "invalid_or_failed", "records",
        })
        self.assertEqual(report["deployed_sha256"], sha256(
            Path(scene.__file__).with_name("pine_net.npz").read_bytes()).hexdigest())
        self.assertEqual(report["candidate_sha256"], sha256(
            (shadow._HERE / "candidate_binary_pine.npz").read_bytes()).hexdigest())
        (record,) = report["records"]
        self.assertEqual(set(record), {"stage", "elapsed_s", "deployed_class",
            "deployed_confidence", "deployed_pine_score", "candidate_pine_score"})
        self.assertEqual(record["elapsed_s"], .57)

    def test_drops_wrong_inputs_and_errors_without_recording_values(self):
        observer = shadow.ShadowScorer()
        bgr = _synthetic()
        observer.observe(bgr[:265, :378], stage="landing", elapsed_s=1)
        observer.observe(bgr, stage="a private name", elapsed_s=1)
        observer.observe(bgr, stage="landing", elapsed_s=float("nan"))
        observer.observe(bgr, stage="landing", elapsed_s=-1)
        observer.observe(bgr, stage="landing", elapsed_s=10**1000)
        observer.observe(bgr.astype(np.float32), stage="landing", elapsed_s=1)
        with patch.object(shadow.scene, "features", side_effect=cv2.error("private string")):
            observer.observe(bgr, stage="landing", elapsed_s=1)
        report = observer.to_json()
        self.assertNotIn("private", report)
        self.assertEqual(json.loads(report)["invalid_or_failed"], 7)
        self.assertEqual(json.loads(report)["records"], [])

    def test_bounded_capacity_and_nonblocking_busy_frame(self):
        observer = shadow.ShadowScorer(max_records=1)
        bgr = _synthetic()
        with observer._lock:
            self.assertIsNone(observer.observe(bgr, stage="landing", elapsed_s=2))
        self.assertEqual(json.loads(observer.to_json())["records"], [])
        observer.observe(bgr, stage="landing", elapsed_s=3)
        with patch.object(shadow.scene, "features", side_effect=AssertionError):
            self.assertIsNone(observer.observe(bgr, stage="field_exit", elapsed_s=4))
        report = json.loads(observer.to_json())
        self.assertEqual(len(report["records"]), 1)
        self.assertTrue(report["capacity_reached"])
        with self.assertRaises(ValueError):
            shadow.ShadowScorer(max_records=65)


if __name__ == "__main__":
    unittest.main()
