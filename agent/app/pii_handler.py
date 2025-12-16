"""
PII Handler using Microsoft Presidio
Detects and redacts personally identifiable information from text.
"""

import logging
from typing import Any

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig

logger = logging.getLogger(__name__)


class PIIHandler:
    """Handles PII detection and redaction using Microsoft Presidio."""

    # Supported entity types
    ENTITY_TYPES = [
        "PERSON",
        "EMAIL_ADDRESS",
        "PHONE_NUMBER",
        "CREDIT_CARD",
        "US_SSN",
        "US_BANK_NUMBER",
        "IBAN_CODE",
        "IP_ADDRESS",
        "LOCATION",
        "DATE_TIME",
        "NRP",  # Nationality, Religious or Political group
        "MEDICAL_LICENSE",
        "URL",
    ]

    def __init__(
        self,
        default_entities: list[str] | None = None,
        score_threshold: float = 0.5,
        anonymize_action: str = "replace"
    ):
        """
        Initialize the PII Handler.

        Args:
            default_entities: List of entity types to detect. Defaults to common PII types.
            score_threshold: Minimum confidence score to consider a detection valid (0-1).
            anonymize_action: How to handle detected PII:
                - "replace": Replace with entity type (e.g., "<PERSON>")
                - "hash": Replace with hash of original value
                - "mask": Replace with asterisks
                - "redact": Remove completely
        """
        self.score_threshold = score_threshold
        self.anonymize_action = anonymize_action

        # Default entities to detect
        self.default_entities = default_entities or [
            "PERSON",
            "EMAIL_ADDRESS",
            "PHONE_NUMBER",
            "CREDIT_CARD",
            "US_SSN",
            "IP_ADDRESS",
            "LOCATION",
        ]

        # Initialize the NLP engine with spaCy
        try:
            configuration = {
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
            }
            provider = NlpEngineProvider(nlp_configuration=configuration)
            nlp_engine = provider.create_engine()

            # Initialize the analyzer with NLP engine
            self.analyzer = AnalyzerEngine(nlp_engine=nlp_engine)
            logger.info("Presidio Analyzer initialized with spaCy NLP engine")

        except Exception as e:
            logger.warning(f"Failed to initialize spaCy NLP engine: {e}")
            logger.info("Falling back to pattern-based recognition only")
            self.analyzer = AnalyzerEngine()

        # Initialize the anonymizer
        self.anonymizer = AnonymizerEngine()

    def analyze(
        self,
        text: str,
        entities: list[str] | None = None,
        language: str = "en"
    ) -> list[dict[str, Any]]:
        """
        Analyze text for PII entities.

        Args:
            text: Text to analyze.
            entities: Entity types to detect (uses default if not specified).
            language: Language code for analysis.

        Returns:
            List of detected entities with type, start, end, and confidence score.
        """
        entities_to_detect = entities or self.default_entities

        try:
            results = self.analyzer.analyze(
                text=text,
                entities=entities_to_detect,
                language=language,
                score_threshold=self.score_threshold
            )

            return [
                {
                    "entity_type": result.entity_type,
                    "start": result.start,
                    "end": result.end,
                    "score": result.score,
                    "text": text[result.start:result.end]
                }
                for result in results
            ]

        except Exception as e:
            logger.error(f"Error analyzing text for PII: {e}")
            return []

    def redact(
        self,
        text: str,
        entities: list[str] | None = None,
        language: str = "en",
        action: str | None = None
    ) -> tuple[str, list[dict[str, Any]]]:
        """
        Detect and redact PII from text.

        Args:
            text: Text to redact PII from.
            entities: Entity types to redact (uses default if not specified).
            language: Language code for analysis.
            action: Override the default anonymize action.

        Returns:
            Tuple of (redacted_text, list_of_detected_entities).
        """
        entities_to_detect = entities or self.default_entities
        action = action or self.anonymize_action

        try:
            # Analyze the text
            analyzer_results = self.analyzer.analyze(
                text=text,
                entities=entities_to_detect,
                language=language,
                score_threshold=self.score_threshold
            )

            if not analyzer_results:
                return text, []

            # Configure the anonymization operator
            if action == "replace":
                operators = {
                    "DEFAULT": OperatorConfig("replace", {"new_value": "<REDACTED>"})
                }
                # Use entity type as replacement
                for entity_type in entities_to_detect:
                    operators[entity_type] = OperatorConfig(
                        "replace",
                        {"new_value": f"<{entity_type}>"}
                    )
            elif action == "hash":
                operators = {"DEFAULT": OperatorConfig("hash", {"hash_type": "sha256"})}
            elif action == "mask":
                operators = {
                    "DEFAULT": OperatorConfig("mask", {
                        "masking_char": "*",
                        "chars_to_mask": 100,
                        "from_end": False
                    })
                }
            elif action == "redact":
                operators = {"DEFAULT": OperatorConfig("redact")}
            else:
                operators = {"DEFAULT": OperatorConfig("replace", {"new_value": "<REDACTED>"})}

            # Anonymize the text
            anonymized_result = self.anonymizer.anonymize(
                text=text,
                analyzer_results=analyzer_results,
                operators=operators
            )

            # Build the detection report
            detections = [
                {
                    "entity_type": result.entity_type,
                    "start": result.start,
                    "end": result.end,
                    "score": result.score,
                    "original_text": text[result.start:result.end]
                }
                for result in analyzer_results
            ]

            return anonymized_result.text, detections

        except Exception as e:
            logger.error(f"Error redacting PII: {e}")
            return text, []

    def has_pii(
        self,
        text: str,
        entities: list[str] | None = None,
        language: str = "en"
    ) -> bool:
        """
        Check if text contains PII.

        Args:
            text: Text to check.
            entities: Entity types to check for.
            language: Language code.

        Returns:
            True if PII is detected, False otherwise.
        """
        detections = self.analyze(text, entities, language)
        return len(detections) > 0

    def get_pii_summary(
        self,
        text: str,
        entities: list[str] | None = None,
        language: str = "en"
    ) -> dict[str, Any]:
        """
        Get a summary of PII found in text.

        Args:
            text: Text to analyze.
            entities: Entity types to detect.
            language: Language code.

        Returns:
            Summary with count by entity type and risk assessment.
        """
        detections = self.analyze(text, entities, language)

        # Count by entity type
        entity_counts: dict[str, int] = {}
        for detection in detections:
            entity_type = detection["entity_type"]
            entity_counts[entity_type] = entity_counts.get(entity_type, 0) + 1

        # Calculate risk level
        high_risk_entities = {"CREDIT_CARD", "US_SSN", "US_BANK_NUMBER", "IBAN_CODE"}
        medium_risk_entities = {"PERSON", "PHONE_NUMBER", "EMAIL_ADDRESS", "IP_ADDRESS"}

        risk_level = "low"
        if any(entity in entity_counts for entity in high_risk_entities):
            risk_level = "high"
        elif any(entity in entity_counts for entity in medium_risk_entities):
            risk_level = "medium"

        return {
            "has_pii": len(detections) > 0,
            "total_detections": len(detections),
            "entity_counts": entity_counts,
            "risk_level": risk_level,
            "detections": detections
        }


# Singleton instance for easy access
_pii_handler: PIIHandler | None = None


def get_pii_handler() -> PIIHandler:
    """Get or create the singleton PII handler instance."""
    global _pii_handler
    if _pii_handler is None:
        _pii_handler = PIIHandler()
    return _pii_handler


def redact_pii(text: str) -> str:
    """
    Convenience function to redact PII from text.

    Args:
        text: Text to redact PII from.

    Returns:
        Text with PII redacted.
    """
    handler = get_pii_handler()
    redacted_text, _ = handler.redact(text)
    return redacted_text
