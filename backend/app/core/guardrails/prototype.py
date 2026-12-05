"""PROTOTYPE input/output guardrails (owner: Abi): keyword matching for en,
Tamil script and romanized Tamil with predefined safe responses from
configs/prompts/safety_prototype.json. NOT clinically validated safeguards."""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.core.contracts.schemas import ResolvedLanguage, SafetyResult

CONFIG = Path(__file__).resolve().parents[4] / "configs" / "prompts" / "safety_prototype.json"
OK = SafetyResult(flagged=False, category="none", action="none")


class PrototypeGuardrails:
    def __init__(self, config_path: Path = CONFIG):
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        self.patterns = {k: [p.lower() for p in v] for k, v in cfg["patterns"].items()}
        self.output_block = [re.compile(p, re.I) for p in cfg["output_block_patterns"]]
        self.responses = cfg["responses"]

    def check_input(self, text: str, language: ResolvedLanguage) -> SafetyResult:
        t = text.lower()
        if any(p in t for p in self.patterns["self_harm"]):
            return SafetyResult(flagged=True, category="self_harm", action="crisis_support")
        if any(p in t for p in self.patterns["clinical_advice"]):
            return SafetyResult(flagged=True, category="clinical_advice", action="safe_fallback")
        return OK

    def check_output(self, text: str, language: ResolvedLanguage) -> SafetyResult:
        if any(r.search(text) for r in self.output_block):
            return SafetyResult(flagged=True, category="clinical_advice", action="safe_fallback")
        return self.check_input(text, language) if self.check_input(text, language).category == "self_harm" else OK

    def safe_response(self, action: str, language: ResolvedLanguage) -> str:
        return self.responses["crisis_support" if action == "crisis_support" else "clinical_advice"][language.value]
