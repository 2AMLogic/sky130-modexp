"""Hand-counted fst2vcd fixture. Run with python3 test_power_activity.py."""

import io
import unittest

from power_activity import instance_pins, measure, pin_overrides

DEF = """
NETS 3 ;
  - in ( PIN in ) ( u A ) + USE SIGNAL ;
  - n ( u Y )
    ( v D ) + USE SIGNAL + ROUTED met1 ( 10 20 ) ( * 30 ) ;
  - clk ( PIN clk ) ( v CLK ) + USE CLOCK ;
END NETS
"""

VCD = """$timescale
    1ps
$end
$scope module modexp $end
$var wire 1 ! in $end
$scope module u $end
$var wire 1 ! A $end
$var wire 1 ab Y $end
$var wire 1 # internal $end
$upscope $end
$scope module v $end
$var wire 1 ab D $end
$upscope $end
$upscope $end
$enddefinitions $end
#0
$dumpvars
x!
1ab
$end
#5
0!
#10
0ab
#14
1ab
#17
0ab
#30
1ab
1!
"""


class PowerActivityTest(unittest.TestCase):
    def test_connected_pins_and_window(self):
        signals, clocks = instance_pins(DEF)
        self.assertEqual(signals, {"u/A", "u/Y", "v/D"})
        self.assertEqual(clocks, {"v/CLK"})
        # [10,30) covers two periods. The Y/D alias falls at the left
        # boundary, then spends 3 ps high. Events at the end are excluded.
        counts = measure(io.StringIO(VCD), signals, 10, 30)
        self.assertEqual(counts, {"u/A": (0, 0), "u/Y": (3, 3), "v/D": (3, 3)})
        self.assertCountEqual(
            pin_overrides(counts, 20, 10),
            [
                {"pins": ["u/A"], "activity": 0, "duty": 0},
                {"pins": ["u/Y", "v/D"], "activity": 1.5, "duty": 0.15},
            ],
        )

    def test_initial_value_and_tail(self):
        self.assertEqual(measure(io.StringIO(VCD), {"u/Y"}, 7, 16), {"u/Y": (2, 5)})

    def test_missing_def_pin(self):
        with self.assertRaisesRegex(ValueError, "u/Z"):
            measure(io.StringIO(VCD), {"u/Z"}, 10, 30)

    def test_bad_def(self):
        for layout in (DEF.replace("NETS 3", "NETS 4"), DEF.replace("v D", "v")):
            with self.subTest(layout=layout), self.assertRaises(ValueError):
                instance_pins(layout)

    def test_bad_trace(self):
        for dump in (
            VCD.replace("1ps", "1ns"),
            VCD.replace("1ab\n#17", "zab\n#17"),
            VCD.replace("#30", "#25"),
            VCD.replace("#17", "#13"),
            VCD.replace("0!", "x!"),
        ):
            with self.subTest(dump=dump), self.assertRaises(ValueError):
                measure(io.StringIO(dump), {"u/A", "u/Y"}, 10, 30)


if __name__ == "__main__":
    unittest.main()
