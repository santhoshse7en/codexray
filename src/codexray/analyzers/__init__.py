"""Analyzer adapters package."""

__all__ = ["AnalysisContext", "Analyzer"]


def __getattr__(name: str):
    if name in {"AnalysisContext", "Analyzer"}:
        from codexray.analyzers.base import AnalysisContext, Analyzer

        return {"AnalysisContext": AnalysisContext, "Analyzer": Analyzer}[name]
    raise AttributeError(name)
