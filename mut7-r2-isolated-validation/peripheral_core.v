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
 output wire [N-1:0] pin_output,pin_enable,
 output wire [N-1:0] sample_o,
 input wire [31:0] safety_control_i,
 output wire [31:0] safety_status_o
);
 // Fixed internal constant: never exported through Vivado module_ref parameter encoding.
 localparam [67:0] BENCH_DIRECT_MASK=68'hbffb7ffd7fffffffe;
 localparam integer GROUPS=(N+15)/16;
 localparam [2:0] OK=0,BAD=1,BUSY=2,CONFIG=3;
 reg seen;
 reg [1:0] mode[0:N-1];
 reg [14:0] period_us[0:N-1],high_us[0:N-1],phase[0:N-1];
 reg [11:0] duration_ms[0:N-1],left_ms[0:N-1];
 reg [9:0] sub_ms[0:N-1];
 reg [N-1:0] running,staged,permit;
 (* ASYNC_REG="TRUE" *) reg [N-1:0] input_meta,input_sync;
 assign sample_o=input_sync;
 wire guard_allow;
 output_guard #(.WATCHDOG_CYCLES(10000000)) guard(.clk(clk),.rstn(rstn),.permit_raw(pin_input[66]),.control(safety_control_i),.allow(guard_allow),.status(safety_status_o));
 reg [15:0] us_div;
 wire tick_us=(us_div==CLOCKS_PER_US-1);
 reg [31:0] command_q;
 always @(posedge clk)begin
  if(!rstn || command_i==0)command_q<=0;
  else command_q<=command_i;
 end
 wire seq=command_q[31];
 wire [3:0] op=command_q[30:27];
 wire [6:0] ch=command_q[26:20];
 wire [19:0] val=command_q[19:0];
 wire [N-1:0] valid_start,logical_out,drive;
 localparam B=4;
 wire [N-1:0] bus_out[0:B-1],bus_enable[0:B-1],routes[0:B-1],owned[0:B-1];
 wire [B-1:0] busy;
 wire bus_busy=|busy;
 wire [2:0] stat[0:B-1];
 wire [23:0] reply[0:B-1];
 wire [N-1:0] bus_owned=owned[0]|owned[1]|owned[2]|owned[3];
 wire [N-1:0] all_bus_enable=bus_enable[0]|bus_enable[1]|bus_enable[2]|bus_enable[3];
 wire [N-1:0] all_bus_out=(bus_out[0]&bus_enable[0])|(bus_out[1]&bus_enable[1])|(bus_out[2]&bus_enable[2])|(bus_out[3]&bus_enable[3]);
 wire bus_request=command_i!=0 && command_q!=0 && seq!=seen && op>=12;
 wire group_start=(op==14 && ch==5);
 wire group_state=(op==14 && ch==6);
 wire [B-1:0] selected=val[3:0];
 reg [2:0] group_status;
 wire [2:0] bus_status=group_state?OK:group_start?group_status:stat[ch[6:5]];
 wire [23:0] bus_data=group_state?{20'd0,busy}:group_start?24'd0:reply[ch[6:5]];
 integer x,y;
 always @* begin
  group_status=OK;
  if(val[19:4]!=0 || selected==0)group_status=BAD;
  else begin
   for(x=0;x<B;x=x+1)if(selected[x])begin
    if(stat[x]!=OK)group_status=stat[x];
    for(y=0;y<B;y=y+1)if(x!=y && selected[y] && |(routes[x]&routes[y]))group_status=CONFIG;
   end
  end
 end
 genvar k;
 generate for(k=0;k<B;k=k+1)begin: engines
  wire [N-1:0] other_owned;
  assign owned[k]=busy[k]?routes[k]:0;
  if(k==0)assign other_owned=owned[1]|owned[2]|owned[3];
  if(k==1)assign other_owned=owned[0]|owned[2]|owned[3];
  if(k==2)assign other_owned=owned[0]|owned[1]|owned[3];
  if(k==3)assign other_owned=owned[0]|owned[1]|owned[2];
  wire selected_req=bus_request && !group_state && !group_start && ch[6:5]==k;
  wire commit=bus_request && group_start && group_status==OK && selected[k];
  bus_engine #(.N(N),.LIMIT(CLOCKS_PER_US*100000)) serial(
   .clk(clk),.rstn(rstn),.clear(command_i==0),.request(selected_req),.group_commit(commit),.op(op),
   .ch(group_start?7'd0:{2'b00,ch[4:0]}),.val(group_start?20'd0:val),
   .gpio_running(|(routes[k]&(running|other_owned))),.pin_in(input_sync),
   .pin_out(bus_out[k]),.pin_enable(bus_enable[k]),.busy(busy[k]),
   .status(stat[k]),.data(reply[k]),.route_mask(routes[k]));
 end endgenerate
 wire [GROUPS*16-1:0] input_pad={{(GROUPS*16-N){1'b0}},input_sync};
 wire [GROUPS*16-1:0] output_pad={{(GROUPS*16-N){1'b0}},logical_out};
 wire [GROUPS*16-1:0] running_pad={{(GROUPS*16-N){1'b0}},running};
 wire [GROUPS*16-1:0] drive_pad={{(GROUPS*16-N){1'b0}},pin_enable};
 wire [GROUPS*16-1:0] staged_pad={{(GROUPS*16-N){1'b0}},staged};
 wire [GROUPS*16-1:0] permit_pad={{(GROUPS*16-N){1'b0}},permit};
 wire [GROUPS*16-1:0] quarantine_pad=68'h40048002800000000;
 wire [GROUPS*16-1:0] valid_mask={{(GROUPS*16-N){1'b0}},{N{1'b1}}};
 wire group_ok=(ch<GROUPS);
 wire mask_ok=group_ok && val[19:16]==0 && ((val[15:0] & ~valid_mask[ch*16+:16])==0);
 genvar g;
 generate for(g=0;g<N;g=g+1) begin: lanes
   assign valid_start[g]=(mode[g]==1 || (mode[g]==2 && high_us[g]<=period_us[g])) && duration_ms[g]!=0;
   assign logical_out[g]=rstn && running[g] && (mode[g]==1 || (mode[g]==2 && phase[g]<high_us[g]));
   assign drive[g]=rstn && running[g] && permit[g];
   assign pin_output[g]=all_bus_enable[g]?all_bus_out[g]:logical_out[g];
   assign pin_enable[g]=rstn && g!=66 &&
       (guard_allow || (BENCH_DIRECT_MASK[g] && g!=0 && !quarantine_pad[g])) &&
       (all_bus_enable[g]|drive[g]);
 end endgenerate
 assign id_o=32'h4d375232; // MUT2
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
   end else if(command_q!=0 && seq!=seen)begin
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
        else if(|running || |(staged&bus_owned))response_o<={seq,BUSY,op,24'd0};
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
         else if((val[15:0]&(~staged_pad[ch*16+:16]|quarantine_pad[ch*16+:16]))!=0)response_o<={seq,CONFIG,op,24'd0};
         else for(i=0;i<N;i=i+1)if(i/16==ch)permit[i]<=val[i%16];
     12,13,14,15:response_o<={seq,bus_status,op,bus_data};
     default:response_o<={seq,BAD,op,24'd0};
    endcase
   end
  end
 end
endmodule
