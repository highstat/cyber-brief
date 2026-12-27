"""Monochrome button outlines for Vesper."""


def pill(p, x, y, w, h, dark=False):
    p.saveState()
    # Thin vector rim with a single reflected edge. No transparency, shadows or bitmaps.
    bottom = 840 - y - h
    p.setLineWidth(1)
    p.setStrokeGray(0.14 if dark else 0.55)
    p.setFillGray(0.09 if dark else 0.97)
    p.roundRect(x, bottom, w, h, h / 2, fill=1, stroke=1)
    p.setLineWidth(1.6)
    p.setLineCap(1)
    p.setStrokeGray(0.38 if dark else 1)
    r = h / 2 - 2.3
    if w > h:
        p.line(x + h / 2, bottom + h - 2.3, x + w - h / 2, bottom + h - 2.3)
    p.arc(x + 2.3, bottom + 2.3, x + 2.3 + 2 * r, bottom + h - 2.3, 90, 65)
    p.setLineWidth(1.4)
    p.setStrokeGray(0.21 if dark else 0.87)
    p.arc(x + w - 2.3 - 2 * r, bottom + 2.3, x + w - 2.3, bottom + h - 2.3, 280, 59)
    if w > h:
        p.line(x + h / 2, bottom + 2.3, x + w - h / 2, bottom + 2.3)
    p.restoreState()
