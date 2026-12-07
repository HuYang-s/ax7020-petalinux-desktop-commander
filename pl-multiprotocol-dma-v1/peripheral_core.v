`timescale 1ns/1ps
// PER2: all 68 expansion signals; no external drive until expressly permitted.
module peripheral_core #(
 parameter integer N=68, CLOCKS_PER_US=100, US_PER_MS=1000
)(
 input wire clk, input wire rstn,
 input wire [31:0] command_i,
 output reg [31:0] response_o,
 output wire [31:0] id_o,
 output reg [31:0] count_o,
 input wire [N-1:0] pin_input,
 output wire [N-1:0] pin_output,pin_enable
);
 localparam integer GROUPS=(N+15)/16;
 localparam [2:0] OK=0,BAD=1,BUSY=2,CONFIG=3;
 reg seen;
 reg [1:0] mode[0:N-1];
 reg [14:0] period_us[0:N-1],high_us[0:N-1],phase[0:N-1];
 reg [11:0] duration_ms[0:N-1],left_ms[0:N-1];
 reg [9:0] sub_ms[0:N-1];
 reg [N-1:0] running,staged,permit;
 (* ASYNC_REG="TRUE" *) reg [N-1:0] input_meta,input_sync;
 reg [15:0] us_div;
 wire tick_us=(us_div==CLOCKS_PER_US-1);
 wire seq=command_i[31];
 wire [3:0] op=command_i[30:27];
 wire [6:0] ch=command_i[26:20];
 wire [19:0] val=command_i[19:0];
 wire [N-1:0] valid_start,logical_out,drive;
 wire [N-1:0] bus_out,bus_enable;
 wire bus_busy;wire [2:0] bus_status;wire [23:0] bus_data;
 wire bus_request=command_i!=0 && seq!=seen && op>=12;
 bus_engine #(.N(N),.LIMIT(CLOCKS_PER_US*100000)) serial(.clk(clk),.rstn(rstn),.clear(command_i==0),.request(bus_request),.op(op),.ch(ch),.val(val),.gpio_running(|running),.pin_in(input_sync),.pin_out(bus_out),.pin_enable(bus_enable),.busy(bus_busy),.status(bus_status),.data(bus_data));
 wire [GROUPS*16-1:0] input_pad={{(GROUPS*16-N){1'b0}},input_sync};
 wire [GROUPS*16-1:0] output_pad={{(GROUPS*16-N){1'b0}},logical_out};
 wire [GROUPS*16-1:0] running_pad={{(GROUPS*16-N){1'b0}},running};
 wire [GROUPS*16-1:0] drive_pad={{(GROUPS*16-N){1'b0}},drive};
 wire [GROUPS*16-1:0] staged_pad={{(GROUPS*16-N){1'b0}},staged};
 wire [GROUPS*16-1:0] permit_pad={{(GROUPS*16-N){1'b0}},permit};
 wire [GROUPS*16-1:0] valid_mask={{(GROUPS*16-N){1'b0}},{N{1'b1}}};
 wire group_ok=(ch<GROUPS);
 wire mask_ok=group_ok && val[19:16]==0 && ((val[15:0] & ~valid_mask[ch*16+:16])==0);
 genvar g;
 generate for(g=0;g<N;g=g+1) begin: lanes
   assign valid_start[g]=(mode[g]==1 || (mode[g]==2 && high_us[g]<=period_us[g])) && duration_ms[g]!=0;
   assign logical_out[g]=rstn && running[g] && (mode[g]==1 || (mode[g]==2 && phase[g]<high_us[g]));
   assign drive[g]=rstn && running[g] && permit[g];
   assign pin_output[g]=bus_busy?bus_out[g]:logical_out[g];
   assign pin_enable[g]=bus_busy?bus_enable[g]:drive[g];
 end endgenerate
 assign id_o=32'h4d555432; // MUT2
 integer i;
 always @(posedge clk) begin
  if(!rstn)begin
   response_o<=0;seen<=0;count_o<=0;us_div<=0;
   input_meta<=0;input_sync<=0;running<=0;staged<=0;permit<=0;
   for(i=0;i<N;i=i+1)begin
    mode[i]<=0;period_us[i]<=1000;high_us[i]<=0;phase[i]<=0;
    duration_ms[i]<=0;left_ms[i]<=0;sub_ms[i]<=0;
   end
  end else begin
   count_o<=count_o+1;
   input_meta<=pin_input;input_sync<=input_meta;
   if(tick_us)us_div<=0;else us_div<=us_div+1;
   for(i=0;i<N;i=i+1)if(running[i] && tick_us)begin
    if(phase[i]+1>=period_us[i])phase[i]<=0;else phase[i]<=phase[i]+1;
    if(sub_ms[i]==US_PER_MS-1)begin
     sub_ms[i]<=0;
     if(left_ms[i]<=1)begin running[i]<=0;left_ms[i]<=0;permit[i]<=0;end
     else left_ms[i]<=left_ms[i]-1;
    end else sub_ms[i]<=sub_ms[i]+1;
   end
   if(command_i==0)begin
    running<=0;staged<=0;permit<=0;seen<=0;response_o<=0;
   end else if(seq!=seen)begin
    seen<=seq;response_o<={seq,OK,op,24'd0};
    case(op)
     1: if(ch>=N || val>2)response_o<={seq,BAD,op,24'd0};
        else if(running[ch])response_o<={seq,BUSY,op,24'd0};
        else begin mode[ch]<=val[1:0];permit[ch]<=0;end
     2: if(ch>=N || val<20 || val>20000)response_o<={seq,BAD,op,24'd0};
        else if(running[ch])response_o<={seq,BUSY,op,24'd0};
        else begin period_us[ch]<=val[14:0];permit[ch]<=0;end
     3: if(ch>=N || val>20000)response_o<={seq,BAD,op,24'd0};
        else if(running[ch])response_o<={seq,BUSY,op,24'd0};
        else begin high_us[ch]<=val[14:0];permit[ch]<=0;end
     4: if(ch>=N || val<1 || val>3000)response_o<={seq,BAD,op,24'd0};
        else if(running[ch])response_o<={seq,BUSY,op,24'd0};
        else begin duration_ms[ch]<=val[11:0];permit[ch]<=0;end
     5: if(!mask_ok)response_o<={seq,BAD,op,24'd0};
        else if(|running)response_o<={seq,BUSY,op,24'd0};
        else for(i=0;i<N;i=i+1)if(i/16==ch)staged[i]<=val[i%16];
     6: if(ch!=0 || val!=0 || staged==0)response_o<={seq,BAD,op,24'd0};
        else if(|running || bus_busy)response_o<={seq,BUSY,op,24'd0};
        else if((valid_start&staged)!=staged)response_o<={seq,CONFIG,op,24'd0};
        else begin
         for(i=0;i<N;i=i+1)if(staged[i])begin
          running[i]<=1;left_ms[i]<=duration_ms[i];sub_ms[i]<=0;phase[i]<=0;
         end
         permit<=permit&staged;staged<=0;
        end
     7: if(!mask_ok)response_o<={seq,BAD,op,24'd0};
        else for(i=0;i<N;i=i+1)if(i/16==ch && val[i%16])begin
         running[i]<=0;permit[i]<=0;left_ms[i]<=0;staged[i]<=0;
        end
     8: if(!group_ok)response_o<={seq,BAD,op,24'd0};
        else case(val)
         0:response_o<={seq,OK,op,8'd0,input_pad[ch*16+:16]};
         1:response_o<={seq,OK,op,8'd0,output_pad[ch*16+:16]};
         2:response_o<={seq,OK,op,8'd0,running_pad[ch*16+:16]};
         3:response_o<={seq,OK,op,8'd0,drive_pad[ch*16+:16]};
         4:response_o<={seq,OK,op,8'd0,staged_pad[ch*16+:16]};
         5:response_o<={seq,OK,op,8'd0,permit_pad[ch*16+:16]};
         default:response_o<={seq,BAD,op,24'd0};
        endcase
     9: if(ch>=N)response_o<={seq,BAD,op,24'd0};
        else case(val)
         0:response_o<={seq,OK,op,22'd0,mode[ch]};
         1:response_o<={seq,OK,op,9'd0,period_us[ch]};
         2:response_o<={seq,OK,op,9'd0,high_us[ch]};
         3:response_o<={seq,OK,op,12'd0,duration_ms[ch]};
         default:response_o<={seq,BAD,op,24'd0};
        endcase
     10: response_o<={seq,OK,op,4'd0,(val^20'hac39e)};
     11: if(!mask_ok)response_o<={seq,BAD,op,24'd0};
         else if(|running)response_o<={seq,BUSY,op,24'd0};
         else if((val[15:0]&~staged_pad[ch*16+:16])!=0)response_o<={seq,CONFIG,op,24'd0};
         else for(i=0;i<N;i=i+1)if(i/16==ch)permit[i]<=val[i%16];
     12,13,14,15:response_o<={seq,bus_status,op,bus_data};
     default:response_o<={seq,BAD,op,24'd0};
    endcase
   end
  end
 end
endmodule
