module per2_top(
 inout wire [14:0] DDR_0_addr,
 inout wire [2:0] DDR_0_ba,
 inout wire DDR_0_cas_n,
 inout wire DDR_0_ck_n,
 inout wire DDR_0_ck_p,
 inout wire DDR_0_cke,
 inout wire DDR_0_cs_n,
 inout wire [3:0] DDR_0_dm,
 inout wire [31:0] DDR_0_dq,
 inout wire [3:0] DDR_0_dqs_n,
 inout wire [3:0] DDR_0_dqs_p,
 inout wire DDR_0_odt,
 inout wire DDR_0_ras_n,
 inout wire DDR_0_reset_n,
 inout wire DDR_0_we_n,
 inout wire FIXED_IO_0_ddr_vrn,
 inout wire FIXED_IO_0_ddr_vrp,
 inout wire [53:0] FIXED_IO_0_mio,
 inout wire FIXED_IO_0_ps_clk,
 inout wire FIXED_IO_0_ps_porb,
 inout wire FIXED_IO_0_ps_srstb,
 inout wire [67:0] gpio
);
 wire [67:0] pin_input,pin_output,pin_enable;
 axi_control_wrapper core(
  .DDR_0_addr(DDR_0_addr),
  .DDR_0_ba(DDR_0_ba),
  .DDR_0_cas_n(DDR_0_cas_n),
  .DDR_0_ck_n(DDR_0_ck_n),
  .DDR_0_ck_p(DDR_0_ck_p),
  .DDR_0_cke(DDR_0_cke),
  .DDR_0_cs_n(DDR_0_cs_n),
  .DDR_0_dm(DDR_0_dm),
  .DDR_0_dq(DDR_0_dq),
  .DDR_0_dqs_n(DDR_0_dqs_n),
  .DDR_0_dqs_p(DDR_0_dqs_p),
  .DDR_0_odt(DDR_0_odt),
  .DDR_0_ras_n(DDR_0_ras_n),
  .DDR_0_reset_n(DDR_0_reset_n),
  .DDR_0_we_n(DDR_0_we_n),
  .FIXED_IO_0_ddr_vrn(FIXED_IO_0_ddr_vrn),
  .FIXED_IO_0_ddr_vrp(FIXED_IO_0_ddr_vrp),
  .FIXED_IO_0_mio(FIXED_IO_0_mio),
  .FIXED_IO_0_ps_clk(FIXED_IO_0_ps_clk),
  .FIXED_IO_0_ps_porb(FIXED_IO_0_ps_porb),
  .FIXED_IO_0_ps_srstb(FIXED_IO_0_ps_srstb),
  .pin_input(pin_input),.pin_output(pin_output),.pin_enable(pin_enable)
 );
 genvar g;
 generate for(g=0;g<68;g=g+1)begin:io
  if(g==66)begin:reserved
   IBUF #(.IOSTANDARD("LVCMOS33")) guard_input(.I(gpio[g]),.O(pin_input[g]));
  end else begin:bidirectional
   IOBUF #(.IOSTANDARD("LVCMOS33"),.DRIVE(4),.SLEW("SLOW")) pad(.I(pin_output[g]),.T(~pin_enable[g]),.O(pin_input[g]),.IO(gpio[g]));
  end
 end endgenerate
endmodule
