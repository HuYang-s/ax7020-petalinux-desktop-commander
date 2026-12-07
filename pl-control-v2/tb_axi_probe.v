`timescale 1ns / 1ps
module tb_axi_probe;
    reg clk=0, rstn=0;
    reg [31:0] command_i=0;
    wire [31:0] response_o, id_o, count_o;
    wire test_pin;
    axi_probe #(.PULSE_CYCLES(8)) dut(.clk(clk),.rstn(rstn),.command_i(command_i),
                  .response_o(response_o),.id_o(id_o),.count_o(count_o),.test_pin(test_pin));
    always #5 clk=~clk;
    integer i;
    task check(input [31:0] v);
        begin
            command_i=v; #1;
            if(response_o !== (v ^ 32'hA5C35A3C)) $fatal(1,"loopback");
            if(test_pin !== 0) $fatal(1,"unexpected output");
        end
    endtask
    initial begin
        repeat(3) @(negedge clk);
        if(count_o !== 0 || test_pin !== 0 || id_o !== 32'h41584932) $fatal(1,"reset/id");
        rstn=1;
        check(0); check(32'hffffffff); check(32'h12345678); check(32'haaaaaaaa); check(32'h55555555);
        for(i=0;i<32;i=i+1) check(32'h1<<i);
        @(negedge clk); command_i=0;
        @(negedge clk); command_i=32'h504c5332;
        @(negedge clk); if(test_pin!==1 || response_o!==1) $fatal(1,"pulse start");
        repeat(8) @(negedge clk);
        if(test_pin!==0 || response_o!==0) $fatal(1,"auto off");
        repeat(10) @(negedge clk); if(test_pin!==0) $fatal(1,"stale trigger");
        command_i=0; @(negedge clk); command_i=32'h504c5332;
        @(negedge clk); if(!test_pin) $fatal(1,"rearm");
        command_i=0; @(negedge clk); if(test_pin) $fatal(1,"manual off");
        command_i=32'h504c5332; @(negedge clk); rstn=0;
        #1; if(test_pin) $fatal(1,"reset off");
        $display("RTL_V2_PASS patterns=37 auto_off stale_trigger manual_off reset_off");
        $finish;
    end
endmodule
