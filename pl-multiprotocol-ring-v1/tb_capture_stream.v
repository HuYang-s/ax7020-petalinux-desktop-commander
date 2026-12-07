`timescale 1ns/1ps
module tb_capture_stream;
 reg clk=0,rstn=0;
 reg [31:0] control_i=0,s_axis_tdata=0;
 reg [3:0] s_axis_tkeep=15;
 reg s_axis_tvalid=0,s_axis_tlast=0,m_axis_tready=0;
 reg [67:0] sample_i=68'habcdef0123456789a;
 wire [31:0] status_o,m_axis_tdata;
 wire [3:0] m_axis_tkeep;
 wire s_axis_tready,m_axis_tvalid,m_axis_tlast;
 capture_stream #(.ADDR_BITS(3),.MAX_CYCLES(10000)) dut(.clk(clk),.rstn(rstn),.control_i(control_i),.status_o(status_o),.sample_i(sample_i),.s_axis_tdata(s_axis_tdata),.s_axis_tkeep(s_axis_tkeep),.s_axis_tvalid(s_axis_tvalid),.s_axis_tlast(s_axis_tlast),.s_axis_tready(s_axis_tready),.m_axis_tdata(m_axis_tdata),.m_axis_tkeep(m_axis_tkeep),.m_axis_tvalid(m_axis_tvalid),.m_axis_tlast(m_axis_tlast),.m_axis_tready(m_axis_tready));
 always #5 clk=~clk;
 integer words=0,frames=0,last_count=0;
 reg [31:0] prev_ts=0;
 reg check_spacing=1;
 reg stalled=0;
 reg [36:0] held;
 always @(posedge clk)begin
  if(!rstn || !control_i[31])begin words<=0;frames<=0;last_count<=0;prev_ts<=0;stalled<=0;end
  else begin
   if(stalled && {m_axis_tdata,m_axis_tkeep,m_axis_tlast}!==held)$fatal(1,"AXIS stall stability");
   stalled<=m_axis_tvalid&&!m_axis_tready;
   held<={m_axis_tdata,m_axis_tkeep,m_axis_tlast};
   if(m_axis_tvalid&&m_axis_tready)begin
    if(m_axis_tkeep!==15)$fatal(1,"TKEEP");
    case(words%4)
     0:begin if(frames!=0 && check_spacing && m_axis_tdata-prev_ts!=10)$fatal(1,"timestamp gap");prev_ts<=m_axis_tdata;end
     1:if(m_axis_tdata!==sample_i[31:0])$fatal(1,"data0");
     2:if(m_axis_tdata!==sample_i[63:32])$fatal(1,"data1");
     3:begin if(m_axis_tdata!=={28'd0,sample_i[67:64]})$fatal(1,"data2");frames<=frames+1;end
    endcase
    if(m_axis_tlast)begin
     if(words%4!=3)$fatal(1,"TLAST alignment");last_count<=last_count+1;
    end
    words<=words+1;
   end
  end
 end
 initial begin
  repeat(3)@(negedge clk);rstn=1;
  s_axis_tdata=32'hdeadbeef;s_axis_tvalid=1;s_axis_tlast=1;m_axis_tready=1;#1;
  if(!s_axis_tready || !m_axis_tvalid || !m_axis_tlast || m_axis_tdata!==32'hdeadbeef)$fatal(1,"passthrough");
  @(negedge clk);s_axis_tvalid=0;control_i=32'h800a0040;
  repeat(2000)begin
   @(negedge clk);if(status_o[30])begin
    if(status_o[31:27]!==5'b01000 || words!=256 || frames!=64 || last_count!=1 || status_o[15:0]!=64)$fatal(1,"capture status %h",status_o);
   end
  end
  if(!status_o[30] || frames!=64)$fatal(1,"capture timeout");
  control_i=0;repeat(3)@(negedge clk);
  control_i=32'h800a0020;check_spacing=0;m_axis_tready=0;
  repeat(200)@(negedge clk);if(!status_o[29])$fatal(1,"overflow absent");
  m_axis_tready=1;repeat(1500)@(negedge clk);
  if(!status_o[30] || !status_o[29] || frames!=32 || last_count!=1)$fatal(1,"overflow completion");
  control_i=0;repeat(3)@(negedge clk);control_i=32'h80010001;
  repeat(5)@(negedge clk);if(!status_o[28]||m_axis_tvalid)$fatal(1,"invalid interval");
  control_i=0;repeat(3)@(negedge clk);
  control_i=32'h800a0020;m_axis_tready=0;
  repeat(10005)@(negedge clk);if(!status_o[27]||status_o[31])$fatal(1,"hardware timeout");
  $display("CAPTURE_RTL_PASS 68bit timestamp=10cycles frames=64 overflow invalid timeout passthrough");
  $finish;
 end
endmodule
