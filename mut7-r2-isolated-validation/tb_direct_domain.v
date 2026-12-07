module tb_direct_domain;
 reg clk=0,rstn=0;
 reg [31:0] command_i=0;
 wire [31:0] response_o,id_o,count_o;
 wire [67:0] pin_output,pin_enable;
 localparam [67:0] ORDINARY=~68'h40048002800000001;
 peripheral_core #(.CLOCKS_PER_US(1),.US_PER_MS(100)) dut(
 .clk(clk),.rstn(rstn),.command_i(command_i),.response_o(response_o),
 .id_o(id_o),.count_o(count_o),.pin_input(68'd0),.pin_output(pin_output),.pin_enable(pin_enable),
 .safety_control_i(32'd0),.safety_status_o());
 always #5 clk=~clk;
 integer i,g;
 reg seq=0;
 task send(input [3:0] op,input [6:0] ch,input [19:0] val);
 begin
 @(negedge clk);seq=~seq;command_i={seq,op,ch,val};repeat(2)@(negedge clk);
 if(response_o[31]!==seq||response_o[30:28]!==0||response_o[27:24]!==op)$fatal(1,"response %h",response_o);
 end endtask
 initial begin
 repeat(3)@(negedge clk);rstn=1;
 for(i=0;i<68;i=i+1)begin
 send(1,i,1);send(4,i,20);
 end
 for(g=0;g<5;g=g+1)begin
 send(5,g,g==4?15:65535);
 end
 for(g=0;g<5;g=g+1)begin
 send(11,g,((ORDINARY|68'h1)>>(g*16))&16'hffff);
 end
 send(6,0,0);
 if(pin_enable!==ORDINARY || (pin_output&ORDINARY)!==ORDINARY)$fatal(1,"ordinary mask %h",pin_enable);
 repeat(2100)@(negedge clk);
 if(pin_enable!==0)$fatal(1,"timeout");
 $display("ORDINARY_DOMAIN_RTL_PASS eligible=%d W19 and quarantined pads excluded",$countones(ORDINARY));
 $finish;
 end
endmodule
