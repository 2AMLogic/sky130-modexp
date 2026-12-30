// Empty definitions of the physical-only sky130_fd_sc_hd cells that
// gate-level/modexp_post_route.v instantiates and the liberty does not list
// (tap and fill cells: supply connections only, no signal pins, no logic).
// request-synth-vs-extracted.json reads this beside the netlist so that the
// design elaborates. The modules declare no ports, so an instance that
// connected a signal would still be an elaboration error.

module sky130_fd_sc_hd__fill_1 ();
endmodule

module sky130_fd_sc_hd__fill_2 ();
endmodule

module sky130_fd_sc_hd__fill_4 ();
endmodule

module sky130_fd_sc_hd__fill_8 ();
endmodule

module sky130_fd_sc_hd__tapvpwrvgnd_1 ();
endmodule
