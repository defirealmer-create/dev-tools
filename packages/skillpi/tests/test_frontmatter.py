"""Frontmatter parser unit tests."""

from __future__ import annotations

from skillpi.frontmatter import parse_skill_md, parse_simple_mapping


def test_simple_name_description() -> None:
    text = "---\nname: demo\ndescription: Hello world\n---\n\n# Demo\n"
    fm = parse_skill_md(text)
    assert fm.error is None
    assert fm.fields["name"] == "demo"
    assert fm.fields["description"] == "Hello world"
    assert "# Demo" in fm.body


def test_folded_description() -> None:
    yaml_text = (
        "name: folded\n"
        "description: >\n"
        "  Keep research in investigate mode. Refuse buy/sell tips\n"
        "  and real-money recommendations.\n"
    )
    fields, err = parse_simple_mapping(yaml_text)
    assert err is None
    assert fields["name"] == "folded"
    assert "investigate mode" in fields["description"]
    assert "recommendations." in fields["description"]


def test_missing_frontmatter_fence() -> None:
    fm = parse_skill_md("# Just markdown\n")
    assert fm.error is not None
    assert "frontmatter" in fm.error.lower()


def test_unclosed_frontmatter() -> None:
    fm = parse_skill_md("---\nname: x\n")
    assert fm.error is not None
    assert "closed" in fm.error.lower()
