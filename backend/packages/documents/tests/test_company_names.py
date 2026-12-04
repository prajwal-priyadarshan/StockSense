from stocksense_documents.companies import CompanyNames

NAMES = CompanyNames(
    {
        "INFY": ("Infosys Limited",),
        "M&M": ("Mahindra & Mahindra Limited",),
        "TITAN": ("Titan Company Limited",),
    }
)


def test_a_filing_is_matched_to_the_company_that_filed_it() -> None:
    assert NAMES.filer("Infosys Limited") == "INFY"
    assert NAMES.filer("INFOSYS LTD.") == "INFY"
    assert NAMES.filer("Mahindra and Mahindra Limited") == "M&M"


def test_a_company_with_a_similar_name_is_not_taken_for_one_in_the_universe() -> None:
    assert NAMES.filer("Infosys BPM Limited") is None
    assert NAMES.filer("Mahindra & Mahindra Financial Services Limited") is None
    assert NAMES.filer("Titan Biotech Limited") is None


def test_news_text_is_matched_on_the_full_name_without_the_legal_ending() -> None:
    assert NAMES.mentioned("Shares of Titan Company rose after the update") == ["TITAN"]
    assert NAMES.mentioned("A titan of the industry retires") == []
    assert NAMES.mentioned("Infosys and Mahindra & Mahindra announced a tie-up") == ["INFY", "M&M"]


def test_every_universe_symbol_has_a_company_name() -> None:
    from pathlib import Path

    from stocksense_documents.companies import load_company_names

    universes = Path(__file__).resolve().parents[3] / "universes"
    symbols = set((universes / "nifty50.txt").read_text().split())
    names = load_company_names(universes / "company_names.csv")
    assert symbols <= set(names.symbols)
