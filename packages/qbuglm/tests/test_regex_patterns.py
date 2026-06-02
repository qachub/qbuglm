"""Tests for flexible regex patterns matching both indexed and bare identifiers."""

import re

from qbuglm.utils.regex_patterns import QASMPatterns


class TestSingleGatePattern:
    """SINGLE_GATE groups: (1)gate, (2)register, (3)index?"""

    def test_indexed_qubit(self):
        m = re.search(QASMPatterns.SINGLE_GATE, "  h q[0];")
        assert m is not None
        assert m.group(1) == "h"       # gate
        assert m.group(2) == "q"       # register
        assert m.group(3) == "0"       # index

    def test_bare_identifier(self):
        m = re.search(QASMPatterns.SINGLE_GATE, "  h _gate_q_0;")
        assert m is not None
        assert m.group(1) == "h"           # gate
        assert m.group(2) == "_gate_q_0"   # register
        assert m.group(3) is None          # no index

    def test_no_false_positive_on_declaration(self):
        assert re.search(QASMPatterns.SINGLE_GATE, "qubit[4] q;") is None


class TestRotationGatePattern:
    """ROTATION_GATE groups: (1)gate, (2)param, (3)register, (4)index?"""

    def test_indexed_qubit(self):
        m = re.search(QASMPatterns.ROTATION_GATE, "  rx(pi/4) q[0];")
        assert m is not None
        assert m.group(1) == "rx"    # gate
        assert m.group(2) == "pi/4"  # param
        assert m.group(3) == "q"     # register
        assert m.group(4) == "0"     # index

    def test_bare_identifier(self):
        m = re.search(QASMPatterns.ROTATION_GATE, "  rz(-pi/4) _gate_q_4;")
        assert m is not None
        assert m.group(1) == "rz"          # gate
        assert m.group(2) == "-pi/4"       # param
        assert m.group(3) == "_gate_q_4"   # register
        assert m.group(4) is None          # no index


class TestTwoQubitGatePattern:
    """TWO_QUBIT_GATE groups: (1)gate, (2)reg1, (3)idx1?, (4)reg2, (5)idx2?"""

    def test_indexed_qubits(self):
        m = re.search(QASMPatterns.TWO_QUBIT_GATE, "  cx q[0], q[1];")
        assert m is not None
        assert m.group(1) == "cx"  # gate
        assert m.group(2) == "q"   # register 1
        assert m.group(3) == "0"   # index 1
        assert m.group(4) == "q"   # register 2
        assert m.group(5) == "1"   # index 2

    def test_bare_identifiers(self):
        m = re.search(QASMPatterns.TWO_QUBIT_GATE, "  cx _gate_q_1, _gate_q_4;")
        assert m is not None
        assert m.group(1) == "cx"          # gate
        assert m.group(2) == "_gate_q_1"   # register 1
        assert m.group(3) is None          # no index 1
        assert m.group(4) == "_gate_q_4"   # register 2
        assert m.group(5) is None          # no index 2


class TestThreeQubitGatePattern:
    """THREE_QUBIT_GATE groups: (1)gate, (2)reg1, (3)idx1?, (4)reg2, (5)idx2?, (6)reg3, (7)idx3?"""

    def test_indexed_qubits(self):
        m = re.search(QASMPatterns.THREE_QUBIT_GATE, "  ccx q[0], q[1], q[2];")
        assert m is not None
        assert m.group(1) == "ccx"  # gate
        assert m.group(2) == "q"    # register 1
        assert m.group(3) == "0"    # index 1
        assert m.group(4) == "q"    # register 2
        assert m.group(5) == "1"    # index 2
        assert m.group(6) == "q"    # register 3
        assert m.group(7) == "2"    # index 3


class TestControlledRotationPattern:
    """CONTROLLED_ROTATION_GATE groups: (1)gate, (2)param, (3)reg1, (4)idx1?, (5)reg2, (6)idx2?"""

    def test_indexed_qubits(self):
        m = re.search(QASMPatterns.CONTROLLED_ROTATION_GATE, "  crz(pi/8) q[0], q[1];")
        assert m is not None
        assert m.group(1) == "crz"   # gate
        assert m.group(2) == "pi/8"  # param
        assert m.group(3) == "q"     # register 1
        assert m.group(4) == "0"     # index 1
        assert m.group(5) == "q"     # register 2
        assert m.group(6) == "1"     # index 2

    def test_bare_identifiers(self):
        m = re.search(QASMPatterns.CONTROLLED_ROTATION_GATE, "  crz(pi/8) _gate_q_0, _gate_q_1;")
        assert m is not None
        assert m.group(1) == "crz"         # gate
        assert m.group(2) == "pi/8"        # param
        assert m.group(3) == "_gate_q_0"   # register 1
        assert m.group(4) is None          # no index 1
        assert m.group(5) == "_gate_q_1"   # register 2
        assert m.group(6) is None          # no index 2


class TestWordBoundary:
    def test_single_gate_no_substring_match_ch(self):
        """'ch q[0];' must NOT match SINGLE_GATE as 'h'."""
        m = re.search(QASMPatterns.SINGLE_GATE, "ch q[0];")
        assert m is None

    def test_two_qubit_gate_dcx_not_cx(self):
        """'dcx q[0], q[1];' must match TWO_QUBIT_GATE as 'dcx', not 'cx'."""
        m = re.search(QASMPatterns.TWO_QUBIT_GATE, "dcx q[0], q[1];")
        assert m is not None
        assert m.group(1) == "dcx"

    def test_three_qubit_gate_ccx_not_cx(self):
        """'ccx q[0], q[1], q[2];' must not match TWO_QUBIT_GATE as 'cx'."""
        m = re.search(QASMPatterns.TWO_QUBIT_GATE, "ccx q[0], q[1], q[2];")
        if m is not None:
            assert m.group(1) != "cx"

    def test_controlled_rotation_crx_not_rx(self):
        """'crx(pi/4) q[0], q[1];' must NOT match ROTATION_GATE as 'rx'."""
        m = re.search(QASMPatterns.ROTATION_GATE, "crx(pi/4) q[0], q[1];")
        assert m is None


class TestTabSeparator:
    def test_single_gate_tab(self):
        m = re.search(QASMPatterns.SINGLE_GATE, "h\tq[0];")
        assert m is not None
        assert m.group(1) == "h"


class TestMeasureStmt:
    def test_matches_assignment_form(self):
        assert re.search(QASMPatterns.MEASURE_STMT, "meas[0] = measure q[0];")

    def test_matches_arrow_form(self):
        assert re.search(QASMPatterns.MEASURE_STMT, "measure q[0] -> c[0];")
