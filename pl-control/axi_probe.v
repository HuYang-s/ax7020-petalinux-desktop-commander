`timescale 1ns / 1ps
// Internal-only, non-actuating diagnostic PL logic.
module axi_probe(
    input wire clk,
    input wire rstn,
    input wire [31:0] command_i,
    output wire [31:0] response_o,
    output wire [31:0] id_o,
    output reg [31:0] count_o
);
    assign id_o = 32'h41584931; // "AXI1"
    assign response_o = command_i ^ 32'hA5C35A3C;
    always @(posedge clk) begin
        if (!rstn) count_o <= 32'd0;
        else count_o <= count_o + 32'd1;
    end
endmodule
