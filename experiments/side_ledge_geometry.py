"""Replay the same edge geometry offline for recorded detours."""
from red_ledge import full_frame_candidate, ledge_boundary


def corroboration(evidence):
    """Offline count of distinct agreeing frames only; never used by pine."""
    samples=[m for m in evidence if m.get("eligible") and m.get("matches")]
    for i,a in enumerate(samples):
        for b in samples[i+1:]:
            if not (.18<=b["elapsed_s"]-a["elapsed_s"]<=1.2):
                continue
            if (abs(a["border_slope"]-b["border_slope"])<=.035 and
                    abs(a["border_x_at_y100"]-b["border_x_at_y100"])<=14):
                return True
    return False
