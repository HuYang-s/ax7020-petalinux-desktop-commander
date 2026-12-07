`timescale 1ns/1ps
// Bounded synchronous 68-bit sample capture; normal DMA stream passes through
// while control_i[31] is zero. One sample = timestamp + 68-bit input in 4 words.
module capture_stream #(
 parameter integer ADDR_BITS=7,
 parameter integer MAX_CYCLES=100000000,
 parameter integer RING_FRAMES=16384,
 parameter integer RING_MAX_CYCLES=200000000
)(
 (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk CLK", X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF S_AXIS:M_AXIS, ASSOCIATED_RESET rstn, FREQ_HZ 100000000" *) input wire clk,
 (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rstn RST", X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *) input wire rstn,
 input wire [31:0] control_i,
 output wire [31:0] status_o,
 input wire [67:0] sample_i,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TDATA" *) input wire [31:0] s_axis_tdata,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TKEEP" *) input wire [3:0] s_axis_tkeep,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TVALID" *) input wire s_axis_tvalid,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TLAST" *) input wire s_axis_tlast,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TREADY" *) output wire s_axis_tready,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TDATA" *) output wire [31:0] m_axis_tdata,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TKEEP" *) output wire [3:0] m_axis_tkeep,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TVALID" *) output wire m_axis_tvalid,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TLAST" *) output wire m_axis_tlast,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TREADY" *) input wire m_axis_tready
);
 localparam integer DEPTH=1<<ADDR_BITS;
 reg started,busy,done,overflow,invalid,timed_out,acq_done;
 reg [14:0] interval,divcnt;
 reg [15:0] total,captured,packet_count;
 reg [26:0] sent;
 reg ring_mode,ring_beat;
 reg [31:0] ring_watchdog;
 reg [31:0] timestamp;
 reg [ADDR_BITS-1:0] wr_ptr,rd_ptr;
 reg [ADDR_BITS:0] fifo_count;
 reg [1:0] word_index;
 reg [128:0] mem[0:DEPTH-1];
 wire capture_mode=control_i[31];
 wire [128:0] frame=mem[rd_ptr];
 wire [31:0] capture_data=word_index==0?frame[31:0]:word_index==1?frame[63:32]:word_index==2?frame[95:64]:frame[127:96];
 wire pop_word=capture_mode && fifo_count!=0 && m_axis_tready;
 wire pop_frame=pop_word && word_index==3;
 wire sample_tick=busy && !acq_done && divcnt==interval-1;
 wire push=sample_tick && (fifo_count<DEPTH || pop_frame);
 assign s_axis_tready=!capture_mode && m_axis_tready;
 assign m_axis_tdata=capture_mode?capture_data:s_axis_tdata;
 assign m_axis_tkeep=capture_mode?4'hf:s_axis_tkeep;
 assign m_axis_tvalid=capture_mode?(fifo_count!=0):s_axis_tvalid;
 assign m_axis_tlast=capture_mode?(fifo_count!=0 && word_index==3 && frame[128]):s_axis_tlast;
 assign status_o={busy,done,overflow,invalid,timed_out,sent};
 always @(posedge clk)begin
  if(!rstn || !capture_mode)begin
   started<=0;busy<=0;done<=0;overflow<=0;invalid<=0;timed_out<=0;acq_done<=0;
   interval<=0;divcnt<=0;total<=0;captured<=0;sent<=0;timestamp<=0;ring_mode<=0;ring_beat<=0;ring_watchdog<=0;packet_count<=0;
   wr_ptr<=0;rd_ptr<=0;fifo_count<=0;word_index<=0;
  end else if(!started)begin
   started<=1;interval<=control_i[30:16];total<=control_i[15:0];ring_mode<=control_i[15:0]==0;
   if(control_i[30:16]<8)invalid<=1;
   else busy<=1;
  end else if(busy || timed_out)begin
   timestamp<=timestamp+1;
   if (busy && ring_mode) begin
    if (control_i[0] != ring_beat) begin ring_beat<=control_i[0];ring_watchdog<=0;end
    else if(ring_watchdog<RING_MAX_CYCLES) ring_watchdog<=ring_watchdog+1;
   end
   if(busy && ((!ring_mode && timestamp>=MAX_CYCLES-1) ||
       (ring_mode && control_i[0]==ring_beat && ring_watchdog>=RING_MAX_CYCLES-1)))begin
    busy<=0;timed_out<=1; // drain buffered frames, preserve stalled AXIS beat until explicit abort
   end else begin
    if(sample_tick)begin
     divcnt<=0;
     if(!push)overflow<=1;
    end else if(!acq_done)divcnt<=divcnt+1;
    if(push)begin
     mem[wr_ptr]<={ring_mode?(packet_count==RING_FRAMES-1):(captured+1==total),28'd0,sample_i,timestamp};
     wr_ptr<=wr_ptr+1;captured<=captured+1;
     if(ring_mode)begin
      if(packet_count==RING_FRAMES-1)packet_count<=0;else packet_count<=packet_count+1;
     end else if(captured+1==total)acq_done<=1;
    end
    if(pop_word)begin
     word_index<=word_index+1;
     if(pop_frame)begin
      rd_ptr<=rd_ptr+1;sent<=sent+1;
      if(frame[128] && !ring_mode)begin busy<=0;done<=1;end
     end
    end
    case({push,pop_frame})
     2'b10:fifo_count<=fifo_count+1;
     2'b01:fifo_count<=fifo_count-1;
     default:;
    endcase
   end
  end
 end
endmodule
