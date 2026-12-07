`timescale 1ns/1ps
module tb_peripheral_core;
 reg clk=0,rstn=0;
 reg [31:0] command_i=0;
 reg [7:0] din=0;
 wire [31:0] response_o,id_o,count_o;
 wire [7:0] dout;
 peripheral_core #(.CLOCKS_PER_US(1),.US_PER_MS(100)) dut(
  .clk(clk),.rstn(rstn),.command_i(command_i),.response_o(response_o),
  .id_o(id_o),.count_o(count_o),.din(din),.dout(dout));
 always #5 clk=~clk;
 reg seq=0;
 integer n=0,i,j,high_count;
 reg [23:0] data;
 task send(input [3:0] op,input [2:0] ch,input [23:0] val,input [2:0] expected);
 begin
  @(negedge clk);seq=~seq;command_i={seq,op,ch,val};
  @(negedge clk);
  if(response_o[31]!==seq || response_o[27:24]!==op || response_o[30:28]!==expected)
   $fatal(1,"op %0d ch %0d value %0d status %h",op,ch,val,response_o);
  data=response_o[23:0]; n=n+1;
 end endtask
 initial begin
  repeat(3) @(negedge clk); if(dout!==0 || id_o!==32'h50455231) $fatal(1,"reset");
  rstn=1;
  send(5,0,255,3);
  send(1,0,3,1);send(2,0,19,1);send(3,0,20001,1);send(4,0,3001,1);
  send(5,0,256,1);send(0,0,1,1);
  for(i=0;i<8;i=i+1) begin
   send(1,i,1,0);send(4,i,2,0);
   send(8,i,0,0);if(data!==1)$fatal(1,"mode readback");
   send(8,i,3,0);if(data!==2)$fatal(1,"duration readback");
  end
  din=8'ha5; repeat(4)@(negedge clk);
  send(7,0,0,0);if(data[23:16]!==8'ha5 || data[15:0]!==0)$fatal(1,"DI");
  send(5,0,255,0); if(dout!==8'hff)$fatal(1,"simultaneous start");
  send(5,0,1,2);send(1,0,0,2);
  send(6,0,8'h55,0);if(dout!==8'haa)$fatal(1,"selective stop");
  repeat(220)@(negedge clk);if(dout!==0)$fatal(1,"timeout");
  repeat(250)@(negedge clk);if(dout!==0)$fatal(1,"stale trigger");
  for(i=0;i<8;i=i+1) begin
   send(1,i,2,0);send(2,i,20,0);send(3,i,5,0);send(4,i,10,0);
  end
  send(3,0,21,0);send(5,0,1,3);send(3,0,5,0);
  send(5,0,255,0); high_count=0;
  for(j=0;j<100;j=j+1)begin
   @(negedge clk);if(dout!=0 && dout!=255)$fatal(1,"PWM synchrony");
   if(dout==255)high_count=high_count+1;
  end
  if(high_count!=25)$fatal(1,"PWM duty count %0d",high_count);
  @(negedge clk);command_i=0;seq=0;@(negedge clk);if(dout!==0)$fatal(1,"global stop");
  for(i=0;i<8;i=i+1)begin
   send(1,i,1,0);send(4,i,10,0);send(5,0,1<<i,0);
   if(dout!==(8'h1<<i))$fatal(1,"independent lane %0d",i);
   send(6,0,1<<i,0);if(dout!==0)$fatal(1,"lane stop");
  end
  send(5,0,255,0);rstn=0;#1;if(dout!==0)$fatal(1,"async output mask");
  repeat(2)@(negedge clk);command_i=0;seq=0;rstn=1;
  for(i=0;i<256;i=i+1)begin send(9,0,i*65537,0);if(data!==(i*65537^24'h5ac39e))$fatal(1,"echo");end
  $display("PERIPHERAL_RTL_PASS commands=%0d pwm_high=25/100 lanes=8",n);$finish;
 end
endmodule
