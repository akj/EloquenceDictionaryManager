from __future__ import annotations

import pytest

from ecidic import (
	DictionaryEncodingError,
	Entry,
	EntryValidationError,
	Field,
	Slot,
	ValidationCode,
	WarningCode,
	entry_warnings,
	serialize_dictionary_bytes,
	validate_entry,
	validate_or_raise,
	validated_entry,
)


def codes(entry: Entry, slot: Slot = Slot.MAIN, language: str = "enu") -> list[ValidationCode]:
	return [issue.code for issue in validate_entry(entry, slot, language)]


@pytest.mark.parametrize(
	("entry", "expected"),
	[
		(Entry("", "value"), ValidationCode.EMPTY_KEY),
		(Entry("word", ""), ValidationCode.EMPTY_VALUE),
		(Entry("bad\tkey", "value"), ValidationCode.KEY_TAB),
		(Entry("word", "bad\tvalue"), ValidationCode.VALUE_TAB),
		(Entry("bad\nkey", "value"), ValidationCode.KEY_NEWLINE),
		(Entry("word", "bad\r\nvalue"), ValidationCode.VALUE_NEWLINE),
		(Entry("bad\0key", "value"), ValidationCode.KEY_NUL),
		(Entry("word", "bad\0value"), ValidationCode.VALUE_NUL),
	],
)
def test_mechanical_validation_catalog(entry: Entry, expected: ValidationCode) -> None:
	issues = validate_entry(entry, Slot.MAIN, "enu")

	assert issues[0].code is expected
	assert issues[0].message


@pytest.mark.parametrize(
	("entry", "expected"),
	[
		(Entry("two words", "value"), ValidationCode.MAIN_KEY_WHITESPACE),
		(Entry("win!", "value"), ValidationCode.MAIN_KEY_FINAL_PUNCTUATION),
	],
)
def test_exact_word_validation_catalog(entry: Entry, expected: ValidationCode) -> None:
	assert codes(entry) == [expected]


def test_exact_word_values_allow_text_annotations_and_structurally_valid_sprs() -> None:
	entry = Entry("quinoa", "ordinary text `0 and `[.1kwi.0nwa]")

	assert validate_entry(entry, Slot.MAIN, "enu") == ()


@pytest.mark.parametrize(
	("entry", "expected"),
	[
		(Entry("Win32", "word"), ValidationCode.ROOT_KEY_INVALID),
		(Entry("root", "two words"), ValidationCode.ROOT_VALUE_INVALID),
		(Entry("root", "word2"), ValidationCode.ROOT_VALUE_INVALID),
		(Entry("root", "`0 word"), ValidationCode.ROOT_VALUE_INVALID),
	],
)
def test_word_root_validation_catalog(entry: Entry, expected: ValidationCode) -> None:
	assert codes(entry, Slot.ROOT)[0] is expected


def test_word_root_allows_bare_word_or_bare_spr_and_is_stored_lowercase() -> None:
	assert validate_entry(Entry("Quinoa", "keenwah"), Slot.ROOT, "enu") == ()
	assert validate_entry(Entry("quinoa", "`[.1kwi.0nwa]"), Slot.ROOT, "enu") == ()
	assert validated_entry(Entry("Quinoa", "keenwah"), Slot.ROOT, "enu") == Entry(
		"quinoa",
		"keenwah",
	)


@pytest.mark.parametrize("key", ["j'accuse", "schoolma'am", "O'Neill"])
def test_word_root_allows_apostrophes_inside_the_word(key: str) -> None:
	assert validate_entry(Entry(key, "word"), Slot.ROOT, "enu") == ()


@pytest.mark.parametrize("key", ["'tis", "dogs'", "a''b", "'", "rock-n-roll"])
def test_word_root_rejects_apostrophes_at_the_edges_doubled_or_other_punctuation(key: str) -> None:
	issues = validate_entry(Entry(key, "word"), Slot.ROOT, "enu")

	assert [issue.code for issue in issues] == [ValidationCode.ROOT_KEY_INVALID]
	assert issues[0].message == (
		"Word roots can contain only letters, with apostrophes inside the word. "
		+ f'"{key}" cannot be a word root — for words with digits or symbols, use an Exact word entry.'
	)


@pytest.mark.parametrize(
	"key",
	[
		".Dr",
		"Dr..",
		"Dr'",
		"'Dr",
		"D''r",
		"Dr!",
		"D2",
		"two words",
		"-Dipl.",
		"Dipl.-",
		"Dipl.--Ing.",
		"Dipl.-.Ing.",
		"Dipl.-'Ing.",
		"&T",
		"A--B",
		"A/",
		"A&",
		"A/.",
		"A./B",
	],
)
@pytest.mark.parametrize("language", ["enu", "eng", "deu"])
def test_abbreviation_key_validation_catalog(key: str, language: str) -> None:
	assert codes(Entry(key, "doctor"), Slot.ABBREVIATION, language) == [
		ValidationCode.ABBREVIATION_KEY_INVALID,
	]
	assert entry_warnings(Entry(key, "doctor"), Slot.ABBREVIATION, language) == ()


@pytest.mark.parametrize("key", ["Dipl-Ing.", "Lt-Col", "km/h", "AT&T"])
@pytest.mark.parametrize("language", ["deu", "fra", "esp"])
def test_abbreviation_keys_with_other_hyphens_slashes_or_ampersands_are_invalid_outside_english(
	key: str,
	language: str,
) -> None:
	assert codes(Entry(key, "doctor"), Slot.ABBREVIATION, language) == [
		ValidationCode.ABBREVIATION_KEY_INVALID,
	]


@pytest.mark.parametrize(
	"value",
	["word2", "word!", "`[w3d]", " leading", "trailing ", "two  words", "two--words"],
)
def test_abbreviation_value_validation_catalog(value: str) -> None:
	assert codes(Entry("Dr.", value), Slot.ABBREVIATION) == [
		ValidationCode.ABBREVIATION_VALUE_INVALID,
	]


@pytest.mark.parametrize("key", ["Dr.", "e.g.", "approx", "O'Neill", "Dipl.-Ing.", "Dipl.-Psych", "u.-s.-w."])
def test_valid_abbreviation_key_forms(key: str) -> None:
	assert validate_entry(Entry(key, "plain words-separated"), Slot.ABBREVIATION, "enu") == ()


@pytest.mark.parametrize("language", ["deu", "fra", "esp"])
def test_hyphenated_abbreviation_keys_have_no_warning_outside_english(language: str) -> None:
	entry = Entry("Dipl.-Ing.", "Diplomingenieur")

	assert validate_entry(entry, Slot.ABBREVIATION, language) == ()
	assert entry_warnings(entry, Slot.ABBREVIATION, language) == ()


@pytest.mark.parametrize("key", ["Lt.-Col.", "Dipl.-Ing.", "Lt-Col", "km/h", "AT&T", "R&D-Abt."])
@pytest.mark.parametrize("language", ["enu", "eng"])
def test_english_abbreviation_keys_with_hyphens_slashes_or_ampersands_are_valid_but_warned(
	key: str,
	language: str,
) -> None:
	entry = Entry(key, "plain words")

	warnings = entry_warnings(entry, Slot.ABBREVIATION, language)

	assert validate_entry(entry, Slot.ABBREVIATION, language) == ()
	assert [(warning.code, warning.field) for warning in warnings] == [
		(WarningCode.ABBREVIATION_KEY_NEVER_MATCHES, Field.KEY),
	]
	assert warnings[0].message == (
		"Eloquence would never use this entry, because English abbreviations with a hyphen, slash "
		+ "or ampersand never match. Use an Exact word entry instead."
	)
	validate_or_raise(entry, Slot.ABBREVIATION, language)


@pytest.mark.parametrize("key", ["Lt.-Col.", "AT&T"])
def test_entries_that_fail_validation_have_no_warnings(key: str) -> None:
	entry = Entry(key, "two  words")

	assert codes(entry, Slot.ABBREVIATION) == [ValidationCode.ABBREVIATION_VALUE_INVALID]
	assert entry_warnings(entry, Slot.ABBREVIATION, "enu") == ()


@pytest.mark.parametrize(
	("entry", "expected"),
	[
		(Entry("a" * 128, "word"), []),
		(Entry("a" * 129, "word"), [ValidationCode.KEY_TOO_LONG]),
		(Entry("word", "a" * 512), []),
		(Entry("word", "a" * 513), [ValidationCode.VALUE_TOO_LONG]),
		(Entry("é" * 128, "word"), []),
		(Entry("é" * 129, "word"), [ValidationCode.KEY_TOO_LONG]),
		(Entry("漢" + "a" * 128, "word"), [ValidationCode.UNENCODABLE_CHARACTER]),
		(Entry("word", "漢" + "a" * 512), [ValidationCode.UNENCODABLE_CHARACTER]),
	],
)
def test_length_limits_count_encoded_bytes(entry: Entry, expected: list[ValidationCode]) -> None:
	assert codes(entry) == expected


def test_length_limit_messages_name_the_limit_and_the_length() -> None:
	issues = validate_entry(Entry("a" * 130, "a" * 600), Slot.MAIN, "enu")

	assert [(issue.code, issue.field, issue.message) for issue in issues] == [
		(
			ValidationCode.KEY_TOO_LONG,
			Field.KEY,
			"The word can be at most 128 characters long, but it has 130.",
		),
		(
			ValidationCode.VALUE_TOO_LONG,
			Field.VALUE,
			"The pronunciation can be at most 512 characters long, but it has 600.",
		),
	]


@pytest.mark.parametrize(
	("value", "expected"),
	[
		("`[abc", ValidationCode.SPR_UNCLOSED),
		("`[]", ValidationCode.SPR_EMPTY),
		("`[.1kwi nwa]", ValidationCode.SPR_WHITESPACE),
		("`[.abc]", ValidationCode.SPR_PRIMARY_STRESS_REQUIRED),
		("`[.1a.'b]", ValidationCode.SPR_QUOTE_INVALID),
		("`[.1a.'abc']", ValidationCode.SPR_QUOTE_INVALID),
	],
)
def test_spr_structure_validation_catalog(value: str, expected: ValidationCode) -> None:
	assert expected in codes(Entry("word", value), Slot.MAIN)


def test_spr_validation_does_not_check_language_specific_phoneme_legality() -> None:
	assert validate_entry(Entry("word", "`[.1ZZZ]"), Slot.MAIN, "enu") == ()


@pytest.mark.parametrize(
	"value",
	[
		"`[.1Ar.0min]",
		"say `[.1Ar.0min] twice",
		"em `0 box",
		"`00 ni",
		"`1 no",
		"`4 loud and `2 clear",
		"`ts1AOK `ts0",
		"`ts2ABC `ts0 text",
		"`ts1 abc `ts0def",
		"x`ts1 abc `ts0",
		"`ts3 Q `ts1 R `ts0",
		"plain `ts0",
	],
)
def test_exact_word_values_allow_phonetic_emphasis_and_spelling_codes(value: str) -> None:
	assert codes(Entry("word", value)) == []


@pytest.mark.parametrize(
	"value",
	[
		"`p20000 word",
		"`v1 word",
		"`vv0 word",
		"`l2 word",
		"`5 word",
		"`01 word",
		"`000 word",
		"`0word",
		"word `0",
		"word`0 box",
		"word`[.1a]",
		"`ts4 word `ts0",
		"`ts10 word `ts0",
		"`ts2ABC`ts0 text",
		"`ts1 abc`ts0",
		"`ts1 abc\xa0`ts0",
		"`1\xa0can",
		"word`ts0",
		"word `",
		"`",
		"``0 word",
		"`[.1a`v1]",
	],
)
def test_other_backquote_codes_are_invalid(value: str) -> None:
	issues = validate_entry(Entry("word", value), Slot.MAIN, "enu")

	assert [(issue.code, issue.field) for issue in issues] == [
		(ValidationCode.ANNOTATION_INVALID, Field.VALUE),
	]


@pytest.mark.parametrize("value", ["`ts1AOK", "`ts1 A `ts0 B `ts2 C", "`ts0 A `ts3 B"])
def test_spelling_mode_must_be_turned_off_before_the_value_ends(value: str) -> None:
	assert codes(Entry("word", value)) == [ValidationCode.SPELLING_MODE_UNCLOSED]


@pytest.mark.parametrize(
	("slot", "value"),
	[(Slot.ROOT, "`v1"), (Slot.ABBREVIATION, "`p100")],
)
def test_backquote_codes_are_checked_in_every_slot_even_without_a_word(slot: Slot, value: str) -> None:
	# Play new validates the pronunciation before the Word field is filled in, when the
	# slot's own value rule is skipped, so the annotation rule must still catch the code.
	assert codes(Entry("", value), slot) == [ValidationCode.EMPTY_KEY, ValidationCode.ANNOTATION_INVALID]


@pytest.mark.parametrize(
	("entry", "field"),
	[
		(Entry("漢", "word"), Field.KEY),
		(Entry("word", "漢"), Field.VALUE),
	],
)
def test_unencodable_characters_are_rejected_loudly(entry: Entry, field: Field) -> None:
	issues = validate_entry(entry, Slot.MAIN, "enu")
	encoding_issue = next(issue for issue in issues if issue.code is ValidationCode.UNENCODABLE_CHARACTER)

	assert encoding_issue.field is field
	assert "漢" in encoding_issue.message
	assert "Western encoding only" in encoding_issue.message
	with pytest.raises(EntryValidationError) as error:
		validate_or_raise(entry, Slot.MAIN, "enu")
	assert error.value.issue.code is ValidationCode.UNENCODABLE_CHARACTER


def test_serializer_never_replaces_or_strips_unencodable_text_even_without_validation() -> None:
	with pytest.raises(DictionaryEncodingError, match="漢"):
		_ = serialize_dictionary_bytes(
			[Entry("word", "漢")],
			"enu",
			Slot.MAIN,
			validate=False,
		)
