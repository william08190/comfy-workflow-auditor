import json
import unittest
from pathlib import Path

from comfy_workflow_auditor import audit_workflow, diff_reports, format_markdown


FIXTURE = Path(__file__).resolve().parents[1] / "examples" / "sample_api_workflow.json"


class AuditorTest(unittest.TestCase):
    def test_audits_api_workflow_references(self):
        workflow = json.loads(FIXTURE.read_text(encoding="utf-8"))
        report = audit_workflow(workflow, source="sample")

        models = {entry["value"] for entry in report["model_references"]}
        assets = {entry["value"] for entry in report["asset_references"]}

        self.assertEqual(report["format"], "comfy-api-prompt")
        self.assertEqual(report["node_count"], 5)
        self.assertIn("sd_xl_base_1.0.safetensors", models)
        self.assertIn("cinematic-detail.safetensors", models)
        self.assertIn("reference-product.png", assets)
        self.assertIn("VHS_VideoCombine", report["custom_or_unknown_node_classes"])
        self.assertNotIn("CheckpointLoaderSimple", report["custom_or_unknown_node_classes"])

    def test_audits_wrapped_prompt(self):
        workflow = {"prompt": json.loads(FIXTURE.read_text(encoding="utf-8"))}
        report = audit_workflow(workflow, source="wrapped")

        self.assertEqual(report["format"], "wrapped-comfy-api-prompt")
        self.assertEqual(report["node_count"], 5)

    def test_diff_reports_added_models(self):
        left = audit_workflow({"1": {"class_type": "VAELoader", "inputs": {"vae_name": "a.vae.pt"}}})
        right = audit_workflow({"1": {"class_type": "VAELoader", "inputs": {"vae_name": "b.vae.pt"}}})
        diff = diff_reports(left, right)

        self.assertEqual(diff["models_added"], ["b.vae.pt"])
        self.assertEqual(diff["models_removed"], ["a.vae.pt"])

    def test_markdown_contains_sections(self):
        workflow = json.loads(FIXTURE.read_text(encoding="utf-8"))
        markdown = format_markdown(audit_workflow(workflow, source="sample"))

        self.assertIn("## Model References", markdown)
        self.assertIn("## Custom Or Unknown Node Classes", markdown)


if __name__ == "__main__":
    unittest.main()
