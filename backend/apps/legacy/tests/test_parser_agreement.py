"""
The two dump parsers must agree.

`tools/baseline/capture.py` carries its own copy of the parser on purpose: it
has to run on a machine with no Django and no virtualenv, so it cannot import
from `apps.legacy`. Duplication is the price of that, and this test is what
keeps the price honest.

If the two ever disagree about the same file, the baseline capture and the
migration are measuring different data — and every reconciliation between them
becomes meaningless without anyone noticing.
"""

import importlib.util
from pathlib import Path

import pytest

from apps.legacy import sqldump

BASELINE_CAPTURE = (
    Path(__file__).resolve().parents[4] / "tools" / "baseline" / "capture.py"
)

#: Shapes that have actually broken one parser or the other.
SAMPLE = """
CREATE TABLE `sessions` (
) ENGINE=InnoDB;
CREATE TABLE `student_fees_deposite` (
) ENGINE=InnoDB;
CREATE TABLE `contents` (
) ENGINE=InnoDB;
INSERT INTO `sessions` (`id`, `session`) VALUES (26, ' 2025'),(27, '2026-27');
INSERT INTO `student_fees_deposite` (`id`, `amount_detail`) VALUES
(1, '{"1":{"amount":"80","description":"paid; cleared"}}'),
(2, '{"1":{"amount":"100"}}');
INSERT INTO `contents` (`id`, `body`) VALUES
(1, '<a href="x">one),(two</a>'),(2, 'O\\'Brien');
"""


@pytest.fixture(scope="module")
def capture_module():
    if not BASELINE_CAPTURE.exists():
        pytest.skip(f"{BASELINE_CAPTURE} is not present")
    spec = importlib.util.spec_from_file_location("baseline_capture", BASELINE_CAPTURE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "table", ["sessions", "student_fees_deposite", "contents"]
)
def test_both_parsers_count_the_same_rows(capture_module, table):
    theirs = capture_module.count_rows(SAMPLE, table)
    ours = len(list(sqldump.rows(SAMPLE, table)))
    assert ours == theirs, (
        f"`{table}`: apps.legacy sees {ours} rows, tools/baseline sees {theirs}. "
        f"The baseline and the migration are reading different data."
    )


def test_both_parsers_find_the_same_tables(capture_module):
    assert sqldump.table_names(SAMPLE) == capture_module.table_names(SAMPLE)
