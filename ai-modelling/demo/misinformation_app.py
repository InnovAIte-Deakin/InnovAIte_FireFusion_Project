"""Streamlit interface for demonstrating FireFusion misinformation detection."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4
import math
import streamlit as st


DEFAULT_API_URL = "http://localhost:8080/predict/misinformation"

SAMPLE_CLAIMS = {
    "Evacuation claim": (
        "The evacuation warning for communities near the bushfire has been cancelled."
    ),
    "Road closure claim": (
        "Emergency services have closed the highway because of an active bushfire."
    ),
    "Unofficial claim": (
        "A social media post says the bushfire is completely under control, "
        "but authorities have not confirmed it."
    ),
}


def validate_claim(claim: str) -> str:
    """Validate and clean the claim entered by the user."""
    if not isinstance(claim, str) or not claim.strip():
        raise ValueError("Please enter a claim before starting the analysis.")

    cleaned_claim = claim.strip()

    if len(cleaned_claim) < 10:
        raise ValueError("Please enter a more complete claim of at least 10 characters.")

    return cleaned_claim


def build_request_payload(claim: str) -> dict[str, Any]:
    """Create a request matching the existing misinformation API schema."""
    return {
        "id": f"demo-{uuid4().hex[:8]}",
        "author_name": "Demo user",
        "platform": "FireFusion demo",
        "content": validate_claim(claim),
        "share_count": 0,
        "post_url": "",
    }


def analyse_claim(
    claim: str,
    api_url: str = DEFAULT_API_URL,
    timeout: int = 120,
) -> dict[str, Any]:
    """Send a claim to the FireFusion misinformation API."""
    payload = build_request_payload(claim)

    request = Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8")
        raise RuntimeError(
            f"The prediction API returned an error ({exc.code}): {detail}"
        ) from exc
    except URLError as exc:
        raise ConnectionError(
            "Could not connect to the prediction API. "
            "Confirm that the FastAPI server is running on port 8080."
        ) from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError("The prediction API returned an invalid response.") from exc

    if "tasks" not in result:
        raise RuntimeError(
            "The API response is missing required fields: tasks"
        )

    tasks = result["tasks"]

    if not isinstance(tasks, dict) or not tasks:
        raise RuntimeError("The API response did not include any task predictions.")

    if "misinfo" not in tasks or tasks["misinfo"] is None:
        raise RuntimeError("The API response is missing a required misinformation prediction.")

    for task_name, task in tasks.items():
        if task_name in ("urgency", "humanitarian") and task is None:
            continue
        if not isinstance(task, dict):
            raise RuntimeError(f"The task '{task_name}' has an invalid shape.")

        try:
            valid_confidence = math.isfinite(float(task.get("confidence")))
        except (TypeError, ValueError):
            valid_confidence = False

        if not valid_confidence:
            raise RuntimeError(
                f"The model returned an invalid confidence for '{task_name}'. "
                "Please check the loaded checkpoint."
            )

        probabilities = task.get("probabilities")

        if not isinstance(probabilities, dict) or not probabilities:
            raise RuntimeError(
                f"The model returned invalid class probabilities for '{task_name}'."
            )

        for value in probabilities.values():
            try:
                valid = math.isfinite(float(value))
            except (TypeError, ValueError):
                valid = False

            if not valid:
                raise RuntimeError(
                    f"The model returned invalid class probabilities for '{task_name}'. "
                    "Please check the loaded checkpoint."
                )

    return result


def format_label(label: str) -> str:
    """Convert an API label into a presentation-friendly label."""
    return label.replace("_", " ").strip().title()


TASK_TITLES = {
    "misinfo": "Misinformation",
    "urgency": "Urgency",
    "humanitarian": "Humanitarian category",
}

# The order tasks are shown in, misinfo first. Any task the API returns that is not
# listed here is still displayed, after these.
TASK_ORDER = ("misinfo", "urgency", "humanitarian")


def ordered_task_names(tasks: dict[str, Any]) -> list[str]:
    known = [name for name in TASK_ORDER if tasks.get(name) is not None]
    extra = [name for name in tasks if name not in TASK_ORDER and tasks[name] is not None]
    return known + extra


def display_result(result: dict[str, Any]) -> None:
    """Display the task predictions available from the selected checkpoint."""
    tasks = result["tasks"]
    task_names = ordered_task_names(tasks)

    st.subheader("Predicted labels")
    unavailable = [TASK_TITLES[name] for name in ("urgency", "humanitarian") if tasks.get(name) is None]
    if unavailable:
        st.caption("Not available for this checkpoint: " + ", ".join(unavailable))

    label_columns = st.columns(len(task_names))
    for column, task_name in zip(label_columns, task_names):
        task = tasks[task_name]
        title = TASK_TITLES.get(task_name, format_label(task_name))
        label = format_label(str(task["label"]))
        confidence = float(task["confidence"])
        column.metric(title, label, f"{confidence:.1%} confidence")

    st.subheader("Class probabilities")

    for task_name in task_names:
        task = tasks[task_name]
        title = TASK_TITLES.get(task_name, format_label(task_name))

        st.markdown(f"**{title}**")
        for probability_label, probability in task["probabilities"].items():
            readable_label = format_label(str(probability_label))
            probability_value = float(probability)
            st.caption(f"{readable_label}: {probability_value:.1%}")
            st.progress(min(max(probability_value, 0.0), 1.0))

    st.caption(
        "This result is produced by an AI model and should be verified against "
        "official emergency-service information."
    )

    with st.expander("View technical response"):
        st.json(result)


def main() -> None:
    """Render the Streamlit demonstration interface."""
    st.set_page_config(
        page_title="FireFusion Misinformation Detection",
        page_icon="🔥",
        layout="centered",
    )

    st.title("🔥 FireFusion")
    st.header("Bushfire Misinformation Detection")
    st.write(
        "Enter a bushfire-related social media claim to analyse whether it may "
        "contain misinformation."
    )

    if "claim_text" not in st.session_state:
        st.session_state.claim_text = ""

    st.subheader("Example claims")
    sample_columns = st.columns(len(SAMPLE_CLAIMS))

    for column, (button_label, sample_text) in zip(
        sample_columns,
        SAMPLE_CLAIMS.items(),
    ):
        if column.button(button_label, use_container_width=True):
            st.session_state.claim_text = sample_text

    claim = st.text_area(
        "Claim or social media post",
        key="claim_text",
        height=150,
        placeholder="Paste a bushfire-related claim here...",
    )

    api_url = os.getenv("FIREFUSION_MISINFORMATION_API_URL", DEFAULT_API_URL)

    if st.button(
        "Analyse claim",
        type="primary",
        use_container_width=True,
    ):
        try:
            with st.spinner("Analysing the claim..."):
                result = analyse_claim(claim, api_url=api_url)
            display_result(result)
        except (ValueError, ConnectionError, RuntimeError) as exc:
            st.error(str(exc))

    with st.sidebar:
        st.subheader("Demo information")
        st.write("Model: DeBERTa classifier (single-task or multi-task)")
        st.write("Tasks: Misinformation · Urgency and humanitarian category when supported")
        st.write("API server:")
        st.code("localhost:8080", language=None)
        st.write("Prediction endpoint:")
        st.code("/predict/misinformation", language=None)


if __name__ == "__main__":
    main()
