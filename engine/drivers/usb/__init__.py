"""Shared USB identifier helpers for peripheral RGB drivers."""

from engine.discovery.usb_ids import USB_VENDORS


def match_hid_candidates(
    hid_devices: list[dict],
    *,
    vids: tuple[int, ...],
    pids: tuple[int, ...] = (),
    usage_pages: tuple[int, ...] = (),
    usages: tuple[int, ...] = (),
    require_output_or_feature: bool = True,
) -> list[dict]:
    """Filter live HID descriptors conservatively by VID, optional PID, UsagePage, Usage, and report presence."""
    out: list[dict] = []
    for d in hid_devices or ():
        vid = int(d.get('vid', 0))
        pid = int(d.get('pid', 0))
        up = int(d.get('usage_page', 0))
        u = int(d.get('usage', 0))
        if vid not in vids:
            continue
        if pids and pid not in pids:
            continue
        if usage_pages and up not in usage_pages:
            continue
        if usages and u not in usages:
            continue
        if require_output_or_feature and int(d.get('output_len', 0)) <= 0 and int(d.get('feature_len', 0)) <= 0:
            continue
        out.append(d)
    return out


__all__ = ['USB_VENDORS', 'match_hid_candidates']
