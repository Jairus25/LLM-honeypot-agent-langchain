def compute_force_graph_score(turns: int, p_scam_computed: float) -> float:
    """
    Dampens turn-1 false positives and floors mid-confidence reads once any
    real signal is present, so the LangGraph engagement edge (>= 0.70) fires
    on genuinely suspicious multi-turn behavior rather than noisy single reads.
    """
    if turns <= 1 and p_scam_computed < 0.70:
        return 0.15
    elif p_scam_computed >= 0.35:
        return 0.95
    return p_scam_computed