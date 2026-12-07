`timescale 1ns/1ps
module tb_ring;
 reg clk=0,rstn=0;
 reg [31:0] control_i=0;
 reg [67:0] sample_i=0;
 wire [31:0] status_o,data;
 wire [3:0] keep;
 wire valid,last,ready;
 reg accept=1;
 capture_stream #(.ADDR_BITS(3),.MAX_CYCLES(1000),.RING_FRAMES(8),.RING_MAX_CYCLES(2000)) dut(
 .clk(clk),.rstn(rstn),.control_i(control_i),.status_o(status_o),.sample_i(sample_i),
 .s_axis_tdata(32'd0),.s_axis_tkeep(4'd0),.s_axis_tvalid(1'b0),.s_axis_tlast(1'b0),.s_axis_tready(ready),
 .m_axis_tdata(data),.m_axis_tkeep(keep),.m_axis_tvalid(valid),.m_axis_tlast(last),.m_axis_tready(accept));
 always #5 clk=~clk;
 integer words=0,packets=0;
 reg [31:0] prev=0;
 always @(posedge clk)if(rstn && valid && accept)begin
  if(keep!=15)$fatal(1,"keep");
  if(words%4==0)begin
   if(words!=0 && data-prev!=10)$fatal(1,"timestamp gap");
   prev<=data;
  end
  if(last!==((words+1)%32==0))$fatal(1,"TLAST not every period");
  if(last)packets<=packets+1;
  words<=words+1;
 end
 initial begin
  repeat(3)@(negedge clk);rstn=1;control_i=32'h800a0000;
  repeat(680)@(negedge clk);
  control_i[0]=1;
  repeat(1500)@(negedge clk);
  control_i[0]=0;
  repeat(1500)@(negedge clk);
  if(packets<8 || !status_o[31] || status_o[30:27]!=0)$fatal(1,"continuous ring %h %d",status_o,packets);
  $display("RING_RTL_PASS packets=%d words=%d continuous timestamps",packets,words);
  repeat(2200)@(negedge clk);
  if(status_o[31]||!status_o[27])$fatal(1,"ring heartbeat timeout %h",status_o);
  $display("RING_HEARTBEAT_TIMEOUT_PASS");
  control_i=0;repeat(3)@(negedge clk);
  if(status_o!=0)$fatal(1,"clear");
  $finish;
 end
endmodule
