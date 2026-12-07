`timescale 1ns/1ps
// Fixed-width request/ack protocol over two AXI GPIO blocks. No persistent actuator enable.
module peripheral_core #(
 parameter integer CLOCKS_PER_US=100,
 parameter integer US_PER_MS=1000
)(
 input wire clk, input wire rstn,
 input wire [31:0] command_i,
 output reg [31:0] response_o,
 output wire [31:0] id_o,
 output reg [31:0] count_o,
 input wire [7:0] din,
 output wire [7:0] dout
);
 localparam [31:0] ID=32'h50455231;
 localparam [2:0] OK=0, BAD=1, BUSY=2, CONFIG=3;
 reg seen;
 reg [1:0] mode[0:7];
 reg [14:0] period_us[0:7], high_us[0:7], phase[0:7];
 reg [11:0] duration_ms[0:7], left_ms[0:7];
 reg [9:0] sub_ms[0:7];
 reg [7:0] running;
 (* ASYNC_REG="TRUE" *) reg [7:0] input_meta,input_sync;
 reg [15:0] us_div;
 wire tick_us=(us_div==CLOCKS_PER_US-1);
 wire seq=command_i[31];
 wire [3:0] op=command_i[30:27];
 wire [2:0] ch=command_i[26:24];
 wire [23:0] val=command_i[23:0];
 wire [7:0] mask=val[7:0];
 wire [7:0] valid_start;
 genvar g;
 generate for(g=0;g<8;g=g+1) begin : lanes
   assign valid_start[g]=(mode[g]==1 || (mode[g]==2 && high_us[g]<=period_us[g])) && duration_ms[g]!=0;
   assign dout[g]=rstn && running[g] &&
      (mode[g]==1 || (mode[g]==2 && phase[g]<high_us[g]));
 end endgenerate
 assign id_o=ID;
 integer i;
 always @(posedge clk) begin
   if(!rstn) begin
     response_o<=0; seen<=0; count_o<=0; us_div<=0;
     input_meta<=0;input_sync<=0;running<=0;
     for(i=0;i<8;i=i+1) begin
       mode[i]<=0;period_us[i]<=1000;high_us[i]<=0;phase[i]<=0;
       duration_ms[i]<=0;left_ms[i]<=0;sub_ms[i]<=0;
     end
   end else begin
     count_o<=count_o+1;
     input_meta<=din;input_sync<=input_meta;
     if(tick_us) us_div<=0; else us_div<=us_div+1;
     for(i=0;i<8;i=i+1) begin
       if(running[i] && tick_us) begin
         if(phase[i]+1>=period_us[i]) phase[i]<=0;
         else phase[i]<=phase[i]+1;
         if(sub_ms[i]==US_PER_MS-1) begin
           sub_ms[i]<=0;
           if(left_ms[i]<=1) begin running[i]<=0;left_ms[i]<=0; end
           else left_ms[i]<=left_ms[i]-1;
         end else sub_ms[i]<=sub_ms[i]+1;
       end
     end
     // Raw zero is an unconditional global stop, independent of sequence.
     if(command_i==0) begin
       running<=0; seen<=0;response_o<=0;
     end else if(seq!=seen) begin
       seen<=seq;
       response_o<={seq,OK,op,24'd0};
       case(op)
        1: if(running[ch]) response_o<={seq,BUSY,op,24'd0};
           else if(val>2) response_o<={seq,BAD,op,24'd0};
           else mode[ch]<=val[1:0];
        2: if(running[ch]) response_o<={seq,BUSY,op,24'd0};
           else if(val<20 || val>20000) response_o<={seq,BAD,op,24'd0};
           else period_us[ch]<=val[14:0];
        3: if(running[ch]) response_o<={seq,BUSY,op,24'd0};
           else if(val>20000) response_o<={seq,BAD,op,24'd0};
           else high_us[ch]<=val[14:0];
        4: if(running[ch]) response_o<={seq,BUSY,op,24'd0};
           else if(val<1 || val>3000) response_o<={seq,BAD,op,24'd0};
           else duration_ms[ch]<=val[11:0];
        5: if(val[23:8]!=0 || mask==0) response_o<={seq,BAD,op,24'd0};
           else if((running&mask)!=0) response_o<={seq,BUSY,op,24'd0};
           else if((valid_start&mask)!=mask) response_o<={seq,CONFIG,op,24'd0};
           else begin
             for(i=0;i<8;i=i+1) if(mask[i]) begin
               running[i]<=1;left_ms[i]<=duration_ms[i];sub_ms[i]<=0;phase[i]<=0;
             end
             response_o<={seq,OK,op,16'd0,mask};
           end
        6: if(val[23:8]!=0 || mask==0) response_o<={seq,BAD,op,24'd0};
           else for(i=0;i<8;i=i+1) if(mask[i]) begin running[i]<=0;left_ms[i]<=0;end
        7: response_o<={seq,OK,op,input_sync,dout,running};
        8: case(val)
             0: response_o<={seq,OK,op,22'd0,mode[ch]};
             1: response_o<={seq,OK,op,9'd0,period_us[ch]};
             2: response_o<={seq,OK,op,9'd0,high_us[ch]};
             3: response_o<={seq,OK,op,12'd0,duration_ms[ch]};
             default: response_o<={seq,BAD,op,24'd0};
           endcase
        9: response_o<={seq,OK,op,val^24'h5ac39e};
        default: response_o<={seq,BAD,op,24'd0};
       endcase
     end
   end
 end
endmodule
