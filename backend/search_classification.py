"""Connect YouTube search results to the existing HarmLock ML predictor."""

import logging

from ml_service.inference import ModelLoadError, get_predictor

logger = logging.getLogger(__name__)

VALID_LABELS = {"Neither", "Low", "Moderate", "Severe"}


def classify_detection_result(result: dict) -> dict:
    """Classify retrieved comments and replies without changing original text."""

    predictor = get_predictor()

    total = 0
    classified = 0
    unclassified = 0
    model_unavailable = False

    for video in result.get("videos", []):
        video_total = 0
        video_classified = 0

        counts = {
            "Neither": 0,
            "Low": 0,
            "Moderate": 0,
            "Severe": 0,
            "Unclassified": 0,
        }

        items = (
            video.get("comments", [])
            + video.get("replies", [])
        )

        for comment in items:
            total += 1
            video_total += 1

            text = comment.get("commentText")

            comment["severity"] = "Unclassified"
            comment["confidence"] = None
            comment["probabilities"] = None
            comment["classificationStatus"] = "unclassified"

            if (
                not model_unavailable
                and isinstance(text, str)
                and text.strip()
            ):
                try:
                    prediction = predictor.predict(text)

                    severity = prediction.get("severity")

                    if (
                        prediction.get("success") is True
                        and severity in VALID_LABELS
                    ):
                        comment["severity"] = severity
                        comment["confidence"] = prediction.get("confidence")
                        comment["probabilities"] = prediction.get("probabilities")
                        comment["classificationStatus"] = "classified"

                except ModelLoadError:
                    model_unavailable = True
                    logger.warning("ML model unavailable during search.")

                except ValueError:
                    pass

                except Exception:
                    logger.warning("Comment classification failed.")

            severity = comment["severity"]
            counts[severity] += 1

            if comment["classificationStatus"] == "classified":
                classified += 1
                video_classified += 1
            else:
                unclassified += 1

        video["severityCounts"] = counts

        video["classifiedCommentCount"] = video_classified

        video["harmfulCommentCount"] = (
            counts["Low"]
            + counts["Moderate"]
            + counts["Severe"]
        )

        if video_total == 0:
            video["mlClassificationStatus"] = "no_comments"
        elif video_classified == video_total:
            video["mlClassificationStatus"] = "completed"
        elif video_classified == 0:
            video["mlClassificationStatus"] = "unavailable"
        else:
            video["mlClassificationStatus"] = "partial"

    result["classificationSummary"] = {
        "totalItems": total,
        "classifiedItems": classified,
        "unclassifiedItems": unclassified,
        "modelUnavailable": model_unavailable,
    }

    if total == 0:
        result["mlClassificationStatus"] = "no_comments"
    elif classified == total:
        result["mlClassificationStatus"] = "completed"
    elif classified == 0:
        result["mlClassificationStatus"] = "unavailable"
    else:
        result["mlClassificationStatus"] = "partial"

    return result
