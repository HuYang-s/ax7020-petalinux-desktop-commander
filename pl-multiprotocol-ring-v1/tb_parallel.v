`timescale 1ns/1ps
module tb_parallel;
 reg clk=0,rstn=0;
 reg [31:0] command_i=0;
 reg [67:0] pin_input=0;
 wire [67:0] pin_output,pin_enable;
 wire [31:0] response_o,id_o,count_o;
 peripheral_core #(.CLOCKS_PER_US(1),.US_PER_MS(100)) dut(.clk(clk),.rstn(rstn),.command_i(command_i),.response_o(response_o),.id_o(id_o),.count_o(count_o),.pin_input(pin_input),.pin_output(pin_output),.pin_enable(pin_enable),.safety_control_i(32'd0),.safety_status_o());
 always #5 clk=~clk;
 reg seq=0;
 reg [23:0] data;
 integer n=0,i,j;
 task send(input [3:0] op,input [6:0] ch,input [19:0] val,input [2:0] expected);
 begin
  @(negedge clk);seq=~seq;command_i={seq,op,ch,val};repeat(2)@(negedge clk);
  if(response_o[31]!==seq || response_o[27:24]!==op || response_o[30:28]!==expected)
   $fatal(1,"op=%d ch=%d val=%h reply=%h",op,ch,val,response_o);
  data=response_o[23:0];n=n+1;
 end endtask
 task clear;
 begin
  @(negedge clk);command_i=0;seq=0;@(negedge clk);
  if(pin_enable!==0 || dut.busy!==0 || dut.running!==0 || response_o!==0)$fatal(1,"clear");
 end endtask
 task route4(input integer e,input integer start_pin);
 begin
  for(j=0;j<4;j=j+1)send(12,e*32+j,start_pin+j,0);
  send(12,e*32+4,1,0);
 end endtask
 initial begin
  repeat(3)@(negedge clk);if(id_o!==32'h4d555436 || pin_enable!==0)$fatal(1,"reset");
  rstn=1;
  // Duplicate pin allocations must not activate any engine.
  route4(0,0);route4(1,2);
  send(13,0,20'h4ffb2,0);send(13,32,20'h4ffb0,0);
  send(14,5,3,3);send(14,6,0,0);if(data!==0)$fatal(1,"non-atomic reject");clear();
  // All four engines start on one edge; distinct GPIO runs in parallel.
  for(i=0;i<4;i=i+1)begin route4(i,4*i);send(13,i*32,20'h7ffb2,0);end
  send(1,67,1,0);send(4,67,20,0);send(5,4,8,0);send(6,0,0,0);
  send(14,5,15,0);send(14,6,0,0);
  if(data!==15 || dut.running[67]!==1 || pin_enable!==0)$fatal(1,"parallel");
  send(14,3,0,0);send(14,6,0,0);if(data!==14)$fatal(1,"selective abort");
  repeat(1050)@(negedge clk);send(14,6,0,0);if(data!==0)$fatal(1,"completion");
  for(i=1;i<4;i=i+1)begin
   send(14,i*32+1,0,0);if(data!==24'h100001)$fatal(1,"result");
   send(15,i*32,0,0);if(data!==6)$fatal(1,"loopback");
  end
  clear();
  // Existing active route blocks another bus and a GPIO start on the same pin.
  route4(0,0);route4(1,2);
  send(13,0,20'h3ffb2,0);send(13,32,20'h3ffb2,0);
  send(14,0,0,0);send(14,32,0,3);
  send(1,1,1,0);send(4,1,20,0);send(5,0,2,0);send(6,0,0,2);
  clear();
  // NACK is detected at the first marked sample, later instructions are skipped.
  route4(0,0);send(12,6,2,0);send(12,5,17,0);
  send(13,1,20'hc0100,0);send(13,0,20'h7ff00,0);
  send(14,0,0,0);repeat(12)@(negedge clk);
  send(14,1,0,0);if(data!==24'h400001)$fatal(1,"NACK STOP %h",data);
  send(15,0,0,0);if((data&3)!==3)$fatal(1,"NACK sample");
  if(pin_enable!==0)$fatal(1,"dry NACK drive");clear();
  // Physically sensed low SDA when sending one means lost arbitration.
  route4(0,0);send(12,6,3,0);send(12,4,4,0);
  pin_input=1;repeat(5)@(negedge clk);
  send(13,2,20'h40100,0);send(13,0,20'h7ff00,0);
  send(14,0,0,0);repeat(12)@(negedge clk);
  send(14,1,0,0);if(data!==24'h600001 || pin_enable!==0)$fatal(1,"arbitration %h",data);clear();
  // Simulated stuck bus: NACK with SCL low cannot complete STOP; budget bounds it.
  route4(0,0);send(12,6,3,0);send(12,4,4,0);
  pin_input=2;repeat(5)@(negedge clk);
  send(13,1,20'h40100,0);send(14,0,0,0);
  repeat(100010)@(negedge clk);send(14,1,0,0);
  if(data!==24'h500001 || pin_enable!==0)$fatal(1,"stuck recovery %h",data);clear();
  $display("MUT3_PARALLEL_RTL_PASS requests=%0d engines=4 atomic_start collision nack_stop arbitration stuck_timeout",n);
  $finish;
 end
endmodule
