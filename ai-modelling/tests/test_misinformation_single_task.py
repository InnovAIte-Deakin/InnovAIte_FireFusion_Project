"""Regression tests for single-task checkpoint responses in the schema and demo."""

import json
import unittest
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from api.schemas.misinformation import MisinformationPostOut
from demo.misinformation_app import analyse_claim, display_result, ordered_task_names


class TestSingleTaskResponse(unittest.TestCase):
    def setUp(self):
        self.prediction = {
            "label_id": 1,
            "label": "misinformation",
            "confidence": 0.86,
            "probabilities": {"non_misinformation": 0.14, "misinformation": 0.86},
        }
        self.payload = {
            "model_id": "misinfo-deberta",
            "domain": "misinformation",
            "id": "post-1",
            "content": "An unverified bushfire warning was shared online.",
            "checkpoint": "checkpoints/deberta",
            "tasks": {"misinfo": self.prediction},
        }

    def test_single_task_schema_serializes_missing_heads_as_null(self):
        result = MisinformationPostOut.model_validate(self.payload).model_dump(mode="json")

        self.assertEqual(result["tasks"]["misinfo"], self.prediction)
        self.assertIsNone(result["tasks"]["urgency"])
        self.assertIsNone(result["tasks"]["humanitarian"])

    def test_schema_rejects_missing_or_null_misinformation_and_unknown_tasks(self):
        for tasks in ({}, {"misinfo": None}, {"misinfo": self.prediction, "unknown": None}):
            with self.subTest(tasks=tasks):
                with self.assertRaises(ValidationError):
                    MisinformationPostOut.model_validate({**self.payload, "tasks": tasks})

    @patch("demo.misinformation_app.urlopen")
    @patch("demo.misinformation_app.st")
    def test_demo_displays_only_available_tasks(self, mock_st, mock_urlopen):
        # Use the actual serialized response schema, including null crisis heads.
        result = MisinformationPostOut.model_validate(self.payload).model_dump(mode="json")
        for response in (result, self.payload):  # Also support omitted optional tasks.
            with self.subTest(tasks=response["tasks"]):
                mock_st.reset_mock()
                mock_urlopen.return_value.__enter__.return_value.read.return_value = (
                    json.dumps(response).encode("utf-8")
                )
                analysed = analyse_claim(self.payload["content"])

                self.assertEqual(analysed, response)
                self.assertEqual(ordered_task_names(analysed["tasks"]), ["misinfo"])

                column = MagicMock()
                mock_st.columns.return_value = [column]
                display_result(analysed)

                mock_st.columns.assert_called_once_with(1)
                column.metric.assert_called_once_with(
                    "Misinformation", "Misinformation", "86.0% confidence"
                )
                mock_st.markdown.assert_called_once_with("**Misinformation**")
                mock_st.json.assert_called_once_with(response)

    @patch("demo.misinformation_app.urlopen")
    def test_demo_rejects_missing_or_invalid_required_prediction(self, mock_urlopen):
        for tasks in ({"urgency": None}, {"misinfo": None}, {"misinfo": []}):
            with self.subTest(tasks=tasks):
                mock_urlopen.return_value.__enter__.return_value.read.return_value = (
                    json.dumps({"tasks": tasks}).encode("utf-8")
                )
                with self.assertRaises(RuntimeError):
                    analyse_claim(self.payload["content"])

    @patch("demo.misinformation_app.urlopen")
    def test_demo_validates_non_null_optional_prediction(self, mock_urlopen):
        response = {"tasks": {"misinfo": self.prediction, "urgency": []}}
        mock_urlopen.return_value.__enter__.return_value.read.return_value = (
            json.dumps(response).encode("utf-8")
        )
        with self.assertRaisesRegex(RuntimeError, "urgency.*invalid shape"):
            analyse_claim(self.payload["content"])

    def test_multitask_schema_and_display_order_preserve_supported_heads(self):
        tasks = {
            "humanitarian": {
                "label_id": 3, "label": "EVAC", "confidence": 1.0,
                "probabilities": {"EVAC": 1.0},
            },
            "misinfo": self.prediction,
            "urgency": {
                "label_id": 2, "label": "URGENT", "confidence": 1.0,
                "probabilities": {"URGENT": 1.0},
            },
        }
        result = MisinformationPostOut.model_validate(
            {**self.payload, "tasks": tasks}
        ).model_dump(mode="json")
        self.assertEqual(result["tasks"], tasks)
        self.assertEqual(ordered_task_names(result["tasks"]), ["misinfo", "urgency", "humanitarian"])
