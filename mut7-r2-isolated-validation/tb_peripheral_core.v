`timescale 1ns/1ps
module tb_peripheral_core;
 reg clk=0,rstn=0;
 reg [31:0] command_i=0;
 wire [31:0] response_o,id_o,count_o;
 tri0 [67:0] gpio;
 wire [67:0] pin_output,pin_enable;
 genvar k;
 generate for(k=0;k<68;k=k+1)begin:sim_io
 assign gpio[k]=pin_enable[k]?pin_output[k]:1'bz;
 end endgenerate
 reg external_high=0;
 reg guard_permit=0;
 reg [31:0] safety_control=0;
 wire [31:0] safety_status;
 assign gpio[66]=guard_permit?1'b1:1'bz;
 assign gpio[67]=external_high?1'b1:1'bz;
 peripheral_core #(.CLOCKS_PER_US(1),.US_PER_MS(100)) dut(
  .clk(clk),.rstn(rstn),.command_i(command_i),.response_o(response_o),
  .id_o(id_o),.count_o(count_o),.pin_input(gpio),.pin_output(pin_output),.pin_enable(pin_enable),.safety_control_i(safety_control),.safety_status_o(safety_status));
 always #5 clk=~clk;
 reg seq=0;
 integer n=0,i,j,g,high_count;
 reg [23:0] data;
 task send(input [3:0] op,input [6:0] ch,input [19:0] val,input [2:0] expected);
 begin
  @(negedge clk);seq=~seq;command_i={seq,op,ch,val};repeat(2)@(negedge clk);
  if(response_o[31]!==seq || response_o[27:24]!==op || response_o[30:28]!==expected)
    $fatal(1,"op=%d ch=%d val=%d resp=%h",op,ch,val,response_o);
  data=response_o[23:0];n=n+1;
 end endtask
 task clear;
 begin
  @(negedge clk);command_i=0;seq=0;@(negedge clk);
  if(dut.drive!==0 || dut.running!==0 || response_o!==0)$fatal(1,"clear");
 end endtask
 task stage_all;
 begin
  for(g=0;g<5;g=g+1)send(5,g,g==4?15:65535,0);
 end endtask
 initial begin
  repeat(3)@(negedge clk);
  if(id_o!==32'h4d375232 || dut.drive!==0 || gpio!==0)$fatal(1,"reset");
  rstn=1;
  send(1,68,1,1);send(1,127,1,1);send(5,5,1,1);send(5,4,16,1);
  send(11,0,1,3);send(6,0,0,1);
  for(i=0;i<68;i=i+1)begin
   send(1,i,1,0);send(4,i,20,0);send(9,i,0,0);
   if(data!==1)$fatal(1,"config mode");
  end
  stage_all();send(6,0,0,0);
  if(dut.running!=={68{1'b1}} || dut.logical_out!=={68{1'b1}} || dut.drive!==0 || gpio!==0)$fatal(1,"all-channel dry run");
  send(11,0,1,2);send(1,67,0,2);
  send(7,4,8,0);if(dut.running[67]!==0 || dut.running[66]!==1)$fatal(1,"last lane stop");
  repeat(2100)@(negedge clk);if(dut.running!==0 || dut.drive!==0)$fatal(1,"timeout");
  repeat(20)@(negedge clk);if(dut.running!==0)$fatal(1,"stale");
  clear();
  for(i=0;i<68;i=i+1)begin
   send(5,i/16,1<<(i%16),0);send(6,0,0,0);
   if(dut.running!==(68'b1<<i) || dut.drive!==0)$fatal(1,"lane %d",i);
   send(7,i/16,1<<(i%16),0);if(dut.running!==0)$fatal(1,"stop lane");
  end
  external_high=1;repeat(4)@(negedge clk);send(8,4,0,0);
  if(data!==8)$fatal(1,"input sample");external_high=0;
  // Guard is low. Even a mask attempting to include CH0 cannot drive it.
  send(1,0,1,0);send(4,0,2,0);send(1,1,1,0);send(4,1,2,0);
  send(5,0,3,0);send(11,0,3,0);send(6,0,0,0);
  if(pin_enable!==68'h2 || gpio[0]!==0 || gpio[1]!==1)$fatal(1,"direct domain isolation");
  repeat(250)@(negedge clk);
  if(pin_enable!==0)$fatal(1,"direct timeout");
  clear();
  $display("DIRECT_GPIO_DOMAIN_RTL_PASS CH1 no external permit; CH0 guarded; timeout");
  send(1,0,2,0);send(2,0,20,0);send(3,0,5,0);send(4,0,20,0);
  guard_permit=1;repeat(24)@(negedge clk);
  safety_control=32'h53414600;repeat(4)@(negedge clk);
  if(!safety_status[0])$fatal(1,"guard arm");
  send(5,0,1,0);send(11,0,1,0);send(6,0,0,0);
  if(dut.drive!==1 || gpio[0]!==1)$fatal(1,"explicit permit");
  high_count=0;for(j=0;j<100;j=j+1)begin @(negedge clk);if(gpio[0])high_count=high_count+1;end
  if(high_count!=25)$fatal(1,"PWM duty %d",high_count);
  guard_permit=0;#1;if(pin_enable!==0)$fatal(1,"guard fails to release actual pin");
  clear();safety_control=0;
  if(gpio!==0)$fatal(1,"clear releases pin");
  send(5,0,1,0);send(11,0,1,0);send(6,0,0,0);
  repeat(2100)@(negedge clk);if(dut.drive!==0 || dut.permit!==0)$fatal(1,"permit timeout");
  clear();
  for(i=0;i<512;i=i+1)begin send(10,i%68,i*1025,0);if(data!==(i*1025^20'hac39e))$fatal(1,"echo");end
  $display("PER2_RTL_PASS requests=%0d lanes=68 pwm=25/100",n);$finish;
 end
endmodule
