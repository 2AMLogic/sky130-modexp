// Functional model of the sky130_fd_sc_hd tie cell, read beside the gate
// netlist by request-rtl-vs-synth.json and request-rtl-vs-as-built.json.
//
// Both netlists tie four nets low with conb_1 instances. Two of them drive
// only mm_m1[17:16], a wire nothing else in the netlist reads, and klt's
// side preparation runs `opt_clean` before `flatten`, which removes a
// liberty-modelled cell whose output is unread and leaves those two bits
// undriven (klayout-tools#12421). `(* keep *)` makes `opt_clean` keep every
// instance, so the bits are driven when the pairs are formed. The requests
// name the liberty as `liberty_fallback`, which is read after the sources
// and supplies every other cell, so this definition is the one that is used.
//
// The values are the liberty's own: HI is 1, LO is 0.

(* keep *)
module sky130_fd_sc_hd__conb_1 (HI, LO);
  output HI;
  output LO;
  assign HI = 1'b1;
  assign LO = 1'b0;
endmodule
