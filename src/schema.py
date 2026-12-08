"""Pydantic v2 schemas and shared rule definitions for i18n & RTL QA reports."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Severity(str, Enum):
    """Severity levels for localization and RTL layout defects."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class DefectCategory(str, Enum):
    """Logical QA categories across locale and DOM validation rules."""

    LOCALE_PARITY = "locale_parity"
    PLACEHOLDER = "placeholder"
    PLURALIZATION = "pluralization"
    UNTRANSLATED = "untranslated"
    TEXT_EXPANSION = "text_expansion"
    RTL_ATTRIBUTES = "rtl_attributes"
    NON_LOGICAL_CSS = "non_logical_css"
    DIRECTIONAL_LAYOUT = "directional_layout"
    OVERFLOW_RISK = "overflow_risk"
    AI_SEMANTIC_QA = "ai_semantic_qa"


class RuleSpec(BaseModel):
    """Metadata describing a single QA rule in RULES.md."""

    model_config = ConfigDict(frozen=True)

    rule_id: str
    rule_name: str
    category: DefectCategory
    default_severity: Severity
    source: Literal["deterministic", "ai_assisted"]


RULE_REGISTRY: dict[str, RuleSpec] = {
    "R01": RuleSpec(
        rule_id="R01",
        rule_name="Baseline Key Parity & Value Completeness",
        category=DefectCategory.LOCALE_PARITY,
        default_severity=Severity.HIGH,
        source="deterministic",
    ),
    "R02": RuleSpec(
        rule_id="R02",
        rule_name="Interpolation Placeholder Integrity",
        category=DefectCategory.PLACEHOLDER,
        default_severity=Severity.CRITICAL,
        source="deterministic",
    ),
    "R03": RuleSpec(
        rule_id="R03",
        rule_name="CLDR Pluralization Completeness & Branch Consistency",
        category=DefectCategory.PLURALIZATION,
        default_severity=Severity.HIGH,
        source="deterministic",
    ),
    "R04": RuleSpec(
        rule_id="R04",
        rule_name="Untranslated Content & Target Script Verification",
        category=DefectCategory.UNTRANSLATED,
        default_severity=Severity.HIGH,
        source="deterministic",
    ),
    "R05": RuleSpec(
        rule_id="R05",
        rule_name="Text Expansion Overflow Budget (>40%)",
        category=DefectCategory.TEXT_EXPANSION,
        default_severity=Severity.MEDIUM,
        source="deterministic",
    ),
    "R06": RuleSpec(
        rule_id="R06",
        rule_name="Root Document lang & dir Attribute Compliance",
        category=DefectCategory.RTL_ATTRIBUTES,
        default_severity=Severity.CRITICAL,
        source="deterministic",
    ),
    "R07": RuleSpec(
        rule_id="R07",
        rule_name="Logical CSS Properties Over Physical Left/Right Rules",
        category=DefectCategory.NON_LOGICAL_CSS,
        default_severity=Severity.HIGH,
        source="deterministic",
    ),
    "R08": RuleSpec(
        rule_id="R08",
        rule_name="Mixed LTR/RTL Positioning, Floats & Bidi Isolation",
        category=DefectCategory.DIRECTIONAL_LAYOUT,
        default_severity=Severity.HIGH,
        source="deterministic",
    ),
    "R09": RuleSpec(
        rule_id="R09",
        rule_name="Fixed-Width UI Containers & Cross-Locale Overflow Risk",
        category=DefectCategory.OVERFLOW_RISK,
        default_severity=Severity.HIGH,
        source="deterministic",
    ),
    "R10": RuleSpec(
        rule_id="R10",
        rule_name="AI-Assisted Semantic Fidelity, Cultural QA & Automated Repair",
        category=DefectCategory.AI_SEMANTIC_QA,
        default_severity=Severity.MEDIUM,
        source="ai_assisted",
    ),
}

_LOCALE_EXTS = {".json", ".yaml", ".yml"}
_TEMPLATE_EXTS = {".html", ".htm"}


class DefectLocation(BaseModel):
    """Pinpoints where a localization or RTL defect occurs with strict target mapping."""

    model_config = ConfigDict(extra="forbid")

    file: str = Field(..., description="Relative path to the inspected locale or template file.")
    locale: Optional[str] = Field(default=None, description="Target locale code, if applicable.")
    key_path: Optional[str] = Field(default=None, description="Exact dot-delimited locale key path.")
    selector: Optional[str] = Field(default=None, description="Exact CSS/DOM selector path.")
    line: Optional[int] = Field(default=None, ge=1, description="Best-effort 1-based line number.")
    canonical_target: Optional[str] = Field(
        default=None,
        description="Formatted reference such as 'ur.json -> checkout.discount' or 'dashboard.html -> div > main'.",
    )

    @model_validator(mode="after")
    def _validate_strict_location_mapping(self) -> "DefectLocation":
        suffix = Path(self.file).suffix.lower()
        filename = Path(self.file).name

        if suffix in _LOCALE_EXTS:
            if not self.key_path or not self.key_path.strip():
                raise ValueError(f"Locale defect in '{self.file}' must define a non-empty key_path.")
            if not self.canonical_target:
                self.canonical_target = f"{filename} -> {self.key_path}"
        elif suffix in _TEMPLATE_EXTS:
            if not self.selector or not self.selector.strip():
                raise ValueError(f"HTML/CSS defect in '{self.file}' must define a non-empty selector.")
            if not self.canonical_target:
                self.canonical_target = f"{filename} -> {self.selector}"
        elif not self.canonical_target and (self.key_path or self.selector):
            self.canonical_target = f"{filename} -> {self.key_path or self.selector}"
        return self


class Defect(BaseModel):
    """Structured defect entry emitted by deterministic or AI-assisted analyzers."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(..., description="Unique report-scoped defect identifier (e.g., DEF-0001).")
    rule_id: str = Field(..., pattern=r"^R(0[1-9]|10)$")
    rule_name: str
    category: DefectCategory
    severity: Severity
    source: Literal["deterministic", "ai_assisted"]
    message: str
    location: DefectLocation
    baseline_value: Optional[str] = None
    actual_value: Optional[str] = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    suggested_fix: Optional[str] = None
    repair_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    repair_mode: Optional[Literal["llm", "heuristic_fallback"]] = None


class PatchSnippet(BaseModel):
    """Copy-pasteable before -> after remediation snippet generated by analyzers/AI repair."""

    model_config = ConfigDict(extra="forbid")

    defect_id: str
    rule_id: str
    patch_type: Literal[
        "rtl_css",
        "translation",
        "html_attribute",
        "bidi_isolation",
        "container_sizing",
        "i18n_binding",
    ]
    file: str
    target: str
    before: str
    after: str
    preserved_variables: list[str] = Field(default_factory=list)
    tone_constraint: Optional[str] = None
    notes: Optional[str] = None


class ExpansionSimulationCase(BaseModel):
    """Result of simulating +35% text expansion inside a constrained HTML container."""

    model_config = ConfigDict(extra="forbid")

    file: str
    selector: str
    i18n_key: Optional[str] = None
    target_locale: str
    baseline_text: str
    baseline_chars: int = Field(ge=0)
    simulated_chars_35pct: int = Field(ge=0)
    actual_target_chars: Optional[int] = Field(default=None, ge=0)
    container_width_px: Optional[float] = None
    max_width_px: Optional[float] = None
    white_space_nowrap: bool = False
    overflow_hidden: bool = False
    simulated_width_px: float = Field(ge=0.0)
    actual_width_px: Optional[float] = Field(default=None, ge=0.0)
    overflows_at_35pct: bool = False
    overflows_actual: bool = False


class RTLSimulationCase(BaseModel):
    """Result of simulating RTL rendering (ur/ar) on an HTML template."""

    model_config = ConfigDict(extra="forbid")

    file: str
    target_locale: str
    declared_lang: Optional[str] = None
    declared_dir: Optional[str] = None
    has_dir_rtl: bool
    lang_matches_locale: bool
    unmirrored_arrows: list[str] = Field(default_factory=list)
    bidi_unisolated_selectors: list[str] = Field(default_factory=list)
    clipping_risk_selectors: list[str] = Field(default_factory=list)
    passed: bool
    notes: str


class SimulationSummary(BaseModel):
    """Combined visual text-expansion (+35% German) and RTL script simulation summary."""

    model_config = ConfigDict(extra="forbid")

    expansion_factor: float = 0.35
    expansion_target_locale: str = "de"
    expansion_cases_evaluated: int = Field(ge=0)
    expansion_overflow_count: int = Field(ge=0)
    expansion_cases: list[ExpansionSimulationCase] = Field(default_factory=list)
    rtl_locales_simulated: list[str] = Field(default_factory=list)
    rtl_cases_evaluated: int = Field(ge=0)
    rtl_issue_count: int = Field(ge=0)
    rtl_cases: list[RTLSimulationCase] = Field(default_factory=list)


class LocaleSummary(BaseModel):
    """Per-locale parity and defect rollup."""

    model_config = ConfigDict(extra="forbid")

    locale: str
    file: str
    format: Literal["json", "yaml"]
    direction: Literal["ltr", "rtl"]
    total_baseline_keys: int = Field(ge=0)
    present_keys: int = Field(ge=0)
    missing_keys: int = Field(ge=0)
    key_parity_pct: float = Field(ge=0.0, le=100.0)
    defect_count: int = Field(ge=0)
    defects_by_rule: dict[str, int] = Field(default_factory=dict)


class TemplateSummary(BaseModel):
    """Per-template DOM/RTL audit summary."""

    model_config = ConfigDict(extra="forbid")

    file: str
    declared_lang: Optional[str] = None
    declared_dir: Optional[str] = None
    i18n_keys_referenced: list[str] = Field(default_factory=list)
    defect_count: int = Field(ge=0)
    defects_by_rule: dict[str, int] = Field(default_factory=dict)


class AIRepairSummary(BaseModel):
    """Metadata describing AI-assisted QA, tone context, and variable guardrail checks."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["gemini", "openai", "heuristic_fallback", "disabled"]
    model: Optional[str] = None
    api_key_configured: bool
    tone_constraint: str = "concise, polite UI microcopy"
    defects_audited: int = Field(ge=0)
    repairs_generated: int = Field(ge=0)
    additional_ai_defects: int = Field(ge=0)
    variable_guardrail_checked: int = Field(default=0, ge=0)
    variable_guardrail_repaired: int = Field(default=0, ge=0)
    variable_guardrail_passed_pct: float = Field(default=100.0, ge=0.0, le=100.0)
    notes: str


class ReportSummary(BaseModel):
    """Aggregate QA metrics across all audited locales and HTML templates."""

    model_config = ConfigDict(extra="forbid")

    total_defects: int = Field(ge=0)
    deterministic_defects: int = Field(ge=0)
    ai_assisted_defects: int = Field(ge=0)
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_rule: dict[str, int] = Field(default_factory=dict)
    by_category: dict[str, int] = Field(default_factory=dict)
    overall_status: Literal["PASS", "WARN", "FAIL"]
    qa_score: float = Field(ge=0.0, le=100.0)


class ParityReport(BaseModel):
    """Top-level structured output artifact written to reports/*.json."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "2.0.0"
    generated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    baseline_locale: str
    baseline_file: str
    expansion_threshold: float = Field(default=0.40, gt=0.0)
    target_rtl_locales: list[str] = Field(default_factory=lambda: ["ar", "ur"])
    summary: ReportSummary
    locale_summaries: list[LocaleSummary] = Field(default_factory=list)
    template_summaries: list[TemplateSummary] = Field(default_factory=list)
    simulation: Optional[SimulationSummary] = None
    ai_repair: AIRepairSummary
    patches: list[PatchSnippet] = Field(default_factory=list)
    defects: list[Defect] = Field(default_factory=list)


def make_defect(
    *,
    defect_id: str,
    rule_id: str,
    message: str,
    location: DefectLocation,
    severity: Optional[Severity] = None,
    baseline_value: Optional[str] = None,
    actual_value: Optional[str] = None,
    metrics: Optional[dict[str, Any]] = None,
    suggested_fix: Optional[str] = None,
    repair_confidence: Optional[float] = None,
    repair_mode: Optional[Literal["llm", "heuristic_fallback"]] = None,
) -> Defect:
    """Construct a Defect using canonical metadata from RULE_REGISTRY."""
    spec = RULE_REGISTRY[rule_id]
    return Defect(
        id=defect_id,
        rule_id=spec.rule_id,
        rule_name=spec.rule_name,
        category=spec.category,
        severity=severity or spec.default_severity,
        source=spec.source,
        message=message,
        location=location,
        baseline_value=baseline_value,
        actual_value=actual_value,
        metrics=metrics or {},
        suggested_fix=suggested_fix,
        repair_confidence=repair_confidence,
        repair_mode=repair_mode,
    )
