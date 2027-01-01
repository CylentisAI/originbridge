"""Whole-day durations in messages. Never parse or modify supplier evidence here."""


def days_en(count: int | str | None, qualifier: str = "") -> str:
    """Keep calendar, supplier and unqualified days distinct."""
    if count in (None, "—"):
        return "—"
    unit = "day" if count in (1, "1") else "days"
    return f"{count} {qualifier} {unit}" if qualifier else f"{count} {unit}"


def days_ar(count: int | str | None, *, calendar: bool = False, oblique: bool = False) -> str:
    """Use the dual after a preposition and the correct noun after a numeral.

    Only a standalone count of one or two can be expressed without digits.
    Preserve compound counts and zero. A missing value cannot imply same-day service.
    """
    if count in (None, "—"):
        return "—"
    if count in (1, "1"):
        return "يوم تقويمي واحد" if calendar else "يوم واحد"
    if count in (2, "2"):
        if oblique:
            return "يومين تقويميين" if calendar else "يومين"
        return "يومان تقويميان" if calendar else "يومان"
    end = abs(int(count)) % 100
    if 3 <= end <= 10:
        unit = "أيام تقويمية" if calendar else "أيام"
    elif 11 <= end <= 99:
        unit = "يوماً تقويمياً" if calendar else "يوماً"
    else:
        unit = "يوم تقويمي" if calendar else "يوم"
    return f"{count} {unit}"
