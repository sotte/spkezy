import pytest
from spkezy.dictation import DictationConfig, load_dictation_config

pytestmark = pytest.mark.unit


def test_model_selection_respects_legacy_configuration_and_precedence() -> None:
    assert load_dictation_config({}) == DictationConfig()
    assert load_dictation_config({"dictation": {"backend": "nemotron"}}).model == "nemotron"
    config = load_dictation_config({"dictation": {"backend": "nemotron", "model": "cohere-nano"}})
    assert config.label == "cohere-nano clean"


@pytest.mark.parametrize(
    "section",
    [
        {"model": "other"},
        {"cohere-nano": {"style": "raw"}},
        {"parakeet-ultra": {"vocabulary": "test"}},
    ],
)
def test_invalid_selection_fails(section: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        load_dictation_config({"dictation": section})


def test_german_alias_matches_sharp_s_and_double_s() -> None:
    vocab = load_dictation_config(
        {"dictation": {"backend": "nemotron", "replacements": {"Straße": "road"}}}
    )
    assert vocab.correct("Straße STRASSE Straßen") == "road road Straßen"


def test_weighted_terms_override_plain_phrases_and_replacements_match_whole_words() -> None:
    vocab = load_dictation_config(
        {
            "dictation": {
                "backend": "nemotron",
                "phrases": ["NixOS", "Rematiq"],
                "boost": {"Rematiq": 2.5, "spkezy": 2},
                "replacements": {"ramatic": "Rematiq", "rematic": "Rematiq", "a.b": "ramatic"},
            }
        }
    )
    assert vocab.boost == {"NixOS": 1, "Rematiq": 2.5, "spkezy": 2}
    assert (
        vocab.correct("Ramatic, REMATIC! dramatic a.b axb")
        == "Rematiq, Rematiq! dramatic ramatic axb"
    )


@pytest.mark.parametrize("weight", [0, -1, 5.1, True, "2", float("nan")])
def test_invalid_boost_is_rejected(weight: object) -> None:
    with pytest.raises(ValueError, match="boost"):
        load_dictation_config({"dictation": {"backend": "nemotron", "boost": {"a": weight}}})


@pytest.mark.parametrize("aliases", [[], {"": "x"}, {"a": 2}, {"a": ""}])
def test_invalid_aliases_are_rejected(aliases: object) -> None:
    with pytest.raises(ValueError, match="replacements"):
        load_dictation_config({"dictation": {"backend": "nemotron", "replacements": aliases}})


@pytest.mark.parametrize("phrases", ["word", [3], [" "]])
def test_invalid_vocabulary_is_rejected(phrases: object) -> None:
    with pytest.raises(ValueError, match="phrases"):
        load_dictation_config({"dictation": {"backend": "nemotron", "phrases": phrases}})
