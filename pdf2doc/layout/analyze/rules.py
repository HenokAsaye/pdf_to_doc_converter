"""Attach horizontal rules to the paragraphs they underline."""

from __future__ import annotations

from pdf2doc.layout.config import LayoutConfig
from pdf2doc.layout.model import LINE_DESCENT, MAX_BORDER_SPACE, Paragraph, Rule, RuleBlock


def attach_rules(
    paragraphs: list[Paragraph],
    rules: list[Rule],
    left: float,
    right: float,
    config: LayoutConfig,
) -> list[RuleBlock]:
    """Turn wide rules into bottom borders of the paragraph just above them;
    rules with nothing close above become standalone rule blocks."""
    standalone = []
    for rule in sorted(rules, key=lambda r: r.y):
        if rule.x1 - rule.x0 < config.min_rule_width * (right - left):
            continue
        above = [p for p in paragraphs if p.rows[-1].baseline <= rule.y]
        owner = max(above, key=lambda p: p.last_baseline, default=None)
        if (
            owner is not None
            and owner.border is None
            and rule.y - owner.last_baseline <= config.rule_attach_distance * owner.size
        ):
            owner.border = rule
            bottom = owner.last_baseline + LINE_DESCENT * owner.line_pitch
            space = rule.y - bottom - rule.thickness / 2
            owner.border_space = float(round(min(max(space, 0.0), MAX_BORDER_SPACE)))
        else:
            standalone.append(RuleBlock(rule, max(0.0, rule.x0 - left), max(0.0, right - rule.x1)))
    return standalone
