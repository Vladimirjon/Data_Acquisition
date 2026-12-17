"""Smoke tests verifying the package layout and module imports."""

import importlib

MODULES = (
    "books_scraping_ri",
    "books_scraping_ri.crawler",
    "books_scraping_ri.downloader",
    "books_scraping_ri.classical_scraper",
    "books_scraping_ri.llm_scraper",
    "books_scraping_ri.validation",
    "books_scraping_ri.corpus",
    "books_scraping_ri.retrieval",
    "books_scraping_ri.evaluation",
)


def test_package_and_modules_importable() -> None:
    for module_name in MODULES:
        module = importlib.import_module(module_name)
        assert module.__doc__, f"{module_name} is missing a module docstring"
