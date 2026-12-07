`timescale 1ns / 1ps
// Non-actuating bench pulse: only W19, external load must remain disconnected.
module axi_probe #(
    parameter integer PULSE_CYCLES = 300000000
)(
    input wire clk,
    input wire rstn,
    input wire [31:0] command_i,
    output wire [31:0] response_o,
    output wire [31:0] id_o,
    output reg [31:0] count_o,
    output wire test_pin
);
    localparam [31:0] TRIGGER = 32'h504c5332;
    reg [31:0] remaining = 0;
    reg [31:0] previous = 0;
    assign id_o = 32'h41584932; // "AXI2"
    assign test_pin = rstn && (remaining != 0);
    assign response_o = (command_i == TRIGGER)
        ? {31'd0, test_pin}
        : (command_i ^ 32'hA5C35A3C);
    always @(posedge clk) begin
        if (!rstn) begin
            count_o <= 0;
            remaining <= 0;
            previous <= 0;
        end else begin
            count_o <= count_o + 1;
            previous <= command_i;
            if (command_i == 0) remaining <= 0;
            else if (remaining != 0) remaining <= remaining - 1;
            else if (command_i == TRIGGER && previous == 0)
                remaining <= PULSE_CYCLES;
        end
    end
endmodule
