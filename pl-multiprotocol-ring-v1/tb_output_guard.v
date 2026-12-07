`timescale 1ns/1ps
module tb_output_guard;
 reg clk=0,rstn=0,permit_raw=0;
 reg [31:0] control=0;
 wire allow;
 wire [31:0] status;
 output_guard #(.WATCHDOG_CYCLES(12),.STABLE_CYCLES(4)) dut(.clk(clk),.rstn(rstn),.permit_raw(permit_raw),.control(control),.allow(allow),.status(status));
 always #5 clk=~clk;
 initial begin
  repeat(2)@(negedge clk);rstn=1;control=32'h53414600;
  repeat(10)@(negedge clk);if(allow)$fatal(1,"permit low");
  permit_raw=1;repeat(10)@(negedge clk);if(allow)$fatal(1,"stale arm");
  control=0;repeat(2)@(negedge clk);control=32'h53414600;
  repeat(2)@(negedge clk);if(!allow)$fatal(1,"arm");
  repeat(5)@(negedge clk);control=32'h53414601;
  repeat(5)@(negedge clk);if(!allow)$fatal(1,"heartbeat");
  #1;permit_raw=0;#1;if(allow)$fatal(1,"asynchronous cutoff");
  permit_raw=1;repeat(10)@(negedge clk);if(allow)$fatal(1,"automatic rearm");
  control=0;repeat(2)@(negedge clk);control=32'h53414600;
  repeat(2)@(negedge clk);if(!allow)$fatal(1,"second arm");
  repeat(14)@(negedge clk);if(allow)$fatal(1,"watchdog");
  control=32'h53414601;repeat(3)@(negedge clk);if(allow)$fatal(1,"heartbeat rearm");
  control=0;repeat(2)@(negedge clk);control=32'h53414600;
  repeat(2)@(negedge clk);if(!allow)$fatal(1,"rearm");
  control=32'hdeadbeef;repeat(2)@(negedge clk);if(allow)$fatal(1,"bad command");
  $display("PL_GUARD_RTL_PASS async_cutoff watchdog no_auto_rearm");
  $finish;
 end
endmodule
