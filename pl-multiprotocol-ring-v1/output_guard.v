`timescale 1ns/1ps
// Local PL output guard. External independent actuator-power cutoff is still required.
// Raw permit loss asynchronously removes output permission; a zero command and a new
// arm request are required after every fault. A periodic host heartbeat alone cannot rearm.
module output_guard #(parameter integer WATCHDOG_CYCLES=10000000, STABLE_CYCLES=16)(
 input wire clk,rstn,permit_raw,
 input wire [31:0] control,
 output wire allow,
 output wire [31:0] status
);
 wire safe_resetn=rstn & permit_raw;
 (* ASYNC_REG="TRUE" *) reg [1:0] sync_permit;
 reg [31:0] stable_count,wd;
 reg armed,seen_zero,beat;
 wire valid=(control[31:1]==31'h29a0a300);
 always @(posedge clk or negedge safe_resetn)begin
  if(!safe_resetn)begin sync_permit<=0;stable_count<=0;end
  else begin
   sync_permit<={sync_permit[0],1'b1};
   if(sync_permit[1] && stable_count<STABLE_CYCLES)stable_count<=stable_count+1;
  end
 end
 wire stable=stable_count>=STABLE_CYCLES;
 always @(posedge clk or negedge safe_resetn)begin
  if(!safe_resetn)begin armed<=0;seen_zero<=0;beat<=0;wd<=0;end
  else if(!stable)begin armed<=0;seen_zero<=0;wd<=0;end
  else if(control==0)begin armed<=0;seen_zero<=1;wd<=0;end
  else if(!valid)begin armed<=0;seen_zero<=0;wd<=0;end
  else if(!armed)begin
   if(seen_zero)begin armed<=1;seen_zero<=0;beat<=control[0];wd<=0;end
  end else if(beat!=control[0])begin beat<=control[0];wd<=0;end
  else if(wd>=WATCHDOG_CYCLES-1)begin armed<=0;seen_zero<=0;end
  else wd<=wd+1;
 end
 assign allow=rstn && permit_raw && stable && armed;
 assign status={28'd0,seen_zero,stable,permit_raw,allow};
endmodule
