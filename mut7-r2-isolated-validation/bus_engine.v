`timescale 1ns/1ps
// One bounded, programmable bus transaction engine. Role routing is independent of physical drive permission.
module bus_engine #(
 parameter integer N=68, LIMIT=10000000, DEPTH=512
)(
 input wire clk,rstn,clear,request,group_commit,
 input wire [3:0] op, input wire [6:0] ch, input wire [19:0] val,
 input wire gpio_running,input wire [N-1:0] pin_in,
 output reg [N-1:0] pin_out,pin_enable,
 output reg busy,output reg [2:0] status,output reg [23:0] data,
 output wire [N-1:0] route_mask
);
 localparam OK=0,BAD=1,BUSY=2,CONFIG=3;
 reg [6:0] route[0:3];
 reg [N-1:0] route_bits[0:3];
 assign route_mask=route_bits[0]|route_bits[1]|route_bits[2]|route_bits[3];
 reg [15:0] divider,divcnt;
 reg [3:0] wait_mask,wait_value;
 reg [1:0] mode;
 reg [21:0] mem[0:DEPTH-1];
 reg [3:0] samples[0:DEPTH-1];
 reg [9:0] length,pc,sample_count;
 reg [9:0] ticks;
 reg [31:0] budget;
 reg [2:0] result;
 wire [21:0] ins=mem[pc[8:0]];
 reg [1:0] recovery;
 reg [2:0] fault;
 wire [3:0] levels=recovery!=0?4'b0:ins[3:0];
 wire [3:0] enables=recovery==1?4'b0011:recovery==2?4'b0010:recovery==3?4'b0000:ins[7:4];
 wire sample_now=ins[18],wait_now=ins[19];
 wire [3:0] actual_en=mode[1]?(enables&~levels&4'b0011):(enables & 4'b1011);
 reg [3:0] sensed;
 reg routes_ok;
 integer i,j,k;
 always @* begin
  routes_ok=1;
  for(i=0;i<4;i=i+1)begin
   if(route[i]>=N && route[i]!=127)routes_ok=0;
   for(j=0;j<4;j=j+1)if(i!=j && route[i]!=127 && route[i]==route[j])routes_ok=0;
  end
  if(mode[1] && (route[0]>=N || route[1]>=N))routes_ok=0;
  if(!mode[1] && route[1]>=N && route[2]>=N)routes_ok=0;
 end
 always @* begin
  pin_out=0;pin_enable=0;
  for(k=0;k<4;k=k+1)begin
   sensed[k]=0;
   if(route[k]<N)begin
    if(mode[0])sensed[k]=pin_in[route[k]];
    else if(mode[1])sensed[k]=!actual_en[k];
    else if(k==2)sensed[k]=levels[1]; // explicit virtual TX/MOSI->RX/MISO loopback
    else sensed[k]=levels[k];
    if(rstn && busy && mode[0] && actual_en[k])begin
     pin_enable[route[k]]=1;
     pin_out[route[k]]=mode[1]?1'b0:levels[k];
    end
   end
  end
 end
 always @* begin
  status=OK;data=0;
  case(op)
   12: if(busy)status=BUSY;
       else case(ch)
        0,1,2,3:if(val>=N && val!=127)status=BAD;
        4:if(val<1 || val>65535)status=BAD;
        5:if(val>255)status=BAD;
        6:if(val>3)status=BAD;
        default:status=BAD;
       endcase
   13: if(busy)status=BUSY;
       else if(ch>2 || length>=DEPTH || val[17:8]==0 || (ch!=0 && (!mode[1] || !val[18])))status=BAD;
   14:case(ch)
       0:if(busy)status=BUSY;
         else if(val!=0 || gpio_running || !routes_ok || length==0 || (mode[0] && |(route_mask & 68'h40048002800000000)))status=CONFIG;
       1:data={busy,result,10'd0,sample_count};
       2:if(busy)status=BUSY;
       3:; // abort
       4:data={14'd0,length};
       default:status=BAD;
      endcase
   15:if(busy)status=BUSY;
       else if(ch!=0 || val>=sample_count)status=BAD;
       else data={20'd0,samples[val[8:0]]};
   default:status=BAD;
  endcase
 end
 integer n;
 always @(posedge clk)begin
  if(!rstn || clear)begin
   for(n=0;n<4;n=n+1)begin route[n]<=127;route_bits[n]<=0;end
   divider<=100;divcnt<=0;wait_mask<=0;wait_value<=0;mode<=0;
   length<=0;pc<=0;sample_count<=0;ticks<=0;budget<=0;busy<=0;result<=0;recovery<=0;fault<=0;
  end else begin
   if(busy)begin
    budget<=budget+1;
    if(budget>=LIMIT-1)begin busy<=0;result<=recovery!=0?3'd5:3'd2;mode[0]<=0;recovery<=0;end
    else if(recovery!=0)begin
     if(recovery==2 && !sensed[0])divcnt<=0;
     else if(divcnt==divider-1)begin
      divcnt<=0;
      if(recovery==3)begin busy<=0;result<=sensed[0] && sensed[1]?fault:3'd5;mode[0]<=0;recovery<=0;end
      else recovery<=recovery+1;
     end else divcnt<=divcnt+1;
    end
    else if(!wait_now || ((sensed&wait_mask)==(wait_value&wait_mask)))begin
     if(divcnt==divider-1)begin
      divcnt<=0;
      if(ticks+1>=ins[17:8])begin
       ticks<=0;
       if(sample_now)begin samples[sample_count[8:0]]<=sensed;sample_count<=sample_count+1;end
       if(ins[21] && !sensed[1])begin busy<=0;result<=6;mode[0]<=0;end
       else if(ins[20] && sensed[1])begin recovery<=1;fault<=4;end
       else if(pc+1>=length)begin busy<=0;result<=1;mode[0]<=0;end
       else pc<=pc+1;
      end else ticks<=ticks+1;
     end else divcnt<=divcnt+1;
    end else begin divcnt<=0;ticks<=0;end
   end
   if(request && op==12 && !busy)case(ch)
    0,1,2,3:if(val<N || val==127)begin
     route[ch]<=val[6:0];route_bits[ch]<=val<N?({{(N-1){1'b0}},1'b1}<<val):0;
    end
    4:if(val>=1 && val<=65535)divider<=val[15:0];
    5:if(val<=255)begin wait_mask<=val[3:0];wait_value<=val[7:4];end
    6:if(val<=3)mode<=val[1:0];
    default:;
   endcase
   if(request && op==13 && !busy && ch<=2 && length<DEPTH && val[17:8]!=0 &&
      (ch==0 || (mode[1] && val[18])))begin
    mem[length[8:0]]<={ch==2,ch==1,val};length<=length+1;
   end
   if(group_commit || (request && op==14 && ch==0 && status==OK))begin
    pc<=0;sample_count<=0;ticks<=0;divcnt<=0;budget<=0;busy<=1;result<=0;recovery<=0;fault<=0;
   end
   if(request && op==14 && ch==2 && !busy)begin length<=0;sample_count<=0;result<=0;mode[0]<=0;end
   if(request && op==14 && ch==3)begin busy<=0;result<=3;mode[0]<=0;recovery<=0;end
  end
 end
endmodule
