`timescale 1ns/1ps
module tb_multi;
 reg clk=0,rstn=0;
 reg [31:0] command_i=0;
 reg [67:0] input_pins=0;
 wire [67:0] pin_output,pin_enable;
 wire [31:0] response_o,id_o,count_o;
 peripheral_core #(.CLOCKS_PER_US(1),.US_PER_MS(100)) dut(.clk(clk),.rstn(rstn),.command_i(command_i),.response_o(response_o),.id_o(id_o),.count_o(count_o),.pin_input(input_pins),.pin_output(pin_output),.pin_enable(pin_enable));
 always #5 clk=~clk;
 reg seq=0;
 reg [23:0] data;
 integer n=0,i;
 task send(input [3:0] op,input [6:0] ch,input [19:0] val,input [2:0] expected);
 begin
  @(negedge clk);seq=~seq;command_i={seq,op,ch,val};@(negedge clk);
  if(response_o[31]!==seq || response_o[27:24]!==op || response_o[30:28]!==expected)
   $fatal(1,"op %d ch %d val %h reply %h",op,ch,val,response_o);
  data=response_o[23:0];n=n+1;
 end endtask
 task clear;
 begin
  @(negedge clk);command_i=0;seq=0;@(negedge clk);
  if(pin_enable!==0 || dut.bus_busy!==0 || dut.running!==0 || response_o!==0)$fatal(1,"clear");
 end endtask
 task route4;
 begin
  send(12,0,0,0);send(12,1,1,0);send(12,2,2,0);send(12,3,3,0);send(12,4,1,0);
 end endtask
 initial begin
  repeat(3)@(negedge clk);if(id_o!==32'h4d555431 || pin_enable!==0)$fatal(1,"reset");
  rstn=1;route4();
  send(13,0,0,1);send(14,0,0,3);send(12,4,0,1);
  // GPIO and bus cannot run concurrently.
  send(1,67,1,0);send(4,67,20,0);send(5,4,8,0);send(6,0,0,0);
  send(13,0,20'h401b2,0);send(14,0,0,3);
  clear();route4();
  // SPI/UART dry loopback: sample role2 follows level role1, never drives pins.
  send(13,0,20'h401b2,0);send(13,0,20'h401b0,0);
  send(14,0,0,0);repeat(5)@(negedge clk);
  if(pin_enable!==0)$fatal(1,"dry drive");
  send(14,1,0,0);if(data!==24'h100002)$fatal(1,"result %h",data);
  send(15,0,0,0);if((data&4)!==4)$fatal(1,"loop high");
  send(15,0,1,0);if((data&4)!==0)$fatal(1,"loop low");
  send(15,0,2,1);
  clear();route4();
  // Virtual open drain, released SCL/SDA read high. Drive-high forced release.
  send(12,6,2,0);send(12,5,17,0);
  send(13,0,20'hc0130,0); // holds both low: wait will not complete; abort
  send(14,0,0,0);repeat(5)@(negedge clk);
  if(!dut.bus_busy || pin_enable!==0)$fatal(1,"wait/drive");
  send(14,3,0,0);send(14,1,0,0);if(data!==24'h300000)$fatal(1,"abort");
  clear();route4();
  // Physical-routing simulation only, no board drive.
  send(12,6,3,0);send(13,0,20'h3ff33,0);send(14,0,0,0);
  repeat(2)@(negedge clk);if(pin_enable!==0)$fatal(1,"open drain must never drive high");
  clear();route4();send(12,6,1,0);send(13,0,20'h3ffb2,0);
  send(14,0,0,0);repeat(2)@(negedge clk);
  if(pin_enable!==68'hb || pin_output!==68'h2)$fatal(1,"physical route");
  send(1,67,1,0);send(4,67,20,0);send(5,4,8,0);send(6,0,0,2);
  send(12,0,9,2);
  clear();
  // Duplicate route rejected.
  route4();send(12,1,0,0);send(13,0,20'h100,0);send(14,0,0,3);clear();
  // Hardware budget ends even when waiting for an absent edge.
  route4();send(12,5,68,0);send(13,0,20'h80100,0);send(14,0,0,0);
  repeat(100005)@(negedge clk);send(14,1,0,0);
  if(data!==24'h200000 || pin_enable!==0)$fatal(1,"budget %h",data);
  clear();
  $display("MUT1_RTL_PASS requests=%0d arbitration loopback open_drain abort timeout",n);
  $finish;
 end
endmodule
