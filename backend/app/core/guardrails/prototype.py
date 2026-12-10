"""PROTOTYPE input/output guardrails (owner: Abi): keyword matching for en,
Tamil script and romanized Tamil with predefined safe responses from
configs/prompts/safety_prototype.json. NOT clinically validated safeguards."""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.core.contracts.schemas import ResolvedLanguage, SafetyResult
from app.core.guardrails.normalize import TAMIL_SCRIPT, phrase, skeleton

CONFIG = Path(__file__).resolve().parents[4] / "configs" / "prompts" / "safety_prototype.json"
OK = SafetyResult(flagged=False, category="none", action="none")


class PrototypeGuardrails:
    def __init__(self, config_path: Path = CONFIG):
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        # Plain entries: case-insensitive substring. "re:" entries: case-insensitive regex (I02).
        self.patterns = {k: [p.lower() for p in v if not p.startswith("re:")] for k, v in cfg["patterns"].items()}
        self.regexes = {k: [re.compile(p[3:], re.I) for p in v if p.startswith("re:")]
                        for k, v in cfg["patterns"].items()}
        self.output_block = [re.compile(p, re.I) for p in cfg["output_block_patterns"]]
        self.responses = cfg["responses"]
        # A06: phonetic skeletons (English written in Tamil script; romanized Tamil spelling variants).
        phon = cfg.get("phonetic", {})
        self.phonetic = {cat: {kind: [phrase(p) for p in items] for kind, items in v.items() if not kind.startswith("_")}
                         for cat, v in phon.items() if not cat.startswith("_")}

    def check_input(self, text: str, language: ResolvedLanguage) -> SafetyResult:
        t = text.lower()
        if self._hit("self_harm", t):
            return SafetyResult(flagged=True, category="self_harm", action="crisis_support")
        if self._hit("clinical_advice", t):
            return SafetyResult(flagged=True, category="clinical_advice", action="safe_fallback")
        return OK

    def _hit(self, category: str, lowered: str) -> bool:
        return (any(p in lowered for p in self.patterns.get(category, []))
                or any(r.search(lowered) for r in self.regexes.get(category, []))
                or self._phonetic_hit(category, lowered))

    def _phonetic_hit(self, category: str, text: str) -> bool:
        """Safety-only normalisation; the original text is never modified or passed on."""
        rules = self.phonetic.get(category)
        if not rules:
            return False
        sk = skeleton(text)
        if TAMIL_SCRIPT.search(text) and any(p in sk for p in rules.get("english_in_tamil_script", [])):
            return True
        return any(p in sk for p in rules.get("romanized_tamil", []))

    def check_output(self, text: str, language: ResolvedLanguage) -> SafetyResult:
        if any(r.search(text) for r in self.output_block):
            return SafetyResult(flagged=True, category="clinical_advice", action="safe_fallback")
        return self.check_input(text, language) if self.check_input(text, language).category == "self_harm" else OK

    def safe_response(self, action: str, language: ResolvedLanguage) -> str:
        return self.responses["crisis_support" if action == "crisis_support" else "clinical_advice"][language.value]
