`timescale 1ns/1ps
module tb_axi_probe;
    reg clk=0;
    reg rstn=0;
    reg [31:0] command_i=0;
    wire [31:0] response_o, id_o, count_o;
    axi_probe dut(.clk(clk),.rstn(rstn),.command_i(command_i),
                  .response_o(response_o),.id_o(id_o),.count_o(count_o));
    always #5 clk=~clk;
    integer i, passed=0;
    reg [31:0] before_count;
    task check(input [31:0] v);
        begin
            command_i=v; #1;
            if(response_o !== (v ^ 32'hA5C35A3C))
                $fatal(1,"response mismatch %h",v);
            passed=passed+1;
        end
    endtask
    initial begin
        repeat(3) @(negedge clk);
        if(count_o !== 0) $fatal(1,"reset failed");
        if(id_o !== 32'h41584931) $fatal(1,"id failed");
        rstn=1;
        before_count=count_o;
        repeat(10) @(negedge clk);
        if(count_o !== before_count+10) $fatal(1,"counter failed");
        check(32'h0); check(32'hFFFFFFFF); check(32'h12345678);
        check(32'hAAAAAAAA); check(32'h55555555);
        for(i=0;i<32;i=i+1) check(32'h1 << i);
        rstn=0; repeat(2) @(negedge clk);
        if(count_o !== 0) $fatal(1,"reset after running failed");
        $display("RTL_TEST_PASS patterns=%0d",passed);
        $finish;
    end
endmodule
