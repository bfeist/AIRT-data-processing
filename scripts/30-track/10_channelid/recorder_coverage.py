"""Display physical reel coverage in the master workbook, outside processing decisions."""
from statistics import median

import mission_catalog as catalog

DAY = 86400
HOUR = 3600


def label_span(row, origin):
    date, start, stop = row[14:17]
    if None in (date, start, stop) or start == stop:
        return None
    return (round((date + start - origin) * DAY),
            round((date + stop + int(stop < start) - origin) * DAY))


def set_times(row, origin, start, stop):
    row[8:10] = [catalog.hms(start), catalog.hms(stop)]
    row[23:25] = [start, stop]
    row[17:19] = [origin + start / DAY, origin + stop / DAY]


def bounds(row, origin):
    """Keep transfer times on screen, but account for the whole physical reel."""
    label = label_span(row, origin)
    start, stop = row[23:25]
    if start is None or stop is None:
        first, last = row[19:21]
        if first and last and first < last and row[10] != "Quarantined":
            start, stop = (round((v - origin) * DAY) for v in (first, last))
            row[10] = "IRIG frame span"
        elif label:
            start, stop = label
            if row[10] == "Quarantined":
                row[22] = "Expected label window only. Wrong audio supplied. " + row[22]
            else:
                row[10] = "Label estimate"
        else:
            return None
        set_times(row, origin, start, stop)
    elif row[17:19] == [None, None]:
        row[17:19] = [origin + start / DAY, origin + stop / DAY]
    if label and label[0] < stop and start < label[1]:
        start, stop = min(start, label[0]), max(stop, label[1])
    return start, stop, row[1], row[7]


def gaps(spans):
    """Return uncovered intervals on each recorder across the joint observed span."""
    if not all(spans.values()):
        return
    left = min(a for group in spans.values() for a, *_ in group)
    right = max(b for group in spans.values() for _, b, *_ in group)
    for head, group in spans.items():
        prior = (left, left, "other recorder start", "")
        for current in sorted(group) + [(right, right, "other recorder end", "")]:
            if current[0] - prior[1] >= 8 * HOUR:
                yield head, prior, current
            if current[1] > prior[1]:
                prior = current


def estimated_count(seconds, typical, before, after):
    count = max(1, round(seconds / typical))
    # With alternating decks, two U (or two L) labels enclose an odd number of tapes.
    if before and after and before[-1] in "UL" and after[-1] in "UL":
        options = [n for n in range(1, count + 2)
                   if (n % 2 == 1) == (before[-1] == after[-1])
                   and 12 * HOUR <= seconds / n <= 18 * HOUR]
        if options:
            return min(options, key=lambda n: abs(seconds / n - typical))
    return max(count, -(-seconds // (18 * HOUR)))


def complete(records, origin):
    spans = {"HR1": [], "HR2": []}
    lengths = []
    for row in records:
        span = bounds(row, origin)
        if span and (row[7] or "")[:3] in spans:
            spans[row[7][:3]].append(span)
            label = label_span(row, origin)
            if label and 14 * HOUR <= label[1] - label[0] <= 18 * HOUR:
                lengths.append(label[1] - label[0])
    typical = median(lengths) if lengths else 16 * HOUR + 40 * 60
    extra = []
    for i, (head, before, after) in enumerate(gaps(spans), 1):
        start, stop = round(before[1]), round(after[0])
        count = estimated_count(stop - start, typical, before[3], after[3])
        edge = not (before[3] and after[3])
        cuts = [start] + [60 * round((start + (stop - start) * j / count) / 60)
                          for j in range(1, count)] + [stop]
        for j, (a, b) in enumerate(zip(cuts, cuts[1:]), 1):
            row = [None] * len(records[0])
            row[:2] = [records[0][0], f"Gap {head}-{i:02}.{j}"]
            row[5:8] = ["Unknown", "Inferred missing reel", head]
            row[10] = "Inferred edge" if edge else "Inferred gap"
            row[22] = (f"{before[2]} to {after[2]}. Estimated reel {j} of {count}. "
                       + ("Assumes both recorders ran. " if edge else "")
                       + "ID, deck and boundaries unconfirmed.")
            set_times(row, origin, a, b)
            extra.append(row)
    return sorted(records + extra, key=lambda r: (r[23] is None, r[23], r[7] or "", r[1]))
