set root [file dirname [file normalize [info script]]]
create_project axi_control "$root/build_live" -part xc7z020clg400-2 -force
set_param general.maxThreads 4
add_files -norecurse "$root/bus_engine.v"
add_files -norecurse "$root/capture_stream.v"
add_files -norecurse "$root/output_guard.v"
add_files -norecurse "$root/peripheral_core.v"
add_files -fileset constrs_1 -norecurse "$root/pins.xdc"
update_compile_order -fileset sources_1
create_bd_design axi_control
source "$root/ps_config.tcl"
set ps $processing_system7_0
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_USE_S_AXI_HP0 {1} CONFIG.PCW_USE_S_AXI_HP1 {0} CONFIG.PCW_USE_S_AXI_HP2 {0} CONFIG.PCW_USE_S_AXI_HP3 {0} CONFIG.PCW_IRQ_F2P_INTR {1} CONFIG.PCW_EN_I2C0 {0} CONFIG.PCW_EN_I2C1 {0} CONFIG.PCW_EN_EMIO_I2C0 {0} CONFIG.PCW_EN_EMIO_I2C1 {0} CONFIG.PCW_FPGA_FCLK1_ENABLE {0} CONFIG.PCW_FPGA_FCLK2_ENABLE {0}] $ps
make_bd_intf_pins_external [get_bd_intf_pins $ps/DDR]
make_bd_intf_pins_external [get_bd_intf_pins $ps/FIXED_IO]
set rst [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 rst]
set_property CONFIG.C_EXT_RESET_HIGH 0 $rst
set lock [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:1.1 lock]
set_property CONFIG.CONST_VAL 1 $lock
set ctl [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 ctl]
set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {5}] $ctl
set cmd [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 command]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {32} CONFIG.C_ALL_OUTPUTS {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_INPUTS_2 {1} CONFIG.C_DOUT_DEFAULT {0x00000000}] $cmd
set stat [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 status]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {32} CONFIG.C_ALL_INPUTS {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_INPUTS_2 {1}] $stat
set probe [create_bd_cell -type module -reference peripheral_core probe]
proc intf {a b} {connect_bd_intf_net [get_bd_intf_pins $a] [get_bd_intf_pins $b]}
proc pin {a b} {connect_bd_net [get_bd_pins $a] [get_bd_pins $b]}
intf $ps/M_AXI_GP0 ctl/S00_AXI
intf ctl/M00_AXI command/S_AXI
intf ctl/M01_AXI status/S_AXI
pin $ps/FCLK_RESET0_N rst/ext_reset_in
pin lock/dout rst/dcm_locked
foreach x [list $ps/M_AXI_GP0_ACLK rst/slowest_sync_clk ctl/ACLK ctl/S00_ACLK ctl/M00_ACLK ctl/M01_ACLK command/s_axi_aclk status/s_axi_aclk probe/clk] {pin $ps/FCLK_CLK0 $x}
pin rst/interconnect_aresetn ctl/ARESETN
foreach x {ctl/S00_ARESETN ctl/M00_ARESETN ctl/M01_ARESETN command/s_axi_aresetn status/s_axi_aresetn probe/rstn} {pin rst/peripheral_aresetn $x}
pin command/gpio_io_o probe/command_i
pin probe/response_o command/gpio2_io_i
pin probe/id_o status/gpio_io_i
pin probe/count_o status/gpio2_io_i
foreach {n dir} {pin_input I pin_output O pin_enable O} {
 set port [create_bd_port -dir $dir -from 67 -to 0 $n]
 connect_bd_net [get_bd_pins probe/$n] $port
}
# Dedicated DMA loopback; no external PL connections.
set dma [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:7.1 dma]
set_property -dict [list CONFIG.c_include_sg {1} CONFIG.c_sg_include_stscntrl_strm {0} CONFIG.c_include_mm2s {1} CONFIG.c_include_s2mm {1} CONFIG.c_m_axi_mm2s_data_width {64} CONFIG.c_m_axi_s2mm_data_width {64} CONFIG.c_m_axis_mm2s_tdata_width {32} CONFIG.c_s_axis_s2mm_tdata_width {32} CONFIG.c_sg_length_width {23} CONFIG.c_mm2s_burst_size {16} CONFIG.c_s2mm_burst_size {16}] $dma
set mem [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:2.1 dma_mem]
set_property -dict [list CONFIG.NUM_SI {3} CONFIG.NUM_MI {1}] $mem
set irq [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat:2.1 dma_irq]
set_property CONFIG.NUM_PORTS 2 $irq
intf ctl/M02_AXI dma/S_AXI_LITE
intf dma/M_AXI_MM2S dma_mem/S00_AXI
intf dma/M_AXI_S2MM dma_mem/S01_AXI
intf dma/M_AXI_SG dma_mem/S02_AXI
intf dma_mem/M00_AXI $ps/S_AXI_HP0
set cap [create_bd_cell -type module -reference capture_stream cap]
set capctrl [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 capctrl]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {32} CONFIG.C_ALL_OUTPUTS {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_INPUTS_2 {1} CONFIG.C_DOUT_DEFAULT {0x00000000}] $capctrl
intf ctl/M03_AXI capctrl/S_AXI
intf dma/M_AXIS_MM2S cap/S_AXIS
intf cap/M_AXIS dma/S_AXIS_S2MM
pin capctrl/gpio_io_o cap/control_i
pin cap/status_o capctrl/gpio2_io_i
pin probe/sample_o cap/sample_i
foreach x {ctl/M03_ACLK capctrl/s_axi_aclk cap/clk} {pin $ps/FCLK_CLK0 $x}
foreach x {ctl/M03_ARESETN capctrl/s_axi_aresetn cap/rstn} {pin rst/peripheral_aresetn $x}
assign_bd_address -offset 0x41220000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs capctrl/S_AXI/Reg] -force
# PL local safety guard: input J11 pin35 reserved; separate external cutoff required.
set safe [create_bd_cell -type ip -vlnv xilinx.com:ip:axi_gpio:2.0 safetyctrl]
set_property -dict [list CONFIG.C_IS_DUAL {1} CONFIG.C_GPIO_WIDTH {32} CONFIG.C_ALL_OUTPUTS {1} CONFIG.C_GPIO2_WIDTH {32} CONFIG.C_ALL_INPUTS_2 {1} CONFIG.C_DOUT_DEFAULT {0x00000000}] $safe
intf ctl/M04_AXI safetyctrl/S_AXI
pin safetyctrl/gpio_io_o probe/safety_control_i
pin probe/safety_status_o safetyctrl/gpio2_io_i
foreach x {ctl/M04_ACLK safetyctrl/s_axi_aclk} {pin $ps/FCLK_CLK0 $x}
foreach x {ctl/M04_ARESETN safetyctrl/s_axi_aresetn} {pin rst/peripheral_aresetn $x}
assign_bd_address -offset 0x41230000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs safetyctrl/S_AXI/Reg] -force
pin dma/mm2s_introut dma_irq/In0
pin dma/s2mm_introut dma_irq/In1
pin dma_irq/dout $ps/IRQ_F2P
foreach x [list ctl/M02_ACLK $ps/S_AXI_HP0_ACLK dma/s_axi_lite_aclk dma/m_axi_mm2s_aclk dma/m_axi_s2mm_aclk dma/m_axi_sg_aclk dma_mem/S02_ACLK dma_mem/ACLK dma_mem/S00_ACLK dma_mem/S01_ACLK dma_mem/M00_ACLK] {pin $ps/FCLK_CLK0 $x}
pin rst/interconnect_aresetn dma_mem/ARESETN
foreach x {ctl/M02_ARESETN dma/axi_resetn dma_mem/S00_ARESETN dma_mem/S01_ARESETN dma_mem/S02_ARESETN dma_mem/M00_ARESETN} {pin rst/peripheral_aresetn $x}
assign_bd_address -offset 0x40400000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs dma/S_AXI_LITE/Reg] -force
assign_bd_address
assign_bd_address -offset 0x41200000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs command/S_AXI/Reg] -force
assign_bd_address -offset 0x41210000 -range 64K -target_address_space [get_bd_addr_spaces $ps/Data] [get_bd_addr_segs status/S_AXI/Reg] -force
validate_bd_design
save_bd_design
write_bd_tcl -force "$root/recreate_bd.tcl"
generate_target all [get_files axi_control.bd]
set probe_wrapper "$root/build_live/axi_control.gen/sources_1/bd/axi_control/ip/axi_control_probe_0/synth/axi_control_probe_0.v"
set fd [open $probe_wrapper r]
set probe_hdl [read $fd]
close $fd
if {[string first ".BENCH_DIRECT_MASK(" $probe_hdl] >= 0} {error EXPORTED_MASK_PARAMETER}
puts MUT7R2_MASK_PARAMETER_NOT_EXPORTED

add_files -norecurse [make_wrapper -files [get_files axi_control.bd] -top]
add_files -norecurse "$root/per2_top.v"
set_property top per2_top [current_fileset]
update_compile_order -fileset sources_1
launch_runs synth_1 -jobs 4
wait_on_run synth_1
if {![string match "*Complete*" [get_property STATUS [get_runs synth_1]]]} {error SYNTH_FAILED}
launch_runs impl_1 -to_step route_design -jobs 4
wait_on_run impl_1
if {![string match "*Complete*" [get_property STATUS [get_runs impl_1]]]} {error IMPL_FAILED}
open_run impl_1
report_utilization -file "$root/utilization.rpt"
report_timing_summary -report_unconstrained -file "$root/timing.rpt"
report_drc -file "$root/drc.rpt"
report_power -file "$root/power.rpt"
set wns [get_property SLACK [get_timing_paths -delay_type max -max_paths 1]]
set whs [get_property SLACK [get_timing_paths -delay_type min -max_paths 1]]
puts "AXI_CONTROL WNS=$wns WHS=$whs"
if {$wns<0 || $whs<0} {error TIMING_FAILED}
set buffers [get_cells -hier -filter {REF_NAME == IOBUF}]
set input_only [get_cells -hier -filter {REF_NAME == IBUF}]
puts "BENCH_IOBUF_COUNT=[llength $buffers]"
if {[llength $buffers] != 67} {error IOBUF_COUNT_MISMATCH}
set reserved [get_cells -hier -filter {REF_NAME == IBUF && NAME =~ *guard_input*}]
if {[llength $reserved] != 1} {error GUARD_INPUT_MISMATCH}
foreach c $buffers {
 set tp [get_pins "$c/T"]
 set net [get_nets -of_objects $tp]
 if {[llength $net] != 1} {error "IOBUF_T_NET_MISSING $c"}
 set sources [get_pins -of_objects $net -filter {DIRECTION == OUT}]
 if {[llength $sources] == 0} {error "IOBUF_T_SOURCE_MISSING $c"}
 foreach src $sources {
  set typ [get_property REF_NAME [get_cells -of_objects $src]]
  if {$typ eq "GND" || $typ eq "VCC"} {error "IOBUF_T_CONSTANT $c"}
 }
}
report_io -file "$root/io.rpt"
write_bitstream -force "$root/axi_control.bit"
write_hw_platform -fixed -force -file "$root/axi_control.xsa"
puts AXI_CONTROL_BUILD_PASS
exit
