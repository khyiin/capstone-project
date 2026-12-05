"""Lightweight in-memory pagination.

Used where results must be scored/sorted in Python (e.g. suitability ranking)
before being split into pages. Mirrors the subset of the Flask-SQLAlchemy
pagination API that the ``pagination`` Jinja macro relies on.
"""
from __future__ import annotations


class SimplePage:
    def __init__(self, items, page: int, per_page: int, total: int):
        self.items = items
        self.page = page
        self.per_page = per_page
        self.total = total
        self.pages = max(1, (total + per_page - 1) // per_page)
        self.has_prev = page > 1
        self.has_next = page < self.pages
        self.prev_num = page - 1
        self.next_page = page + 1

    def iter_pages(self, left_edge=1, left_current=1, right_current=2, right_edge=1):
        last = 0
        for num in range(1, self.pages + 1):
            near_current = self.page - left_current <= num <= self.page + right_current
            near_edge = num <= left_edge or num > self.pages - right_edge
            if near_current or near_edge:
                if last + 1 != num:
                    yield None
                yield num
                last = num


def paginate(items, page: int, per_page: int) -> SimplePage:
    page = max(1, page or 1)
    total = len(items)
    start = (page - 1) * per_page
    return SimplePage(items[start:start + per_page], page, per_page, total)
