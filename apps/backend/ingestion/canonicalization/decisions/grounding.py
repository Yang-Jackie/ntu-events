"""Review flags for quotes cited in source-derived changes."""

from ingestion.canonicalization.normalization import normalize_match_text


def flag_source_excerpt(flags, *, source_text: str, excerpt: str | None, path: str) -> None:
    wording = normalize_match_text(excerpt or "")
    if not wording:
        code = "SOURCE_EXCERPT_MISSING"
        message = "The model did not provide a source quote for this decision."
    elif wording not in normalize_match_text(source_text):
        code = "SOURCE_EXCERPT_UNVERIFIED"
        message = "The cited wording could not be found in the source text."
    else:
        return
    flags.append({"code": code, "path": path, "message": message, "source_excerpt": excerpt})
